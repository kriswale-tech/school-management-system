from rest_framework import serializers


class ClassEntrySerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text='Stream UUID used for enrollment.')
    class_level_id = serializers.UUIDField()
    display_name = serializers.CharField()
    student_count = serializers.IntegerField()
    is_default = serializers.BooleanField()


class AllClassesLevelSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    order = serializers.IntegerField()
    classes = ClassEntrySerializer(many=True)


class AllClassesSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    levels = AllClassesLevelSerializer(many=True)


class ClassTeacherSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()


class ClassListItemSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text='Stream UUID.')
    name = serializers.CharField(help_text='Display name, e.g. Nursery 1 A or Nursery 1.')
    level_id = serializers.UUIDField(help_text='Department (Level) UUID.')
    level_name = serializers.CharField()
    class_level_id = serializers.UUIDField()
    class_level_name = serializers.CharField()
    students_count = serializers.IntegerField()
    subjects_count = serializers.IntegerField()
    unassigned_subjects_count = serializers.IntegerField()
    class_teacher = ClassTeacherSummarySerializer(allow_null=True)
    is_default = serializers.BooleanField()
    is_assigned = serializers.BooleanField()
    needs_attention = serializers.BooleanField()
    capacity = serializers.IntegerField(allow_null=True)


class ClassListSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    results = ClassListItemSerializer(many=True)


class ClassStatsSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    total_classes = serializers.IntegerField()
    total_students = serializers.IntegerField()
    total_teachers_assigned = serializers.IntegerField()
    unassigned_classes = serializers.IntegerField()
    assigned_classes = serializers.IntegerField()
    unassigned_class_subjects = serializers.IntegerField()
    total_class_subjects = serializers.IntegerField()
    assigned_class_subjects = serializers.IntegerField()
    empty_classes = serializers.IntegerField()
    classes_with_students = serializers.IntegerField()


class ClassDetailSerializer(serializers.Serializer):
    id = serializers.UUIDField(help_text='Stream UUID.')
    name = serializers.CharField()
    level_id = serializers.UUIDField()
    level_name = serializers.CharField()
    class_level_id = serializers.UUIDField()
    class_level_name = serializers.CharField()
    students_count = serializers.IntegerField()
    subjects_count = serializers.IntegerField()
    unassigned_subjects_count = serializers.IntegerField()
    class_teacher = ClassTeacherSummarySerializer(allow_null=True)
    class_teacher_assignment_id = serializers.UUIDField(allow_null=True)
    is_default = serializers.BooleanField()
    is_assigned = serializers.BooleanField()
    needs_attention = serializers.BooleanField()
    capacity = serializers.IntegerField(allow_null=True)
    term_id = serializers.UUIDField()


class ClassStudentSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    student_id = serializers.CharField()
    admission_date = serializers.DateField()
    is_graduated = serializers.BooleanField(required=False, default=False)
    report_released = serializers.BooleanField(required=False, default=False)


class ClassGraduationSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    class_name = serializers.CharField()
    term_name = serializers.CharField()


class ClassStudentListSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    graduation = ClassGraduationSerializer(allow_null=True, required=False, default=None)
    results = ClassStudentSerializer(many=True)


class GraduateClassStudentsSerializer(serializers.Serializer):
    student_ids = serializers.ListField(child=serializers.UUIDField(), allow_empty=False)


class ClassSubjectRowSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    kind = serializers.ChoiceField(choices=['class_subject', 'subject_group'])
    class_subject_id = serializers.UUIDField()
    subject_group_id = serializers.UUIDField(allow_null=True)
    name = serializers.CharField()
    subject_name = serializers.CharField()
    group_name = serializers.CharField(allow_null=True)
    students_count = serializers.IntegerField()
    teacher = ClassTeacherSummarySerializer(allow_null=True)
    teaching_assignment_id = serializers.UUIDField(allow_null=True)


class ClassSubjectListSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    results = ClassSubjectRowSerializer(many=True)


class SubjectClassPairingSerializer(serializers.Serializer):
    id = serializers.CharField()
    stream_id = serializers.UUIDField()
    class_name = serializers.CharField()
    kind = serializers.ChoiceField(choices=['class_subject', 'subject_group'])
    class_subject_id = serializers.UUIDField()
    subject_group_id = serializers.UUIDField(allow_null=True)
    subject_name = serializers.CharField()
    group_name = serializers.CharField(allow_null=True)
    name = serializers.CharField()
    students_count = serializers.IntegerField()
    teacher = ClassTeacherSummarySerializer(allow_null=True)
    teaching_assignment_id = serializers.UUIDField(allow_null=True)
    needs_attention = serializers.BooleanField()


class SubjectClassListSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    results = SubjectClassPairingSerializer(many=True)


class ClassTeacherOptionSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    class_teacher_summary = serializers.CharField()
    teaching_summary = serializers.CharField()


class ClassTeacherOptionListSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    results = ClassTeacherOptionSerializer(many=True)


class AssignClassTeacherSerializer(serializers.Serializer):
    teacher_id = serializers.UUIDField()


class AssignSubjectTeacherSerializer(serializers.Serializer):
    teacher_id = serializers.UUIDField()
    class_subject_id = serializers.UUIDField()
    subject_group_id = serializers.UUIDField(required=False, allow_null=True)


class LevelAssignableSubjectSerializer(serializers.Serializer):
    subject_id = serializers.UUIDField()
    name = serializers.CharField()
    classes_count = serializers.IntegerField()
    assigned_classes_count = serializers.IntegerField()


class LevelAssignableSubjectListSerializer(serializers.Serializer):
    level_id = serializers.UUIDField()
    level_name = serializers.CharField()
    results = LevelAssignableSubjectSerializer(many=True)


class AssignLevelSubjectTeacherSerializer(serializers.Serializer):
    teacher_id = serializers.UUIDField()
    subject_id = serializers.UUIDField()


class LevelSubjectTeacherAssignResultSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    level_id = serializers.UUIDField()
    level_name = serializers.CharField()
    subject_id = serializers.UUIDField()
    subject_name = serializers.CharField()
    assigned_count = serializers.IntegerField()
    replaced_count = serializers.IntegerField()
    skipped_grouped_classes = serializers.ListField(child=serializers.CharField())


class TeachingAssignmentDetailSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    class_subject_id = serializers.UUIDField()
    class_level_id = serializers.UUIDField()
    class_level_name = serializers.CharField()
    subject_id = serializers.UUIDField()
    subject_name = serializers.CharField()
    subject_label = serializers.CharField()
    stream_id = serializers.UUIDField(allow_null=True)
    stream_name = serializers.CharField(allow_null=True)
    subject_group_id = serializers.UUIDField(allow_null=True)
    subject_group_name = serializers.CharField(allow_null=True)
    display_class_name = serializers.CharField()
    students_count = serializers.IntegerField()
    unassigned_students_count = serializers.IntegerField()
    is_grouped = serializers.BooleanField()
    view_stream_id = serializers.UUIDField(allow_null=True)
    term_id = serializers.UUIDField()


class SubjectGroupCandidateSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    full_name = serializers.CharField()
    student_id = serializers.CharField()
    status = serializers.ChoiceField(
        choices=['unassigned', 'this_group', 'other_group'],
    )
    current_group_id = serializers.UUIDField(allow_null=True)
    current_group_name = serializers.CharField(allow_null=True)
    selectable = serializers.BooleanField()


class SubjectGroupCandidateListSerializer(serializers.Serializer):
    term_id = serializers.UUIDField()
    subject_group_id = serializers.UUIDField()
    subject_group_name = serializers.CharField()
    unassigned_students_count = serializers.IntegerField()
    results = SubjectGroupCandidateSerializer(many=True)


class SubjectGroupStudentIdsSerializer(serializers.Serializer):
    student_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=False,
    )
