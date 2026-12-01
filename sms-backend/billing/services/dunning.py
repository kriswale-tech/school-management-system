from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from billing.models import SchoolSubscription
from platform_admin.services.audit import record_audit
from schools.models import School


def _school_admin_emails(school: School) -> list[str]:
    emails: list[str] = []
    if school.email:
        emails.append(school.email.strip())
    from accounts.models import SchoolMembership, User

    memberships = (
        SchoolMembership.objects.filter(
            school=school,
            is_active=True,
            role=User.RoleChoices.ADMIN,
        )
        .select_related('user')
        .only('user__email')
    )
    for membership in memberships:
        email = (membership.user.email or '').strip()
        if email and email not in emails:
            emails.append(email)
    return emails


def _mail_provider() -> str:
    from notifications.models import PlatformOutboundDelivery

    backend = getattr(settings, 'EMAIL_BACKEND', '') or ''
    provider = (getattr(settings, 'EMAIL_PROVIDER', '') or '').lower()
    if 'amazon_ses' in backend or provider == 'ses':
        return PlatformOutboundDelivery.Provider.SES
    return PlatformOutboundDelivery.Provider.DJANGO


def _message_id(message) -> str:
    status = getattr(message, 'anymail_status', None)
    if status is None:
        return ''
    return str(getattr(status, 'message_id', '') or '')[:100]


def _notice_copy(school: School, purpose: str, grace_end) -> tuple[str, str]:
    from notifications.models import PlatformOutboundDelivery

    if purpose == PlatformOutboundDelivery.Purpose.SUBSCRIPTION_SUSPENDED:
        return (
            f'{school.name}: subscription suspended',
            (
                f'Your School Assist subscription for {school.name} has been suspended '
                f'because payment was not received during the grace period.\n\n'
                f'Sign in to Billing to pay open invoices and restore access.'
            ),
        )
    end = grace_end.date().isoformat() if grace_end is not None else 'the end of the grace period'
    return (
        f'{school.name}: subscription payment due',
        (
            f'Your School Assist subscription for {school.name} is past due.\n\n'
            f'Grace period ends on {end}. '
            f'Pay open invoices in Billing to avoid suspension.'
        ),
    )


def _record_notice(*, school, purpose: str, recipient: str, status: str, error: str = '', message_id: str = ''):
    from notifications.services.platform_outbound import record_platform_outbound

    record_platform_outbound(
        purpose=purpose,
        channel='email',
        provider=_mail_provider(),
        status=status,
        school=school,
        recipient_address=recipient,
        provider_message_id=message_id,
        error_message=error,
        units=1 if recipient else 0,
    )


def deliver_dunning_notice(
    *,
    school: School,
    purpose: str,
    subject: str,
    body: str,
    recipients: list[str] | None = None,
) -> dict:
    """Email each address on its own and record submitted, failed, or skipped."""
    from django.core.mail import EmailMessage
    from notifications.models import PlatformOutboundDelivery

    targets = list(recipients) if recipients is not None else _school_admin_emails(school)
    if not targets:
        _record_notice(
            school=school,
            purpose=purpose,
            recipient='',
            status=PlatformOutboundDelivery.Status.SKIPPED,
            error='No email address on the school or its admins.',
        )
        return {'accepted': 0, 'failed': 0, 'skipped': 1, 'recipients': []}

    from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', None) or 'noreply@schoolasst.local'
    accepted = 0
    failed = 0
    sent_to: list[dict] = []
    for email in targets:
        message = EmailMessage(subject, body, from_email, [email])
        try:
            sent = message.send(fail_silently=False)
        except Exception as exc:
            failed += 1
            _record_notice(
                school=school,
                purpose=purpose,
                recipient=email,
                status=PlatformOutboundDelivery.Status.FAILED,
                error=str(exc) or 'The email could not be sent.',
            )
            sent_to.append({'email': email, 'status': 'failed'})
            continue
        if sent < 1:
            failed += 1
            _record_notice(
                school=school,
                purpose=purpose,
                recipient=email,
                status=PlatformOutboundDelivery.Status.FAILED,
                error='The email was not accepted.',
            )
            sent_to.append({'email': email, 'status': 'failed'})
            continue
        accepted += 1
        _record_notice(
            school=school,
            purpose=purpose,
            recipient=email,
            status=PlatformOutboundDelivery.Status.SUBMITTED,
            message_id=_message_id(message),
        )
        sent_to.append({'email': email, 'status': 'submitted'})
    return {
        'accepted': accepted,
        'failed': failed,
        'skipped': 0,
        'recipients': sent_to,
    }


def _current_notice_purpose(subscription: SchoolSubscription) -> str | None:
    from notifications.models import PlatformOutboundDelivery

    if subscription.status == SchoolSubscription.Status.SUSPENDED:
        return PlatformOutboundDelivery.Purpose.SUBSCRIPTION_SUSPENDED
    if subscription.status == SchoolSubscription.Status.PAST_DUE:
        return PlatformOutboundDelivery.Purpose.SUBSCRIPTION_REMINDER
    return None


def dunning_mail_summary(school: School) -> dict:
    """Latest subscription emails for the school billing page."""
    from notifications.models import PlatformOutboundDelivery

    subscription = (
        SchoolSubscription.objects.filter(school=school, is_current=True)
        .only('id', 'status', 'grace_period_ends_at', 'dunning_notice_sent_at')
        .first()
    )
    purpose = _current_notice_purpose(subscription) if subscription is not None else None
    purposes = [
        PlatformOutboundDelivery.Purpose.SUBSCRIPTION_REMINDER,
        PlatformOutboundDelivery.Purpose.SUBSCRIPTION_SUSPENDED,
    ]
    notices = list(
        PlatformOutboundDelivery.objects.filter(school=school, purpose__in=purposes)
        .order_by('-created_at')[:30]
    )
    latest: dict[str, PlatformOutboundDelivery] = {}
    if purpose is not None:
        for row in PlatformOutboundDelivery.objects.filter(school=school, purpose=purpose).order_by('-created_at'):
            address = (row.recipient_address or '').strip()
            if address and address not in latest:
                latest[address] = row
    failed = [
        address
        for address, row in latest.items()
        if row.status in {
            PlatformOutboundDelivery.Status.FAILED,
            PlatformOutboundDelivery.Status.SKIPPED,
        }
    ]
    reached = any(
        row.status in {
            PlatformOutboundDelivery.Status.SUBMITTED,
            PlatformOutboundDelivery.Status.DELIVERED,
        }
        for row in latest.values()
    )
    return {
        'purpose': purpose,
        'failed_recipients': failed,
        'needs_confirm_to_resend_all': bool(reached and not failed),
        'notices': [
            {
                'id': str(row.pk),
                'purpose': row.purpose,
                'recipient_address': row.recipient_address,
                'status': row.status,
                'error_message': row.error_message,
                'provider_message_id': row.provider_message_id,
                'created_at': row.created_at.isoformat(),
            }
            for row in notices
        ],
    }


@transaction.atomic
def resend_dunning_notice(
    *,
    school: School,
    include_successful: bool = False,
    actor=None,
    ip_address: str | None = None,
) -> dict:
    """Send again. Failed addresses only, unless the caller confirms a full copy."""
    from rest_framework.exceptions import ValidationError

    subscription = (
        SchoolSubscription.objects.select_for_update()
        .filter(school=school, is_current=True)
        .select_related('school')
        .first()
    )
    if subscription is None:
        raise ValidationError({'detail': 'This school has no current subscription.'})
    purpose = _current_notice_purpose(subscription)
    if purpose is None:
        raise ValidationError({'detail': 'This subscription is not past due or suspended.'})

    summary = dunning_mail_summary(school)
    if summary['failed_recipients'] and not include_successful:
        targets = summary['failed_recipients']
    elif include_successful or not summary['notices']:
        targets = _school_admin_emails(school)
    elif summary['needs_confirm_to_resend_all']:
        raise ValidationError({
            'detail': 'Everyone already received this notice. Confirm to send another copy.',
        })
    else:
        targets = _school_admin_emails(school)

    subject, body = _notice_copy(school, purpose, subscription.grace_period_ends_at)
    result = deliver_dunning_notice(
        school=school,
        purpose=purpose,
        subject=subject,
        body=body,
        recipients=targets,
    )
    from notifications.models import PlatformOutboundDelivery

    if (
        purpose == PlatformOutboundDelivery.Purpose.SUBSCRIPTION_REMINDER
        and result['accepted']
        and subscription.dunning_notice_sent_at is None
    ):
        subscription.dunning_notice_sent_at = timezone.now()
        subscription.save(update_fields=['dunning_notice_sent_at', 'updated_at'])
    record_audit(
        actor=actor,
        action='billing.dunning.mail_resent',
        target_type='school',
        target_id=str(school.pk),
        detail={
            'subscription_id': str(subscription.pk),
            'purpose': purpose,
            **result,
        },
        ip_address=ip_address,
    )
    result['summary'] = dunning_mail_summary(school)
    return result


@transaction.atomic
def reactivate_subscription_after_payment(
    *,
    subscription: SchoolSubscription,
    actor=None,
    ip_address: str | None = None,
) -> SchoolSubscription:
    """Clear past-due/suspended billing state after a successful invoice payment."""
    subscription = SchoolSubscription.objects.select_for_update().select_related('school').get(
        pk=subscription.pk,
    )
    school = subscription.school
    was_locked = subscription.billing_suspended_school
    fields = ['updated_at']
    if subscription.status != SchoolSubscription.Status.ACTIVE:
        subscription.status = SchoolSubscription.Status.ACTIVE
        fields.append('status')
    if subscription.grace_period_ends_at is not None:
        subscription.grace_period_ends_at = None
        fields.append('grace_period_ends_at')
    if subscription.dunning_notice_sent_at is not None:
        subscription.dunning_notice_sent_at = None
        fields.append('dunning_notice_sent_at')
    if subscription.billing_suspended_school:
        subscription.billing_suspended_school = False
        fields.append('billing_suspended_school')
    subscription.save(update_fields=fields)

    if was_locked and school.status == School.Status.SUSPENDED:
        school.status = School.Status.ACTIVE
        school.suspended_at = None
        school.activated_at = school.activated_at or timezone.now()
        school.save(update_fields=['status', 'suspended_at', 'activated_at', 'updated_at'])
        record_audit(
            actor=actor,
            action='billing.dunning.school_reactivated',
            target_type='school',
            target_id=str(school.pk),
            detail={'subscription_id': str(subscription.pk)},
            ip_address=ip_address,
        )
    return subscription


@transaction.atomic
def suspend_for_nonpayment(
    *,
    subscription: SchoolSubscription,
    lock_school: bool = False,
) -> SchoolSubscription:
    """Mark subscription suspended after grace.

    By default the school app stays accessible so admins can open Billing and
    pay. Pass ``lock_school=True`` (or use platform school suspend) to also
    flip school lifecycle to suspended.
    """
    subscription = SchoolSubscription.objects.select_for_update().select_related('school').get(
        pk=subscription.pk,
    )
    school = subscription.school
    subscription.status = SchoolSubscription.Status.SUSPENDED
    subscription.grace_period_ends_at = subscription.grace_period_ends_at or timezone.now()
    update_fields = ['status', 'grace_period_ends_at', 'updated_at']

    if lock_school and school.status == School.Status.ACTIVE:
        school.status = School.Status.SUSPENDED
        school.suspended_at = timezone.now()
        school.save(update_fields=['status', 'suspended_at', 'updated_at'])
        subscription.billing_suspended_school = True
        update_fields.append('billing_suspended_school')

    subscription.save(update_fields=update_fields)
    from notifications.models import PlatformOutboundDelivery

    subject, body = _notice_copy(
        school,
        PlatformOutboundDelivery.Purpose.SUBSCRIPTION_SUSPENDED,
        subscription.grace_period_ends_at,
    )
    mail_result = deliver_dunning_notice(
        school=school,
        purpose=PlatformOutboundDelivery.Purpose.SUBSCRIPTION_SUSPENDED,
        subject=subject,
        body=body,
    )
    record_audit(
        actor=None,
        action='billing.dunning.suspended',
        target_type='school',
        target_id=str(school.pk),
        detail={
            'subscription_id': str(subscription.pk),
            'school_locked': subscription.billing_suspended_school,
            'mail': mail_result,
        },
    )
    return subscription


@transaction.atomic
def send_grace_reminder(*, subscription: SchoolSubscription) -> bool:
    subscription = SchoolSubscription.objects.select_for_update().select_related('school').get(
        pk=subscription.pk,
    )
    if subscription.status != SchoolSubscription.Status.PAST_DUE:
        return False
    if subscription.dunning_notice_sent_at is not None:
        return False
    grace_end = subscription.grace_period_ends_at
    if grace_end is None:
        return False

    school = subscription.school
    from notifications.models import PlatformOutboundDelivery

    subject, body = _notice_copy(
        school,
        PlatformOutboundDelivery.Purpose.SUBSCRIPTION_REMINDER,
        grace_end,
    )
    mail_result = deliver_dunning_notice(
        school=school,
        purpose=PlatformOutboundDelivery.Purpose.SUBSCRIPTION_REMINDER,
        subject=subject,
        body=body,
    )
    if mail_result['accepted'] < 1:
        record_audit(
            actor=None,
            action='billing.dunning.grace_reminder_failed',
            target_type='school',
            target_id=str(school.pk),
            detail={
                'subscription_id': str(subscription.pk),
                'grace_period_ends_at': grace_end.isoformat(),
                'mail': mail_result,
            },
        )
        return False
    subscription.dunning_notice_sent_at = timezone.now()
    subscription.save(update_fields=['dunning_notice_sent_at', 'updated_at'])
    record_audit(
        actor=None,
        action='billing.dunning.grace_reminder',
        target_type='school',
        target_id=str(school.pk),
        detail={
            'subscription_id': str(subscription.pk),
            'grace_period_ends_at': grace_end.isoformat(),
            'mail': mail_result,
        },
    )
    return True


@transaction.atomic
def extend_grace_period(
    *,
    school: School,
    until,
    actor=None,
    ip_address: str | None = None,
) -> SchoolSubscription:
    """Move one school's grace end later. The platform default is unchanged."""
    from datetime import datetime, time

    subscription = (
        SchoolSubscription.objects.select_for_update()
        .filter(school=school, is_current=True)
        .select_related('school')
        .first()
    )
    if subscription is None:
        from rest_framework.exceptions import ValidationError

        raise ValidationError({'detail': 'This school has no current subscription.'})
    if subscription.status not in {
        SchoolSubscription.Status.PAST_DUE,
        SchoolSubscription.Status.SUSPENDED,
    }:
        from rest_framework.exceptions import ValidationError

        raise ValidationError({
            'detail': 'Grace can be extended once a renewal is unpaid.',
        })

    grace_end = timezone.make_aware(datetime.combine(until, time(23, 59, 59)))
    current_end = subscription.grace_period_ends_at
    if current_end is not None and grace_end <= current_end and current_end > timezone.now():
        from rest_framework.exceptions import ValidationError

        raise ValidationError({
            'until': 'Choose a date after the current grace end.',
        })

    subscription.grace_period_ends_at = grace_end
    subscription.status = SchoolSubscription.Status.PAST_DUE
    update_fields = ['grace_period_ends_at', 'status', 'updated_at']
    if grace_end > timezone.now() + timedelta(days=2):
        subscription.dunning_notice_sent_at = None
        update_fields.append('dunning_notice_sent_at')
    if subscription.billing_suspended_school:
        subscription.billing_suspended_school = False
        update_fields.append('billing_suspended_school')
        if school.status == School.Status.SUSPENDED:
            school.status = School.Status.ACTIVE
            school.suspended_at = None
            school.activated_at = school.activated_at or timezone.now()
            school.save(
                update_fields=['status', 'suspended_at', 'activated_at', 'updated_at'],
            )
    subscription.save(update_fields=update_fields)
    record_audit(
        actor=actor,
        action='billing.dunning.grace_extended',
        target_type='school',
        target_id=str(school.pk),
        detail={
            'subscription_id': str(subscription.pk),
            'grace_period_ends_at': grace_end.isoformat(),
        },
        ip_address=ip_address,
    )
    return subscription


def run_dunning_cycle(*, notice_days_before: int = 2) -> dict:
    """Daily billing: invoice ended periods, then remind or suspend."""
    from billing.services.subscriptions import close_elapsed_subscription_periods

    periods_billed = close_elapsed_subscription_periods()
    now = timezone.now()
    reminded = 0
    suspended = 0

    notice_cutoff = now + timedelta(days=notice_days_before)
    past_due = (
        SchoolSubscription.objects.filter(
            is_current=True,
            status=SchoolSubscription.Status.PAST_DUE,
            grace_period_ends_at__isnull=False,
        )
        .select_related('school')
        .order_by('grace_period_ends_at')
    )

    for subscription in past_due:
        grace_end = subscription.grace_period_ends_at
        if grace_end is None:
            continue
        if grace_end <= now:
            suspend_for_nonpayment(subscription=subscription)
            suspended += 1
            continue
        if (
            subscription.dunning_notice_sent_at is None
            and grace_end <= notice_cutoff
        ):
            if send_grace_reminder(subscription=subscription):
                reminded += 1

    return {
        'periods_billed': periods_billed,
        'reminded': reminded,
        'suspended': suspended,
        'checked_at': now.isoformat(),
    }
