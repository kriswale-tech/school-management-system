from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.tests.factories import create_school
from notifications.services.channel_policy import normalize_school_channel
from platform_admin.models import PlatformUser
from platform_admin.services.settings import clear_platform_settings_cache


class ChannelPolicyApiTests(APITestCase):
    def setUp(self):
        clear_platform_settings_cache()
        self.addCleanup(clear_platform_settings_cache)
        self.ops = PlatformUser.objects.create_user(
            email='ops@schoolasst.test',
            password='SecurePass123!',
            role=PlatformUser.Role.SUPER_ADMIN,
        )
        login = self.client.post(
            reverse('platform-login'),
            {'email': 'ops@schoolasst.test', 'password': 'SecurePass123!'},
            format='json',
        )
        access_cookie = settings.PLATFORM_JWT['AUTH_COOKIE']
        self.client.cookies[access_cookie] = login.cookies[access_cookie].value
        self.school = create_school()

    def test_settings_expose_environment_and_defaults(self):
        response = self.client.get(reverse('platform-settings'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['login_sms_enabled'])
        self.assertTrue(response.data['login_email_enabled'])
        self.assertFalse(response.data['staff_notify_sms_enabled'])
        self.assertTrue(response.data['staff_notify_email_enabled'])
        self.assertIn('sms_enabled', response.data)
        self.assertIn('email_enabled', response.data)

    @override_settings(SMS_ENABLED=False, EMAIL_ENABLED=True)
    def test_cannot_turn_sms_on_while_environment_is_off(self):
        response = self.client.patch(
            reverse('platform-settings'),
            {'login_sms_enabled': True},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('login_sms_enabled', response.data['detail'])

    def test_school_override_and_clear(self):
        url = reverse('platform-school-channels', args=[self.school.id])
        turned_off = self.client.patch(
            url,
            {'login_email_enabled': False, 'staff_notify_sms_enabled': True},
            format='json',
        )
        self.assertEqual(turned_off.status_code, status.HTTP_200_OK)
        self.assertFalse(turned_off.data['login_email_enabled'])
        self.assertTrue(turned_off.data['staff_notify_sms_enabled'])
        self.assertIsNone(turned_off.data['login_sms_enabled'])
        self.assertNotIn('email', turned_off.data['effective_login_channels'])

        cleared = self.client.patch(url, {'login_email_enabled': None}, format='json')
        self.assertEqual(cleared.status_code, status.HTTP_200_OK)
        self.assertIsNone(cleared.data['login_email_enabled'])
        self.assertIn('email', cleared.data['effective_login_channels'])

    @override_settings(SMS_ENABLED=False, EMAIL_ENABLED=True)
    def test_both_collapses_to_the_live_channel(self):
        self.assertEqual(normalize_school_channel('both'), 'email')
