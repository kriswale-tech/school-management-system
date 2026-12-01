from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from students.models import Parent, Student, StudentParent


class StudentClassLevelSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class StudentStreamSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField(allow_null=True)
    full_name = serializers.CharField()
    is_default = serializers.BooleanField()

    def to_representation(self, instance):
        return {
            'id': instance.id,
            'name': instance.name or None,
            'full_name': instance.full_name,
            'is_default': instance.is_default,
        }


class PrimaryParentSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    phone_number = serializers.CharField()
    phone_number_alt = serializers.CharField(allow_blank=True)
    email = serializers.EmailField(allow_blank=True)
    relationship = serializers.CharField()


class StudentListSerializer(serializers.Serializer):
    id = serializers.UUIDField(source='student.id')
    student_id = serializers.CharField(source='student.student_id')
    first_name = serializers.CharField(source='student.first_name')
    last_name = serializers.CharField(source='student.last_name')
    other_names = serializers.CharField(source='student.other_names')
    gender = serializers.CharField(source='student.gender')
    date_of_birth = serializers.DateField(source='student.date_of_birth')
    admission_date = serializers.DateField(source='student.admission_date')
    class_level = StudentClassLevelSerializer(allow_null=True)
    stream = StudentStreamSerializer(allow_null=True)
    is_new_student = serializers.BooleanField()
    payment_status = serializers.CharField()
    is_graduated = serializers.BooleanField(source='student.is_graduated')
    is_active = serializers.BooleanField(source='student.is_active')
    leave_reason = serializers.CharField(source='student.leave_reason', allow_blank=True)
    missing_guardian = serializers.SerializerMethodField()
    primary_parent = serializers.SerializerMethodField()

    @extend_schema_field(serializers.BooleanField())
    def get_missing_guardian(self, obj) -> bool:
        if hasattr(obj, 'has_guardian'):
            return not bool(obj.has_guardian)
        return not obj.student.parent_links.exists()

    @extend_schema_field(PrimaryParentSerializer(allow_null=True))
    def get_primary_parent(self, obj):
        links = getattr(obj.student, 'primary_parent_links', None)
        if links is None:
            link = (
                obj.student.parent_links
                .filter(is_primary=True)
                .select_related('parent')
                .first()
            )
        else:
            link = links[0] if links else None

        if link is None:
            return None

        return PrimaryParentSerializer({
            'id': link.parent.id,
            'name': link.parent.name,
            'phone_number': link.parent.phone_number,
            'phone_number_alt': link.parent.phone_number_alt,
            'email': link.parent.email,
            'relationship': link.relationship,
        }).data


class StudentStatsSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    total_students = serializers.IntegerField()
    new_students = serializers.IntegerField()
    continuing_students = serializers.IntegerField()
    boys = serializers.IntegerField()
    girls = serializers.IntegerField()
    fully_paid = serializers.IntegerField()
    partially_paid = serializers.IntegerField()
    owing = serializers.IntegerField()
    no_fees = serializers.IntegerField()


class ParentListSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    phone_number = serializers.CharField()
    email = serializers.EmailField(allow_blank=True)


class GuardianInputSerializer(serializers.Serializer):
    parent_id = serializers.UUIDField(required=False, allow_null=True)
    name = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')
    phone_number = serializers.CharField(
        max_length=15,
        required=False,
        allow_blank=True,
        default='',
    )
    email = serializers.EmailField(required=False, allow_blank=True, default='')
    notify_channel = serializers.ChoiceField(
        choices=Parent.NotifyChannel.choices,
        required=False,
        default=Parent.NotifyChannel.BOTH,
    )
    relationship = serializers.ChoiceField(choices=StudentParent.RelationshipChoices.choices)

    def validate(self, attrs):
        if 'notify_channel' in attrs:
            from notifications.services.channel_policy import (
                ChannelNotAvailable,
                normalize_parent_channel,
            )

            try:
                attrs['notify_channel'] = normalize_parent_channel(attrs['notify_channel'])
            except ChannelNotAvailable as exc:
                raise serializers.ValidationError({'notify_channel': str(exc)}) from exc

        parent_id = attrs.get('parent_id')
        if parent_id:
            result = {
                'parent_id': parent_id,
                'relationship': attrs['relationship'],
            }
            if 'notify_channel' in attrs:
                result['notify_channel'] = attrs['notify_channel']
            return result

        name = (attrs.get('name') or '').strip()
        phone_number = (attrs.get('phone_number') or '').strip()
        if not name:
            raise serializers.ValidationError({'name': 'This field is required.'})
        if not phone_number:
            raise serializers.ValidationError({'phone_number': 'This field is required.'})

        return {
            'name': name,
            'phone_number': phone_number,
            'email': (attrs.get('email') or '').strip(),
            'notify_channel': attrs.get('notify_channel') or Parent.NotifyChannel.BOTH,
            'relationship': attrs['relationship'],
        }


class StudentOnboardSerializer(serializers.Serializer):
    student_id = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default='',
        help_text='Optional school-assigned student ID. Auto-generated when blank.',
    )
    first_name = serializers.CharField(max_length=255)
    last_name = serializers.CharField(max_length=255)
    other_names = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
        default='',
    )
    gender = serializers.ChoiceField(choices=Student.GenderChoices.choices)
    date_of_birth = serializers.DateField()
    admission_date = serializers.DateField()
    guardians = GuardianInputSerializer(many=True, min_length=1)
    stream_id = serializers.UUIDField()
    is_new_student = serializers.BooleanField()


class StudentClassAssignmentSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text='Stream UUID used for enrollment.')
    class_level_id = serializers.UUIDField()
    display_name = serializers.CharField()
    is_default = serializers.BooleanField()


class StudentGuardianSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text='StudentParent link id.')
    parent_id = serializers.UUIDField()
    name = serializers.CharField()
    phone_number = serializers.CharField()
    phone_number_alt = serializers.CharField(allow_blank=True)
    email = serializers.EmailField(allow_blank=True)
    address = serializers.CharField(allow_blank=True)
    notify_channel = serializers.ChoiceField(choices=Parent.NotifyChannel.choices)
    relationship = serializers.CharField()
    is_primary = serializers.BooleanField()
    is_emergency_contact = serializers.BooleanField()


class StudentDetailSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    student_id = serializers.CharField()
    full_name = serializers.CharField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()
    other_names = serializers.CharField(allow_blank=True)
    gender = serializers.CharField()
    date_of_birth = serializers.DateField()
    age = serializers.IntegerField()
    admission_date = serializers.DateField()
    address = serializers.CharField(allow_blank=True)
    is_active = serializers.BooleanField()
    is_graduated = serializers.BooleanField()
    left_at = serializers.DateTimeField(allow_null=True)
    leave_reason = serializers.CharField(allow_null=True, allow_blank=True)
    leave_notes = serializers.CharField(allow_blank=True)
    left_by_name = serializers.CharField(allow_null=True, allow_blank=True)
    is_new_student = serializers.BooleanField(allow_null=True)
    class_assignment = StudentClassAssignmentSerializer(allow_null=True)
    guardians = StudentGuardianSerializer(many=True)
    term_id = serializers.UUIDField()


class MarkStudentLeftSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=Student.LeaveReason.choices)
    notes = serializers.CharField(required=False, allow_blank=True, default='')


class StudentUpdateSerializer(serializers.Serializer):
    student_id = serializers.CharField(max_length=255, required=False)
    first_name = serializers.CharField(max_length=255, required=False)
    last_name = serializers.CharField(max_length=255, required=False)
    other_names = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    gender = serializers.ChoiceField(
        choices=Student.GenderChoices.choices,
        required=False,
    )
    date_of_birth = serializers.DateField(required=False)
    admission_date = serializers.DateField(required=False)
    address = serializers.CharField(required=False, allow_blank=True)


class GuardianUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255, required=False)
    phone_number = serializers.CharField(max_length=15, required=False)
    phone_number_alt = serializers.CharField(
        max_length=15,
        required=False,
        allow_blank=True,
    )
    email = serializers.EmailField(required=False, allow_blank=True)
    address = serializers.CharField(required=False, allow_blank=True)
    notify_channel = serializers.ChoiceField(
        choices=Parent.NotifyChannel.choices,
        required=False,
    )
    relationship = serializers.ChoiceField(
        choices=StudentParent.RelationshipChoices.choices,
        required=False,
    )
    is_primary = serializers.BooleanField(required=False)
    is_emergency_contact = serializers.BooleanField(required=False)


class GuardianCreateSerializer(GuardianInputSerializer):
    is_primary = serializers.BooleanField(required=False, default=False)
    is_emergency_contact = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        base = super().validate(attrs)
        base['is_primary'] = attrs.get('is_primary', False)
        base['is_emergency_contact'] = attrs.get('is_emergency_contact', False)
        if 'notify_channel' in attrs and 'parent_id' not in base:
            base['notify_channel'] = attrs.get('notify_channel') or Parent.NotifyChannel.BOTH
        elif 'notify_channel' in attrs and 'parent_id' in base:
            # Existing parent: allow updating channel when explicitly provided.
            base['notify_channel'] = attrs['notify_channel']
        return base


class StudentFeeItemSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    amount = serializers.DecimalField(max_digits=10, decimal_places=2)


class StudentTermFeesSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    term = serializers.CharField()
    term_name = serializers.CharField()
    total_billed = serializers.DecimalField(max_digits=12, decimal_places=2)
    total_paid = serializers.DecimalField(max_digits=12, decimal_places=2)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2)
    payment_status = serializers.CharField()
    fee_items = StudentFeeItemSerializer(many=True)


class StudentYearFeesSerializer(serializers.Serializer):
    student_id = serializers.UUIDField()
    academic_year_id = serializers.UUIDField()
    academic_year = serializers.CharField()
    total_billed = serializers.DecimalField(max_digits=12, decimal_places=2)
    total_paid = serializers.DecimalField(max_digits=12, decimal_places=2)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2)
    payment_status = serializers.CharField()
    terms = StudentTermFeesSerializer(many=True)


class StudentFeeHistorySerializer(serializers.Serializer):
    student_id = serializers.UUIDField()
    years = StudentYearFeesSerializer(many=True)


class StudentPaymentReceiptSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    receipt_number = serializers.CharField()


class StudentPaymentAllocationSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    term_label = serializers.CharField()
    amount = serializers.DecimalField(max_digits=10, decimal_places=2)


class StudentPaymentSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    term_id = serializers.UUIDField()
    term = serializers.CharField()
    term_name = serializers.CharField()
    academic_year_id = serializers.UUIDField()
    academic_year = serializers.CharField()
    amount = serializers.DecimalField(max_digits=10, decimal_places=2)
    payment_method = serializers.CharField()
    payment_method_display = serializers.CharField()
    paid_at = serializers.DateTimeField()
    payment_reference = serializers.CharField(allow_blank=True)
    legacy_receipt_number = serializers.CharField(allow_blank=True, required=False)
    is_advance = serializers.BooleanField(required=False)
    received_by = serializers.CharField(allow_blank=True)
    allocations = StudentPaymentAllocationSerializer(many=True)
    receipt = StudentPaymentReceiptSerializer(allow_null=True)