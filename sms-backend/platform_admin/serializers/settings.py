from django.conf import settings as django_settings
from rest_framework import serializers

from platform_admin.models import PlatformSettings

_CHANNEL_FIELDS = (
    ('login_sms_enabled', 'SMS_ENABLED'),
    ('staff_notify_sms_enabled', 'SMS_ENABLED'),
    ('login_email_enabled', 'EMAIL_ENABLED'),
    ('staff_notify_email_enabled', 'EMAIL_ENABLED'),
)


class PlatformSettingsSerializer(serializers.ModelSerializer):
    sms_enabled = serializers.SerializerMethodField()
    email_enabled = serializers.SerializerMethodField()

    class Meta:
        model = PlatformSettings
        fields = (
            'id',
            'public_school_registration_enabled',
            'subscription_grace_days',
            'login_sms_enabled',
            'login_email_enabled',
            'staff_notify_sms_enabled',
            'staff_notify_email_enabled',
            'receipt_link_days',
            'report_link_days',
            'fee_schedule_link_days',
            'sms_enabled',
            'email_enabled',
            'updated_at',
        )
        read_only_fields = ('id', 'sms_enabled', 'email_enabled', 'updated_at')

    def get_sms_enabled(self, _obj) -> bool:
        return bool(django_settings.SMS_ENABLED)

    def get_email_enabled(self, _obj) -> bool:
        return bool(django_settings.EMAIL_ENABLED)

    def validate(self, attrs):
        errors = {}
        for field in ('receipt_link_days', 'report_link_days', 'fee_schedule_link_days'):
            if field not in attrs:
                continue
            days = attrs[field]
            if days < 1 or days > 365:
                errors[field] = 'Enter a number of days from 1 to 365.'
        for field, env_name in _CHANNEL_FIELDS:
            if attrs.get(field) is True and not getattr(django_settings, env_name, False):
                errors[field] = 'This channel is turned off in the environment.'
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class SchoolChannelPolicyResponseSerializer(serializers.Serializer):
    school_id = serializers.UUIDField()
    school_name = serializers.CharField()
    sms_enabled = serializers.BooleanField()
    email_enabled = serializers.BooleanField()
    login_sms_enabled = serializers.BooleanField(allow_null=True)
    login_email_enabled = serializers.BooleanField(allow_null=True)
    staff_notify_sms_enabled = serializers.BooleanField(allow_null=True)
    staff_notify_email_enabled = serializers.BooleanField(allow_null=True)
    effective_login_channels = serializers.ListField(child=serializers.CharField())
    effective_staff_channels = serializers.ListField(child=serializers.CharField())


class SchoolChannelPolicySerializer(serializers.Serializer):
    """Null on a field means the school uses the all-schools default."""

    login_sms_enabled = serializers.BooleanField(allow_null=True, required=False)
    login_email_enabled = serializers.BooleanField(allow_null=True, required=False)
    staff_notify_sms_enabled = serializers.BooleanField(allow_null=True, required=False)
    staff_notify_email_enabled = serializers.BooleanField(allow_null=True, required=False)

    def validate(self, attrs):
        errors = {}
        for field, env_name in _CHANNEL_FIELDS:
            if field in attrs and attrs[field] is True and not getattr(django_settings, env_name, False):
                errors[field] = 'This channel is turned off in the environment.'
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class PlatformPublicConfigSerializer(serializers.Serializer):
    public_school_registration_enabled = serializers.BooleanField()
