from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from shared.models import BaseModel


class PlatformSettings(BaseModel):
    """Singleton-style platform configuration (one logical row)."""

    public_school_registration_enabled = models.BooleanField(
        default=True,
        help_text='When false, public school admin signup is disabled.',
    )
    subscription_grace_days = models.PositiveIntegerField(
        default=7,
        help_text='Days after a failed/overdue payment before suspension.',
    )
    # Defaults match today's send behaviour. The environment flags still win:
    # a true here does nothing while SMS_ENABLED or EMAIL_ENABLED is false.
    login_sms_enabled = models.BooleanField(
        default=True,
        help_text='All-schools default: send login codes by SMS when SMS is available.',
    )
    login_email_enabled = models.BooleanField(
        default=True,
        help_text='All-schools default: send login codes by email when email is available.',
    )
    staff_notify_sms_enabled = models.BooleanField(
        default=False,
        help_text='All-schools default: text staff the in-app notice when SMS is available.',
    )
    staff_notify_email_enabled = models.BooleanField(
        default=True,
        help_text='All-schools default: email staff the in-app notice when email is available.',
    )
    receipt_link_days = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text='How many days a new receipt link stays valid.',
    )
    report_link_days = models.PositiveIntegerField(
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text='How many days a new report link stays valid.',
    )
    fee_schedule_link_days = models.PositiveIntegerField(
        default=90,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
        help_text='How many days a new fee-schedule link stays valid.',
    )

    class Meta:
        verbose_name_plural = 'Platform settings'

    def __str__(self):
        return 'Platform settings'
