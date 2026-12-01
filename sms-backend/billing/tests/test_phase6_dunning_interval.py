from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from django.urls import reverse

from accounts.tests.factories import create_school, create_user, set_client_auth_cookies
from billing.models import Invoice, Plan, SchoolSubscription
from billing.services.catalog import seed_default_plans, seed_first_year_free_campaign
from billing.services.dunning import run_dunning_cycle, suspend_for_nonpayment
from billing.services.interval_change import change_billing_interval
from billing.services.subscriptions import (
    open_renewal_period,
    schedule_plan_change,
    start_subscription,
)
from schools.models import School
from rest_framework.exceptions import ValidationError


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class Phase6DunningIntervalTests(APITestCase):
    def setUp(self):
        seed_default_plans()
        seed_first_year_free_campaign()
        self.school = create_school(
            name='Dunning School',
            phone_number='+233244000201',
        )
        self.school.email = 'school@dunning.test'
        self.school.save(update_fields=['email', 'updated_at'])
        self.admin = create_user(
            school=self.school,
            is_active=True,
            phone_number='+233244000202',
            email='admin@dunning.test',
        )
        set_client_auth_cookies(self.client, self.admin)
        self.subscription = start_subscription(
            school=self.school,
            plan=Plan.objects.get(code='starter'),
            apply_first_year_free=False,
            interval=SchoolSubscription.Interval.MONTHLY,
        )

    def test_dunning_suspends_after_grace(self):
        self.subscription.status = SchoolSubscription.Status.PAST_DUE
        self.subscription.grace_period_ends_at = timezone.now() - timedelta(hours=1)
        self.subscription.save(
            update_fields=['status', 'grace_period_ends_at', 'updated_at'],
        )
        result = run_dunning_cycle()
        self.assertEqual(result['suspended'], 1)
        self.subscription.refresh_from_db()
        self.school.refresh_from_db()
        self.assertEqual(self.subscription.status, SchoolSubscription.Status.SUSPENDED)
        self.assertFalse(self.subscription.billing_suspended_school)
        # School app stays accessible so admins can pay open invoices.
        self.assertEqual(self.school.status, School.Status.ACTIVE)
        self.assertTrue(mail.outbox)

    def test_dunning_sends_grace_reminder(self):
        self.subscription.status = SchoolSubscription.Status.PAST_DUE
        self.subscription.grace_period_ends_at = timezone.now() + timedelta(days=1)
        self.subscription.save(
            update_fields=['status', 'grace_period_ends_at', 'updated_at'],
        )
        result = run_dunning_cycle(notice_days_before=2)
        self.assertEqual(result['reminded'], 1)
        self.subscription.refresh_from_db()
        self.assertIsNotNone(self.subscription.dunning_notice_sent_at)
        # Idempotent
        again = run_dunning_cycle(notice_days_before=2)
        self.assertEqual(again['reminded'], 0)

    def test_extend_grace_reopens_a_suspended_subscription(self):
        from django.conf import settings

        from platform_admin.models import PlatformUser

        ops = PlatformUser.objects.create_user(
            email='grace-ops@schoolasst.test',
            password='SecurePass123!',
            role=PlatformUser.Role.SUPER_ADMIN,
        )
        platform = self.client_class()
        login = platform.post(
            reverse('platform-login'),
            {'email': ops.email, 'password': 'SecurePass123!'},
            format='json',
        )
        platform.cookies[settings.PLATFORM_JWT['AUTH_COOKIE']] = (
            login.cookies[settings.PLATFORM_JWT['AUTH_COOKIE']].value
        )
        too_soon = platform.post(
            reverse('platform-school-extend-grace', kwargs={'pk': self.school.pk}),
            {'until': (timezone.localdate() + timedelta(days=10)).isoformat()},
            format='json',
        )
        self.assertEqual(too_soon.status_code, status.HTTP_400_BAD_REQUEST)

        self.subscription.status = SchoolSubscription.Status.SUSPENDED
        self.subscription.grace_period_ends_at = timezone.now() - timedelta(hours=1)
        self.subscription.save(update_fields=['status', 'grace_period_ends_at', 'updated_at'])
        until = timezone.localdate() + timedelta(days=14)
        extended = platform.post(
            reverse('platform-school-extend-grace', kwargs={'pk': self.school.pk}),
            {'until': until.isoformat()},
            format='json',
        )
        self.assertEqual(extended.status_code, status.HTTP_200_OK, extended.data)
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, SchoolSubscription.Status.PAST_DUE)
        self.assertGreater(
            self.subscription.grace_period_ends_at,
            timezone.now() + timedelta(days=13),
        )
        result = run_dunning_cycle()
        self.assertEqual(result['suspended'], 0)

    def test_mid_period_interval_change_is_disabled(self):
        with self.assertRaises(ValidationError):
            change_billing_interval(
                school=self.school,
                new_interval=SchoolSubscription.Interval.ANNUAL,
                mark_paid=True,
            )
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.interval, SchoolSubscription.Interval.MONTHLY)

    def test_schedule_interval_change_applies_on_renewal(self):
        schedule_plan_change(
            subscription=self.subscription,
            interval=SchoolSubscription.Interval.ANNUAL,
        )
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.interval, SchoolSubscription.Interval.MONTHLY)
        self.assertEqual(self.subscription.pending_interval, SchoolSubscription.Interval.ANNUAL)
        self.assertEqual(
            self.subscription.pending_change_effective_at,
            self.subscription.current_period_end,
        )

        url = reverse('school-billing-schedule-change')
        response = self.client.post(url, {'interval': 'annual'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['pending_interval'], 'annual')

        # Renewal applies the pending interval
        plan = self.subscription.plan
        plan.price_monthly_ghs = Decimal('0.00')
        plan.price_annual_ghs = Decimal('0.00')
        plan.save(update_fields=['price_monthly_ghs', 'price_annual_ghs', 'updated_at'])
        subscription, _invoice = open_renewal_period(subscription=self.subscription)
        self.assertEqual(subscription.interval, SchoolSubscription.Interval.ANNUAL)
        self.assertEqual(subscription.pending_interval, '')

    def test_payment_reactivates_billing_locked_school(self):
        suspend_for_nonpayment(subscription=self.subscription, lock_school=True)
        self.subscription.refresh_from_db()
        self.school.refresh_from_db()
        self.assertEqual(self.school.status, School.Status.SUSPENDED)
        self.assertTrue(self.subscription.billing_suspended_school)

        from billing.services.dunning import reactivate_subscription_after_payment

        reactivate_subscription_after_payment(subscription=self.subscription)
        self.subscription.refresh_from_db()
        self.school.refresh_from_db()
        self.assertEqual(self.subscription.status, SchoolSubscription.Status.ACTIVE)
        self.assertFalse(self.subscription.billing_suspended_school)
        self.assertEqual(self.school.status, School.Status.ACTIVE)

    def test_subscription_is_billed_when_the_period_ends(self):
        self.assertEqual(self.subscription.invoices.count(), 0)
        before = run_dunning_cycle()
        self.assertEqual(before['periods_billed'], 0)
        self.assertEqual(self.subscription.invoices.count(), 0)

        self.subscription.current_period_end = timezone.now()
        self.subscription.save(update_fields=['current_period_end', 'updated_at'])
        after = run_dunning_cycle()
        self.assertEqual(after['periods_billed'], 1)
        invoice = self.subscription.invoices.get()
        self.assertEqual(invoice.status, Invoice.Status.OPEN)
        self.assertEqual(invoice.due_at, invoice.period_end)
        self.assertGreater(invoice.total_ghs, Decimal('0.00'))
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.status, SchoolSubscription.Status.PAST_DUE)
        self.assertGreater(self.subscription.current_period_end, timezone.now())

    def test_open_renewal_sets_past_due_when_payable(self):
        # Force prices so renewal is non-zero
        plan = self.subscription.plan
        plan.price_monthly_ghs = Decimal('100.00')
        plan.save(update_fields=['price_monthly_ghs', 'updated_at'])
        self.subscription.app_price_snapshot_ghs = Decimal('100.00')
        self.subscription.current_period_end = timezone.now()
        self.subscription.save(
            update_fields=['app_price_snapshot_ghs', 'current_period_end', 'updated_at'],
        )
        subscription, invoice = open_renewal_period(subscription=self.subscription)
        self.assertEqual(invoice.status, Invoice.Status.OPEN)
        self.assertEqual(subscription.status, SchoolSubscription.Status.PAST_DUE)
        self.assertIsNotNone(subscription.grace_period_ends_at)

    def _past_due_inside_notice_window(self):
        self.subscription.status = SchoolSubscription.Status.PAST_DUE
        self.subscription.grace_period_ends_at = timezone.now() + timedelta(days=1)
        self.subscription.save(
            update_fields=['status', 'grace_period_ends_at', 'updated_at'],
        )

    def test_partial_send_is_kept_and_morning_job_does_not_repeat_it(self):
        from django.core.mail import EmailMessage
        from notifications.models import PlatformOutboundDelivery

        self._past_due_inside_notice_window()
        original = EmailMessage.send

        def send(message, fail_silently=False):
            if message.to == ['admin@dunning.test']:
                raise RuntimeError('mailbox rejected')
            return original(message, fail_silently=fail_silently)

        with patch.object(EmailMessage, 'send', send):
            result = run_dunning_cycle(notice_days_before=2)
        self.assertEqual(result['reminded'], 1)
        self.subscription.refresh_from_db()
        self.assertIsNotNone(self.subscription.dunning_notice_sent_at)
        rows = PlatformOutboundDelivery.objects.filter(school=self.school)
        self.assertEqual(rows.filter(status='submitted').count(), 1)
        self.assertEqual(rows.filter(status='failed').count(), 1)

        with patch.object(EmailMessage, 'send', send):
            again = run_dunning_cycle(notice_days_before=2)
        self.assertEqual(again['reminded'], 0)
        self.assertEqual(PlatformOutboundDelivery.objects.filter(school=self.school).count(), 2)

    def test_every_address_failing_leaves_the_reminder_for_the_next_morning(self):
        from notifications.models import PlatformOutboundDelivery

        self._past_due_inside_notice_window()
        with patch(
            'django.core.mail.EmailMessage.send',
            side_effect=RuntimeError('ses down'),
        ):
            result = run_dunning_cycle(notice_days_before=2)
        self.assertEqual(result['reminded'], 0)
        self.subscription.refresh_from_db()
        self.assertIsNone(self.subscription.dunning_notice_sent_at)
        self.assertEqual(
            PlatformOutboundDelivery.objects.filter(school=self.school, status='failed').count(),
            2,
        )

        with patch('django.core.mail.EmailMessage.send', return_value=1):
            result = run_dunning_cycle(notice_days_before=2)
        self.assertEqual(result['reminded'], 1)
        self.subscription.refresh_from_db()
        self.assertIsNotNone(self.subscription.dunning_notice_sent_at)

    def test_resend_emails_only_the_failed_address(self):
        from django.core.mail import EmailMessage
        from billing.services.dunning import resend_dunning_notice

        self._past_due_inside_notice_window()
        original = EmailMessage.send

        def fail_admin(message, fail_silently=False):
            if message.to == ['admin@dunning.test']:
                raise RuntimeError('mailbox rejected')
            return original(message, fail_silently=fail_silently)

        with patch.object(EmailMessage, 'send', fail_admin):
            run_dunning_cycle(notice_days_before=2)

        seen: list[list[str]] = []

        def capture(message, fail_silently=False):
            seen.append(list(message.to))
            return 1

        with patch.object(EmailMessage, 'send', capture):
            result = resend_dunning_notice(school=self.school)
        self.assertEqual(seen, [['admin@dunning.test']])
        self.assertEqual(result['accepted'], 1)
        self.assertEqual(result['failed'], 0)
