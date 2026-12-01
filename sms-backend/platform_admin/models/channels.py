from django.db import models

from shared.models import BaseModel


class SchoolChannelPolicy(BaseModel):
    """Per-school overrides for login codes and staff notifications.

    Null means "use the all-schools default" on PlatformSettings. The
    environment flags SMS_ENABLED and EMAIL_ENABLED still have to be on
    before a channel is actually used.
    """

    school = models.OneToOneField(
        'schools.School',
        on_delete=models.CASCADE,
        related_name='channel_policy',
    )
    login_sms_enabled = models.BooleanField(null=True, blank=True)
    login_email_enabled = models.BooleanField(null=True, blank=True)
    staff_notify_sms_enabled = models.BooleanField(null=True, blank=True)
    staff_notify_email_enabled = models.BooleanField(null=True, blank=True)

    class Meta:
        verbose_name = 'School channel policy'

    def __str__(self):
        return f'Channel policy for {self.school}'
