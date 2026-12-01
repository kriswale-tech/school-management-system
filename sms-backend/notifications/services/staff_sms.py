"""Send one staff notification by SMS. Platform-funded, never a school credit."""

import logging

from django.conf import settings

from notifications.models import Notification
from notifications.services.channel_policy import SMS, effective_staff_channels

logger = logging.getLogger(__name__)


def deliver_notification_sms(notification_id) -> None:
    notification = (
        Notification.objects.select_related('school', 'recipient', 'recipient__user')
        .filter(id=notification_id)
        .first()
    )
    if notification is None:
        logger.warning('Notification %s not found for SMS delivery', notification_id)
        return
    if SMS not in effective_staff_channels(notification.school):
        return

    phone = (getattr(notification.recipient.user, 'phone_number', None) or '').strip()
    if not phone:
        return

    sender = getattr(settings, 'ARKESEL_SMS_SENDER', None) or 'SCHOOLASST'
    body = f'{sender}: {notification.school.name}. {notification.title}. {notification.body}'
    body = body[:480]

    from shared.services.arkesel_sms import send_sms

    try:
        result = send_sms(phone, body)
        try:
            from communications.services.providers.sms_float import consume_unreserved_sms_units
            from communications.services.segments import sms_segment_count

            consume_unreserved_sms_units(sms_segment_count(body))
        except Exception:
            logger.exception('Failed to record Arkesel float use for staff SMS')
        try:
            from notifications.services.platform_outbound import record_staff_sms

            record_staff_sms(
                notification=notification,
                phone_number=phone,
                body=body,
                provider_payload=result,
                ok=True,
            )
        except Exception:
            logger.exception('Failed to record staff notification SMS')
    except Exception:
        logger.exception('Failed to send staff notification SMS for %s', notification_id)
        try:
            from notifications.services.platform_outbound import record_staff_sms

            record_staff_sms(
                notification=notification,
                phone_number=phone,
                body=body,
                ok=False,
            )
        except Exception:
            logger.exception('Failed to record failed staff notification SMS')
