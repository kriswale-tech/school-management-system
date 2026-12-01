"""Which SMS and email channels may actually be used.

The environment is the master switch. Platform admin then chooses, for login
codes and staff notifications, the all-schools default and any per-school
override. Parent messages only consult the environment: a school's own
"allowed channels" choice is applied later, on top of this.
"""

from __future__ import annotations

from django.conf import settings

SMS = 'sms'
EMAIL = 'email'

SCHOOL_CHANNEL_FIELDS = (
    'guardian_ward_enrolled_channels',
    'guardian_payment_receipt_channels',
    'guardian_debt_reminder_channels',
    'guardian_report_ready_channels',
    'guardian_next_term_fees_channels',
)


class ChannelNotAvailable(ValueError):
    """A caller asked for a channel the environment has turned off."""


def env_allows(channel: str) -> bool:
    if channel == SMS:
        return bool(getattr(settings, 'SMS_ENABLED', False))
    if channel == EMAIL:
        return bool(getattr(settings, 'EMAIL_ENABLED', False))
    return False


def platform_channels() -> set[str]:
    return {channel for channel in (SMS, EMAIL) if env_allows(channel)}


def _policy_row(school):
    if school is None:
        return None
    from platform_admin.models import SchoolChannelPolicy

    school_id = getattr(school, 'pk', school)
    return SchoolChannelPolicy.objects.filter(school_id=school_id).first()


def _chosen(override, default, channel: str) -> bool:
    selected = default if override is None else override
    return bool(selected) and env_allows(channel)


def effective_login_channels(school=None) -> set[str]:
    """Channels a login code may use for one school, or the all-schools default."""
    from platform_admin.services.settings import get_platform_settings

    platform = get_platform_settings()
    policy = _policy_row(school)
    channels = set()
    if _chosen(
        None if policy is None else policy.login_sms_enabled,
        platform.login_sms_enabled,
        SMS,
    ):
        channels.add(SMS)
    if _chosen(
        None if policy is None else policy.login_email_enabled,
        platform.login_email_enabled,
        EMAIL,
    ):
        channels.add(EMAIL)
    return channels


def effective_staff_channels(school) -> set[str]:
    """Channels that may carry a staff notification for this school."""
    from platform_admin.services.settings import get_platform_settings

    platform = get_platform_settings()
    policy = _policy_row(school)
    channels = set()
    if _chosen(
        None if policy is None else policy.staff_notify_sms_enabled,
        platform.staff_notify_sms_enabled,
        SMS,
    ):
        channels.add(SMS)
    if _chosen(
        None if policy is None else policy.staff_notify_email_enabled,
        platform.staff_notify_email_enabled,
        EMAIL,
    ):
        channels.add(EMAIL)
    return channels


def login_channels_for_user(user) -> set[str]:
    """A person in several schools gets a channel if any of those schools allows it.

    Signup and any account with no school yet use the all-schools default.
    """
    from accounts.models import SchoolMembership

    school_ids = list(
        SchoolMembership.objects.filter(user=user, is_active=True).values_list(
            'school_id',
            flat=True,
        )
    )
    if not school_ids:
        return effective_login_channels(None)
    allowed: set[str] = set()
    for school_id in school_ids:
        allowed |= effective_login_channels(school_id)
    return allowed


def normalize_school_channel(value: str) -> str:
    """Collapse a school's allowed-channels choice onto live environment channels.

    "Both" becomes the single live channel when only one side is on. An
    explicit SMS or email choice is rejected when that side is off, so a school
    cannot save a channel the platform cannot send.
    """
    sms_on = env_allows(SMS)
    email_on = env_allows(EMAIL)
    if value == 'both':
        if sms_on and email_on:
            return 'both'
        if email_on:
            return 'email'
        if sms_on:
            return 'sms'
        return 'both'
    if value == SMS:
        if not sms_on:
            raise ChannelNotAvailable('SMS is turned off for the platform.')
        return SMS
    if value == EMAIL:
        if not email_on:
            raise ChannelNotAvailable('Email is turned off for the platform.')
        return EMAIL
    raise ChannelNotAvailable('Choose SMS, email, or both.')


def normalize_parent_channel(value: str) -> str:
    """Same rules for a guardian preference. "Off" is always kept."""
    if value == 'off':
        return 'off'
    if value == 'both':
        normalized = normalize_school_channel('both')
        if normalized == 'both' and not env_allows(SMS) and not env_allows(EMAIL):
            return 'both'
        return normalized
    return normalize_school_channel(value)
