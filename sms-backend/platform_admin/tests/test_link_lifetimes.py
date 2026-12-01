import time
import uuid

from django.core import signing
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from fees.services.receipts import RECEIPT_SALT, load_receipt_from_token, receipt_link_max_age_seconds
from platform_admin.models import PlatformUser
from platform_admin.services.settings import (
    clear_platform_settings_cache,
    get_platform_settings,
    update_platform_settings,
)
from shared.services.link_lifetime import dump_link, load_link


class LinkLifetimeTests(TestCase):
    def setUp(self):
        clear_platform_settings_cache()
        self.addCleanup(clear_platform_settings_cache)

    def test_uses_platform_days(self):
        update_platform_settings(receipt_link_days=14)
        self.assertEqual(receipt_link_max_age_seconds(), 14 * 24 * 60 * 60)

    def test_new_link_keeps_the_expiry_it_was_given(self):
        update_platform_settings(receipt_link_days=30)
        token = dump_link({'rid': 'receipt-1'}, salt='unit', max_age_seconds=30 * 24 * 60 * 60)
        update_platform_settings(receipt_link_days=1)
        payload = load_link(token, salt='unit', legacy_max_age_seconds=24 * 60 * 60)
        self.assertEqual(payload['rid'], 'receipt-1')

    def test_expired_baked_link_is_rejected(self):
        token = signing.dumps(
            {'rid': 'receipt-1', 'exp': int(time.time()) - 5},
            salt=RECEIPT_SALT,
        )
        with self.assertRaisesMessage(ValueError, 'This receipt link has expired.'):
            load_receipt_from_token(token)

    def test_legacy_token_without_expiry_still_opens_inside_the_current_window(self):
        update_platform_settings(receipt_link_days=30)
        token = signing.dumps({'rid': str(uuid.uuid4())}, salt=RECEIPT_SALT)
        with self.assertRaisesMessage(ValueError, 'Receipt not found.'):
            load_receipt_from_token(token)


class LinkLifetimeApiTests(APITestCase):
    def setUp(self):
        clear_platform_settings_cache()
        self.addCleanup(clear_platform_settings_cache)
        PlatformUser.objects.create_user(
            email='ops@schoolasst.test',
            password='SecurePass123!',
            role=PlatformUser.Role.SUPER_ADMIN,
        )
        login = self.client.post(
            reverse('platform-login'),
            {'email': 'ops@schoolasst.test', 'password': 'SecurePass123!'},
            format='json',
        )
        from django.conf import settings

        cookie = settings.PLATFORM_JWT['AUTH_COOKIE']
        self.client.cookies[cookie] = login.cookies[cookie].value

    def test_settings_include_link_days(self):
        response = self.client.get(reverse('platform-settings'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['receipt_link_days'], get_platform_settings().receipt_link_days)
        self.assertEqual(response.data['report_link_days'], get_platform_settings().report_link_days)
        self.assertEqual(response.data['fee_schedule_link_days'], get_platform_settings().fee_schedule_link_days)

    @override_settings(SMS_ENABLED=True, EMAIL_ENABLED=True)
    def test_rejects_days_outside_one_to_365(self):
        response = self.client.patch(
            reverse('platform-settings'),
            {'fee_schedule_link_days': 0},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('fee_schedule_link_days', response.data['detail'])

        saved = self.client.patch(
            reverse('platform-settings'),
            {'fee_schedule_link_days': 45},
            format='json',
        )
        self.assertEqual(saved.status_code, status.HTTP_200_OK)
        self.assertEqual(saved.data['fee_schedule_link_days'], 45)
