import re

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from schools.services.setup import OPTIONAL_SETUP_STEP_VALUES
from schools.setup_serializers.school_profile import SetupSchoolProfileSerializer

from .models import School, SchoolSettings, SchoolSetup, Term


class SchoolSerializer(serializers.ModelSerializer):
    class Meta:
        model = School
        fields = '__all__'

    read_only_fields = ['id', 'setup_completed', 'setup_completed_at']


class SchoolProfileUpdateSerializer(SetupSchoolProfileSerializer):
    class Meta(SetupSchoolProfileSerializer.Meta):
        fields = SetupSchoolProfileSerializer.Meta.fields + ['student_id_prefix']

    def validate_student_id_prefix(self, value):
        prefix = (value or '').strip().upper()
        if not prefix:
            return ''
        if not re.fullmatch(r'[A-Z0-9]{2,12}', prefix):
            raise serializers.ValidationError('Prefix must be 2–12 letters or numbers.')
        return prefix


class SchoolSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolSettings
        fields = [
            'fees_alert_enabled',
            'fees_alert_threshold',
            'results_alert_enabled',
            'enrollments_alert_enabled',
            'guardians_alert_enabled',
            'transition_popup_enabled',
            'curriculum_alert_enabled',
            'report_show_logo',
            'report_show_address',
            'report_show_phones',
            'report_show_email',
            'guardian_audience',
            'report_parent_notify_mode',
            'guardian_ward_enrolled_enabled',
            'guardian_ward_enrolled_channels',
            'guardian_payment_receipt_enabled',
            'guardian_payment_receipt_channels',
            'guardian_debt_reminder_enabled',
            'guardian_debt_reminder_channels',
            'guardian_debt_reminder_auto_enabled',
            'guardian_debt_reminder_frequency',
            'guardian_report_ready_enabled',
            'guardian_report_ready_channels',
            'guardian_next_term_fees_enabled',
            'guardian_next_term_fees_channels',
            'sms_enabled',
            'email_enabled',
        ]

    sms_enabled = serializers.SerializerMethodField()
    email_enabled = serializers.SerializerMethodField()

    def get_sms_enabled(self, _obj) -> bool:
        from notifications.services.channel_policy import env_allows, SMS

        return env_allows(SMS)

    def get_email_enabled(self, _obj) -> bool:
        from notifications.services.channel_policy import EMAIL, env_allows

        return env_allows(EMAIL)

    def validate(self, attrs):
        from notifications.services.channel_policy import (
            SCHOOL_CHANNEL_FIELDS,
            ChannelNotAvailable,
            normalize_school_channel,
        )

        errors = {}
        for field in SCHOOL_CHANNEL_FIELDS:
            if field not in attrs:
                continue
            try:
                attrs[field] = normalize_school_channel(attrs[field])
            except ChannelNotAvailable as exc:
                errors[field] = str(exc)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def validate_fees_alert_threshold(self, value):
        if value < 0:
            raise serializers.ValidationError('Threshold must be zero or greater.')
        return value


class CalendarTermSerializer(serializers.Serializer):
    id = serializers.UUIDField(allow_null=True)
    term = serializers.CharField()
    name = serializers.CharField()
    start_date = serializers.DateField(allow_null=True)
    end_date = serializers.DateField(allow_null=True)
    is_active = serializers.BooleanField()
    is_ended = serializers.BooleanField()
    can_edit_dates = serializers.BooleanField()
    is_next = serializers.BooleanField()


class CalendarYearSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    academic_year = serializers.CharField()
    start_date = serializers.DateField()
    end_date = serializers.DateField()
    is_active = serializers.BooleanField()
    status = serializers.CharField()
    jhs_last_term = serializers.ChoiceField(choices=Term.TermChoices.choices)
    terms = CalendarTermSerializer(many=True)


class JhsLeavingClassSerializer(serializers.Serializer):
    class_level_id = serializers.UUIDField()
    name = serializers.CharField()


class AcademicYearCalendarSerializer(serializers.Serializer):
    years = CalendarYearSerializer(many=True)
    next_year_label = serializers.CharField(allow_null=True)
    active_term_id = serializers.UUIDField(allow_null=True)
    jhs_leaving_class = JhsLeavingClassSerializer(allow_null=True)


class AcademicYearScheduleTermSerializer(serializers.Serializer):
    term = serializers.ChoiceField(choices=Term.TermChoices.choices)
    start_date = serializers.DateField()
    end_date = serializers.DateField()


class AcademicYearScheduleSerializer(serializers.Serializer):
    academic_year = serializers.CharField(max_length=9)
    terms = AcademicYearScheduleTermSerializer(many=True)

    def validate_academic_year(self, value):
        if len(value) != 9 or value[4] != '/':
            raise serializers.ValidationError('Academic year must be in YYYY/YYYY format.')
        start_year, end_year = value.split('/')
        if not (start_year.isdigit() and end_year.isdigit()):
            raise serializers.ValidationError('Academic year must be in YYYY/YYYY format.')
        if int(end_year) != int(start_year) + 1:
            raise serializers.ValidationError(
                'Academic year end must be one year after the start year.'
            )
        return value

    def validate(self, attrs):
        provided = {item['term'] for item in attrs['terms']}
        required = {choice.value for choice in Term.TermChoices}
        if provided != required:
            raise serializers.ValidationError({
                'terms': 'First, second and third term dates are required.',
            })
        return attrs


class TermSwitchSerializer(serializers.Serializer):
    acknowledge_warnings = serializers.BooleanField(required=False, default=False)


class TermSwitchPreviewSerializer(serializers.Serializer):
    can_switch = serializers.BooleanField()
    blockers = serializers.ListField(child=serializers.CharField())
    warnings = serializers.ListField(child=serializers.CharField())
    term_id = serializers.UUIDField()
    term_label = serializers.CharField()


class TransitionStreamChoiceSerializer(serializers.Serializer):
    source_stream_id = serializers.UUIDField()
    destination_stream_id = serializers.UUIDField()


class TransitionConfirmSerializer(serializers.Serializer):
    acknowledge_warnings = serializers.BooleanField(required=False, default=False)
    stream_choices = TransitionStreamChoiceSerializer(many=True, required=False, default=list)
    keep_student_ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        default=list,
    )


class JhsLastTermSerializer(serializers.Serializer):
    jhs_last_term = serializers.ChoiceField(choices=Term.TermChoices.choices)


class SchoolAlertSerializer(serializers.Serializer):
    kind = serializers.CharField()
    title = serializers.CharField()
    summary = serializers.CharField()
    count = serializers.IntegerField()
    href = serializers.CharField()


class SchoolSetupStepSerializer(serializers.Serializer):
    step = serializers.CharField()
    name = serializers.CharField()
    completed = serializers.BooleanField()
    required = serializers.BooleanField()


class SchoolSetupSerializer(serializers.ModelSerializer):
    steps = serializers.SerializerMethodField()

    class Meta:
        model = SchoolSetup
        exclude = ['completed_steps']

    @extend_schema_field(SchoolSetupStepSerializer(many=True))
    def get_steps(self, obj):
        completed = set(obj.completed_steps or [])
        return [
            {
                'step': value,
                'name': label,
                'completed': value in completed,
                'required': value not in OPTIONAL_SETUP_STEP_VALUES,
            }
            for value, label in SchoolSetup.SetupStep.choices
            if value != SchoolSetup.SetupStep.COMPLETED
        ]
