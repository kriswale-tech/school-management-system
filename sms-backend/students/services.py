from decimal import Decimal
import re
from uuid import UUID

from django.db import transaction
from django.db.models import (
    Case,
    CharField,
    DecimalField,
    Exists,
    F,
    OuterRef,
    Prefetch,
    Q,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from rest_framework.exceptions import NotFound, ValidationError

from academics.models import ClassStream
from fees.models import StudentFee
from schools.models import Term
from shared.helpers import format_phone_number
from students.filters import student_text_search_q
from students.models import ClassEnrollment, Parent, Student, StudentParent


def get_active_term(school, *, detail='Set an active term before viewing students.'):
    term = (
        Term.objects.filter(school=school, is_active=True)
        .select_related('academic_year')
        .first()
    )
    if term is None:
        raise ValidationError({'detail': detail})
    return term


def resolve_term(school, term_id=None):
    if term_id:
        term = (
            Term.objects.filter(school=school, id=term_id)
            .select_related('academic_year')
            .first()
        )
        if term is None:
            raise ValidationError({'term': 'Term not found in this school.'})
        return term
    return get_active_term(school)


def school_initials(name: str) -> str:
    words = re.findall(r'[A-Za-z0-9]+', name or '')
    if not words:
        return 'SCH'
    initials = ''.join(word[0].upper() for word in words)
    return initials[:6] or 'SCH'


def student_id_prefix_for(school) -> str:
    prefix = (getattr(school, 'student_id_prefix', '') or '').strip().upper()
    if prefix:
        return prefix
    return school_initials(school.name)


def generate_student_id(*, school) -> str:
    prefix = student_id_prefix_for(school)
    pattern = f'{prefix}-'
    existing = (
        Student.objects.select_for_update()
        .filter(school=school, student_id__startswith=pattern)
        .values_list('student_id', flat=True)
    )
    max_n = 0
    for student_id in existing:
        suffix = student_id[len(pattern):]
        if suffix.isdigit():
            max_n = max(max_n, int(suffix))
    return f'{prefix}-{max_n + 1:04d}'


def normalize_provided_student_id(value: str | None) -> str:
    return (value or '').strip()


def assert_student_id_available(*, school, student_id: str, exclude_student_id=None) -> None:
    queryset = Student.objects.filter(school=school, student_id=student_id)
    if exclude_student_id is not None:
        queryset = queryset.exclude(id=exclude_student_id)
    if queryset.exists():
        raise ValidationError({
            'student_id': 'A student with this ID already exists for this school.',
        })


def resolve_student_id(*, school, student_id: str | None = '') -> str:
    """Use a school-provided ID when present; otherwise auto-generate."""
    provided = normalize_provided_student_id(student_id)
    if provided:
        assert_student_id_available(school=school, student_id=provided)
        return provided
    return generate_student_id(school=school)


def _annotate_payment_totals(queryset, *, term):
    """Annotate billed/paid via subqueries to avoid join multiplication."""
    from fees.services.ledger import paid_toward_term_subquery

    decimal_field = DecimalField(max_digits=12, decimal_places=2)
    billed_sq = (
        StudentFee.objects.filter(student_id=OuterRef('student_id'), term=term)
        .values('student_id')
        .annotate(total=Sum('amount'))
        .values('total')[:1]
    )
    return queryset.annotate(
        total_billed=Coalesce(
            Subquery(billed_sq, output_field=decimal_field),
            Value(Decimal('0.00')),
            output_field=decimal_field,
        ),
        total_paid=paid_toward_term_subquery(term=term),
    )


def _annotate_payment_status(queryset):
    return queryset.annotate(
        payment_status=Case(
            When(
                total_billed__gt=0,
                total_paid__gte=F('total_billed'),
                then=Value('fully_paid'),
            ),
            When(total_paid__gt=0, then=Value('partially_paid')),
            When(total_billed__gt=0, then=Value('owing')),
            default=Value('no_fees'),
            output_field=CharField(),
        ),
    )


def list_enrollments_for_term(*, school, term):
    queryset = ClassEnrollment.objects.filter(
        student__school=school,
        term=term,
    ).select_related(
        'student',
        'class_level',
        'class_level__level',
        'stream',
    ).prefetch_related(
        Prefetch(
            'student__parent_links',
            queryset=StudentParent.objects.filter(
                is_primary=True,
            ).select_related('parent'),
            to_attr='primary_parent_links',
        ),
    ).order_by(
        'student__last_name',
        'student__first_name',
    )
    queryset = _annotate_has_guardian(queryset)
    queryset = _annotate_payment_totals(queryset, term=term)
    return _annotate_payment_status(queryset)


class RosterRow:
    """List row for a student who is not on the current-term enrollment list."""

    def __init__(self, student, enrollment=None):
        self.student = student
        self.class_level = enrollment.class_level if enrollment is not None else None
        self.stream = enrollment.stream if enrollment is not None else None
        self.is_new_student = enrollment.is_new_student if enrollment is not None else False
        self.payment_status = 'no_fees'
        self.has_guardian = bool(getattr(student, 'has_guardian', False))


def list_former_students(*, school, status, params):
    """Graduated students, or students marked left, with search and class filters."""
    if status == 'graduated':
        queryset = Student.objects.filter(school=school, is_graduated=True)
    elif status == 'left':
        queryset = Student.objects.filter(
            school=school,
            is_active=False,
            is_graduated=False,
        )
    else:
        raise ValidationError({'status': 'Choose enrolled, graduated, or left.'})
    return _filter_student_roster(queryset, params)


def students_matching_default_search(*, school, enrolled_ids, params):
    """Active roster matches, plus left or graduated students the search names."""
    extras = _filter_student_roster(
        Student.objects.filter(school=school).filter(
            Q(is_graduated=True) | Q(is_active=False),
        ),
        params,
    )
    return _roster_students(
        Student.objects.filter(school=school).filter(
            Q(id__in=enrolled_ids) | Q(id__in=extras.order_by().values('id')),
        ),
    )


def _filter_student_roster(queryset, params):
    search = (params.get('search') or '').strip()
    if search:
        queryset = queryset.filter(student_text_search_q(search))

    latest = ClassEnrollment.objects.filter(student_id=OuterRef('pk')).order_by(
        '-term__start_date',
        '-created_at',
    )
    queryset = queryset.annotate(
        last_class_level_id=Subquery(latest.values('class_level_id')[:1]),
        last_stream_id=Subquery(latest.values('stream_id')[:1]),
        last_is_new_student=Subquery(latest.values('is_new_student')[:1]),
        has_guardian=Exists(
            StudentParent.objects.filter(student_id=OuterRef('pk')),
        ),
    )

    class_level = _query_uuid(params, 'class_level')
    if class_level is not None:
        queryset = queryset.filter(last_class_level_id=class_level)
    stream = _query_uuid(params, 'stream')
    if stream is not None:
        queryset = queryset.filter(last_stream_id=stream)

    missing_guardian = _query_bool(params, 'missing_guardian')
    if missing_guardian is True:
        queryset = queryset.filter(has_guardian=False)
    elif missing_guardian is False:
        queryset = queryset.filter(has_guardian=True)

    is_new_student = _query_bool(params, 'is_new_student')
    if is_new_student is not None:
        queryset = queryset.filter(last_is_new_student=is_new_student)

    return _roster_students(queryset)


def _roster_students(queryset):
    if 'has_guardian' not in queryset.query.annotations:
        queryset = queryset.annotate(
            has_guardian=Exists(
                StudentParent.objects.filter(student_id=OuterRef('pk')),
            ),
        )
    return queryset.prefetch_related(
        Prefetch(
            'parent_links',
            queryset=StudentParent.objects.filter(is_primary=True).select_related('parent'),
            to_attr='primary_parent_links',
        ),
    ).order_by('last_name', 'first_name')


def roster_rows_for_students(students):
    if not students:
        return []
    student_ids = [student.id for student in students]
    latest = {}
    enrollments = (
        ClassEnrollment.objects.filter(student_id__in=student_ids)
        .select_related('class_level', 'stream', 'term')
        .order_by('-term__start_date', '-created_at')
    )
    for enrollment in enrollments:
        latest.setdefault(enrollment.student_id, enrollment)
    return [RosterRow(student, latest.get(student.id)) for student in students]


def _query_uuid(params, key):
    raw = (params.get(key) or '').strip()
    if not raw:
        return None
    try:
        return UUID(raw)
    except ValueError as exc:
        raise ValidationError({key: 'Enter a valid id.'}) from exc


def _query_bool(params, key):
    if key not in params:
        return None
    raw = params.get(key)
    if raw is None or raw == '':
        return None
    lowered = str(raw).lower()
    if lowered in {'true', '1'}:
        return True
    if lowered in {'false', '0'}:
        return False
    raise ValidationError({key: 'Choose true or false.'})


def _annotate_has_guardian(queryset):
    return queryset.annotate(
        has_guardian=Exists(
            StudentParent.objects.filter(student_id=OuterRef('student_id')),
        ),
    )


def count_students_missing_guardian(*, school, term) -> int:
    return list_enrollments_for_term(school=school, term=term).filter(has_guardian=False).count()


def get_enrollment_for_student(*, school, term, student):
    return list_enrollments_for_term(school=school, term=term).filter(student=student).first()


def get_student_stats(*, school, term, active_only=False):
    enrollments = list_enrollments_for_term(school=school, term=term)
    if active_only:
        enrollments = enrollments.filter(
            student__is_active=True,
            student__is_graduated=False,
        )

    return {
        'term_id': term.id,
        'total_students': enrollments.count(),
        'new_students': enrollments.filter(is_new_student=True).count(),
        'continuing_students': enrollments.filter(is_new_student=False).count(),
        'boys': enrollments.filter(student__gender=Student.GenderChoices.MALE).count(),
        'girls': enrollments.filter(student__gender=Student.GenderChoices.FEMALE).count(),
        'fully_paid': enrollments.filter(payment_status='fully_paid').count(),
        'partially_paid': enrollments.filter(payment_status='partially_paid').count(),
        'owing': enrollments.filter(payment_status='owing').count(),
        'no_fees': enrollments.filter(payment_status='no_fees').count(),
    }


def _resolve_stream(*, school, stream_id):
    stream = (
        ClassStream.objects.select_related('class_level', 'class_level__level')
        .filter(
            id=stream_id,
            class_level__school=school,
            is_active=True,
            is_migration_snapshot=False,
            class_level__is_active=True,
            class_level__is_migration_snapshot=False,
            class_level__level__is_active=True,
            class_level__level__is_migration_snapshot=False,
        )
        .first()
    )
    if stream is None:
        raise ValidationError({'stream_id': 'Stream not found in this school.'})
    return stream


def list_parents_for_school(*, school):
    return Parent.objects.filter(school=school).order_by('name')


def _normalized_notify_channel(value: str) -> str:
    from notifications.services.channel_policy import (
        ChannelNotAvailable,
        normalize_parent_channel,
    )

    if value not in Parent.NotifyChannel.values:
        raise ValidationError({'notify_channel': 'Invalid notification channel.'})
    try:
        return normalize_parent_channel(value)
    except ChannelNotAvailable as exc:
        raise ValidationError({'notify_channel': str(exc)}) from exc


def _get_or_create_parent(*, school, guardian):
    try:
        phone = format_phone_number(guardian['phone_number'])
    except ValueError as exc:
        raise ValidationError({'phone_number': str(exc)}) from exc

    notify_channel = _normalized_notify_channel(
        guardian.get('notify_channel') or Parent.NotifyChannel.BOTH,
    )

    parent, created = Parent.objects.get_or_create(
        school=school,
        phone_number=phone,
        defaults={
            'name': guardian['name'].strip(),
            'email': (guardian.get('email') or '').strip(),
            'notify_channel': notify_channel,
        },
    )
    if not created:
        updates = []
        name = guardian['name'].strip()
        email = (guardian.get('email') or '').strip()
        if name and parent.name != name:
            parent.name = name
            updates.append('name')
        if email and not parent.email:
            parent.email = email
            updates.append('email')
        if 'notify_channel' in guardian and parent.notify_channel != notify_channel:
            parent.notify_channel = notify_channel
            updates.append('notify_channel')
        if updates:
            parent.save(update_fields=[*updates, 'updated_at'])
    return parent


def _resolve_parent(*, school, guardian):
    parent_id = guardian.get('parent_id')
    if parent_id:
        parent = Parent.objects.filter(school=school, id=parent_id).first()
        if parent is None:
            raise ValidationError({'parent_id': 'Parent not found in this school.'})
        notify_channel = guardian.get('notify_channel')
        if notify_channel:
            notify_channel = _normalized_notify_channel(notify_channel)
            if parent.notify_channel != notify_channel:
                parent.notify_channel = notify_channel
                parent.save(update_fields=['notify_channel', 'updated_at'])
        return parent
    return _get_or_create_parent(school=school, guardian=guardian)


@transaction.atomic
def onboard_student(
    *,
    school,
    first_name,
    last_name,
    gender,
    date_of_birth,
    admission_date,
    guardians,
    stream_id,
    is_new_student,
    other_names='',
    student_id='',
):
    if not guardians:
        raise ValidationError({'guardians': 'At least one guardian is required.'})

    from billing.services.capacity import ensure_can_add_students

    ensure_can_add_students(school, additional=1)

    term = get_active_term(school)
    stream = _resolve_stream(school=school, stream_id=stream_id)
    resolved_student_id = resolve_student_id(school=school, student_id=student_id)

    student = Student.objects.create(
        school=school,
        student_id=resolved_student_id,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        other_names=(other_names or '').strip(),
        gender=gender,
        date_of_birth=date_of_birth,
        admission_date=admission_date,
    )

    seen_parent_ids = set()
    for index, guardian in enumerate(guardians):
        parent = _resolve_parent(school=school, guardian=guardian)
        if parent.id in seen_parent_ids:
            raise ValidationError({
                'guardians': 'Duplicate guardians are not allowed.',
            })
        seen_parent_ids.add(parent.id)

        StudentParent.objects.create(
            student=student,
            parent=parent,
            relationship=guardian['relationship'],
            is_primary=(index == 0),
        )

    create_class_enrollment(
        student=student,
        term=term,
        stream=stream,
        is_new_student=is_new_student,
    )
    from notifications.services.guardians import schedule_ward_enrolled_notice

    schedule_ward_enrolled_notice(
        student_id=student.id,
        class_name=stream.full_name,
    )
    return get_enrollment_for_student(school=school, term=term, student=student)

def create_class_enrollment(*, student, term, stream, is_new_student=False):
    if student.is_graduated:
        raise ValidationError({
            'student': 'This student has graduated. Clear graduation before enrolling them.',
        })
    if not student.is_active:
        raise ValidationError({
            'student': 'This student has left the school. Reactivate them before enrolling.',
        })
    enrollment = ClassEnrollment.objects.create(
        student=student,
        term=term,
        stream=stream,
        is_new_student=is_new_student,
    )
    from fees.services.fees import ensure_enrollment_fees

    ensure_enrollment_fees(enrollment)

    from activities.models import Activity
    from activities.services import record_activity

    name = ' '.join(
        part
        for part in (student.first_name, student.other_names, student.last_name)
        if part
    ).strip()
    record_activity(
        school=student.school,
        verb=Activity.Verb.STUDENT_ENROLLED,
        summary=f'{name} enrolled in {stream.full_name}.',
        href=f'/students/{student.id}',
        term=term,
        target_kind='student',
        target_id=student.id,
        stream=stream,
    )
    return enrollment


def get_student(*, school, student_id):
    student = (
        Student.objects.filter(school=school, id=student_id)
        .select_related('left_by')
        .prefetch_related(
            Prefetch(
                'parent_links',
                queryset=StudentParent.objects.select_related('parent').order_by(
                    '-is_primary',
                    'created_at',
                ),
            ),
        )
        .first()
    )
    if student is None:
        raise NotFound({'detail': 'Student not found in this school.'})
    return student


def get_student_active_enrollment(*, school, student, term=None):
    term = term or get_active_term(school)
    return (
        ClassEnrollment.objects.filter(student=student, term=term)
        .select_related('stream', 'class_level')
        .first()
    )


def compute_age(date_of_birth, *, today=None):
    from datetime import date as date_cls

    today = today or date_cls.today()
    years = today.year - date_of_birth.year
    if (today.month, today.day) < (date_of_birth.month, date_of_birth.day):
        years -= 1
    return years


def build_student_detail(*, school, student, term=None):
    term = term or get_active_term(school)
    enrollment = get_student_active_enrollment(school=school, student=student, term=term)

    class_payload = None
    is_new_student = None
    if enrollment is not None:
        stream = enrollment.stream
        class_payload = {
            'id': stream.id,
            'class_level_id': enrollment.class_level_id,
            'display_name': (
                enrollment.class_level.name
                if stream.is_default
                else stream.full_name
            ),
            'is_default': stream.is_default,
        }
        is_new_student = enrollment.is_new_student

    guardians = [
        {
            'id': link.id,
            'parent_id': link.parent_id,
            'name': link.parent.name,
            'phone_number': link.parent.phone_number,
            'phone_number_alt': link.parent.phone_number_alt,
            'email': link.parent.email,
            'address': link.parent.address,
            'notify_channel': link.parent.notify_channel,
            'relationship': link.relationship,
            'is_primary': link.is_primary,
            'is_emergency_contact': link.is_emergency_contact,
        }
        for link in student.parent_links.all()
    ]

    other = (student.other_names or '').strip()
    full_name = f'{student.first_name} {other} {student.last_name}'.replace('  ', ' ').strip()
    if not other:
        full_name = f'{student.first_name} {student.last_name}'

    return {
        'id': student.id,
        'student_id': student.student_id,
        'full_name': full_name,
        'first_name': student.first_name,
        'last_name': student.last_name,
        'other_names': student.other_names,
        'gender': student.gender,
        'date_of_birth': student.date_of_birth,
        'age': compute_age(student.date_of_birth),
        'admission_date': student.admission_date,
        'address': student.address,
        'is_active': student.is_active,
        'is_graduated': student.is_graduated,
        'left_at': student.left_at,
        'leave_reason': student.leave_reason or None,
        'leave_notes': student.leave_notes or '',
        'left_by_name': (
            student.left_by.get_full_name().strip()
            if student.left_by_id and student.left_by.get_full_name().strip()
            else None
        ),
        'is_new_student': is_new_student,
        'class_assignment': class_payload,
        'guardians': guardians,
        'term_id': term.id,
    }


@transaction.atomic
def update_student(*, school, student_id, actor=None, display_student_id=None, **fields):
    if display_student_id is not None:
        fields['student_id'] = display_student_id
    student = get_student(school=school, student_id=student_id)
    allowed = {
        'first_name',
        'last_name',
        'other_names',
        'gender',
        'date_of_birth',
        'admission_date',
        'address',
        'student_id',
    }
    updates = []
    for key, value in fields.items():
        if key not in allowed:
            continue
        if key in ('first_name', 'last_name', 'other_names', 'address', 'student_id') and isinstance(
            value,
            str,
        ):
            value = value.strip()
        if key == 'student_id':
            if not value:
                raise ValidationError({'student_id': 'Student ID cannot be blank.'})
            if value != student.student_id:
                assert_student_id_available(
                    school=school,
                    student_id=value,
                    exclude_student_id=student.id,
                )
        if getattr(student, key) == value:
            continue
        setattr(student, key, value)
        updates.append(key)
    if updates:
        student.save(update_fields=[*updates, 'updated_at'])
        from activities.models import Activity
        from activities.services import record_activity

        term = Term.objects.filter(school=school, is_active=True).first()
        enrollment = (
            ClassEnrollment.objects.filter(student=student, term=term)
            .select_related('stream')
            .first()
            if term is not None
            else None
        )
        name = _student_display_name(student)
        actor_name = (
            (actor.get_full_name() or '').strip() if actor is not None else 'Someone'
        ) or 'Someone'
        changed = ', '.join(updates)
        record_activity(
            school=school,
            actor=actor,
            verb=Activity.Verb.STUDENT_UPDATED,
            summary=f'{actor_name} updated {name} ({changed}).',
            href=f'/students/{student.id}',
            term=term,
            target_kind='student',
            target_id=student.id,
            stream=enrollment.stream if enrollment else None,
        )
    return build_student_detail(
        school=school,
        student=get_student(school=school, student_id=student.id),
    )


@transaction.atomic
def clear_student_graduation(*, school, student_id):
    student = get_student(school=school, student_id=student_id)
    if not student.is_graduated:
        raise ValidationError({'student': 'This student has not graduated.'})
    if student.is_active:
        from billing.services.capacity import ensure_can_add_students

        ensure_can_add_students(school, additional=1)
    student.is_graduated = False
    student.save(update_fields=['is_graduated', 'updated_at'])
    return build_student_detail(
        school=school,
        student=get_student(school=school, student_id=student.id),
    )


def _student_display_name(student) -> str:
    return ' '.join(
        part
        for part in (student.first_name, student.other_names, student.last_name)
        if part
    ).strip()


def _assert_can_mark_student_left(*, school, membership, student):
    """Admins: any student. Class teachers: only students in their active-term class."""
    from accounts.models import User
    from accounts.services.access_scope import resolve_access_scope
    from teachers.models import ClassTeacher

    if membership.role == User.RoleChoices.ADMIN:
        return

    scope = resolve_access_scope(membership)
    if not scope.is_class_teacher:
        raise ValidationError({
            'detail': 'Only admins and class teachers can mark a student as left.',
        })

    term = get_active_term(school)
    enrollment = (
        ClassEnrollment.objects.filter(student=student, term=term)
        .select_related('stream')
        .first()
    )
    if enrollment is None:
        raise ValidationError({
            'detail': 'This student is not enrolled in the active term.',
        })

    class_teacher_rows = ClassTeacher.objects.filter(
        teacher_id=membership.user_id,
        term=term,
        class_level_id=enrollment.class_level_id,
    )
    allowed = False
    for row in class_teacher_rows:
        if row.stream_id is None or row.stream_id == enrollment.stream_id:
            allowed = True
            break
    if not allowed:
        raise ValidationError({
            'detail': 'You can only mark students in your own class as left.',
        })


@transaction.atomic
def mark_student_left(*, school, membership, student_id, reason, notes=''):
    student = get_student(school=school, student_id=student_id)
    _assert_can_mark_student_left(school=school, membership=membership, student=student)

    if student.is_graduated:
        raise ValidationError({
            'detail': 'Graduated students cannot be marked as left. Clear graduation first if needed.',
        })
    if not student.is_active:
        raise ValidationError({'detail': 'This student has already left the school.'})

    if reason not in Student.LeaveReason.values:
        raise ValidationError({
            'reason': f'Invalid reason. Use one of: {", ".join(Student.LeaveReason.values)}.',
        })

    from django.utils import timezone

    from activities.models import Activity
    from activities.services import record_activity

    term = get_active_term(school)
    enrollment = (
        ClassEnrollment.objects.filter(student=student, term=term)
        .select_related('stream')
        .first()
    )

    notes = (notes or '').strip()
    student.is_active = False
    student.left_at = timezone.now()
    student.leave_reason = reason
    student.leave_notes = notes
    student.left_by = membership.user
    student.save(
        update_fields=[
            'is_active',
            'left_at',
            'leave_reason',
            'leave_notes',
            'left_by',
            'updated_at',
        ]
    )

    reason_label = Student.LeaveReason(reason).label
    name = _student_display_name(student)
    actor_name = membership.user.get_full_name().strip() or 'Someone'
    summary = f'{actor_name} marked {name} as left ({reason_label}).'
    if notes:
        summary = f'{summary} Note: {notes[:120]}'

    record_activity(
        school=school,
        actor=membership.user,
        verb=Activity.Verb.STUDENT_LEFT,
        summary=summary[:500],
        href=f'/students/{student.id}',
        term=term,
        target_kind='student',
        target_id=student.id,
        stream=enrollment.stream if enrollment else None,
    )

    return build_student_detail(
        school=school,
        student=get_student(school=school, student_id=student.id),
    )


@transaction.atomic
def reactivate_student(*, school, membership, student_id):
    """Admin-only: restore an inactive (left) student so they can be enrolled again."""
    from accounts.models import User

    if membership.role != User.RoleChoices.ADMIN:
        raise ValidationError({'detail': 'Only admins can reactivate students.'})

    student = get_student(school=school, student_id=student_id)
    if student.is_active:
        raise ValidationError({'detail': 'This student is already active.'})
    if student.is_graduated:
        raise ValidationError({
            'detail': 'Clear graduation before reactivating this student.',
        })

    from activities.models import Activity
    from activities.services import record_activity
    from billing.services.capacity import ensure_can_add_students

    ensure_can_add_students(school, additional=1)

    previous_reason = student.leave_reason
    student.is_active = True
    student.left_at = None
    student.leave_reason = ''
    student.leave_notes = ''
    student.left_by = None
    student.save(
        update_fields=[
            'is_active',
            'left_at',
            'leave_reason',
            'leave_notes',
            'left_by',
            'updated_at',
        ]
    )

    term = Term.objects.filter(school=school, is_active=True).first()
    name = _student_display_name(student)
    actor_name = membership.user.get_full_name().strip() or 'Admin'
    reason_bit = ''
    if previous_reason:
        reason_bit = f' (was: {Student.LeaveReason(previous_reason).label})'
    record_activity(
        school=school,
        actor=membership.user,
        verb=Activity.Verb.STUDENT_REACTIVATED,
        summary=f'{actor_name} reactivated {name}{reason_bit}.',
        href=f'/students/{student.id}',
        term=term,
        target_kind='student',
        target_id=student.id,
    )

    return build_student_detail(
        school=school,
        student=get_student(school=school, student_id=student.id),
    )


def list_student_guardians(*, school, student_id):
    student = get_student(school=school, student_id=student_id)
    return build_student_detail(school=school, student=student)['guardians']


def _get_student_parent_link(*, school, student_id, link_id):
    link = (
        StudentParent.objects.select_related('parent', 'student')
        .filter(
            id=link_id,
            student_id=student_id,
            student__school=school,
        )
        .first()
    )
    if link is None:
        raise NotFound({'detail': 'Guardian association not found for this student.'})
    return link


def _serialize_guardian_link(link):
    return {
        'id': link.id,
        'parent_id': link.parent_id,
        'name': link.parent.name,
        'phone_number': link.parent.phone_number,
        'phone_number_alt': link.parent.phone_number_alt,
        'email': link.parent.email,
        'address': link.parent.address,
        'notify_channel': link.parent.notify_channel,
        'relationship': link.relationship,
        'is_primary': link.is_primary,
        'is_emergency_contact': link.is_emergency_contact,
    }


@transaction.atomic
def add_student_guardian(*, school, student_id, guardian):
    student = get_student(school=school, student_id=student_id)
    parent = _resolve_parent(school=school, guardian=guardian)
    if StudentParent.objects.filter(student=student, parent=parent).exists():
        raise ValidationError({'detail': 'This guardian is already linked to the student.'})

    notify_channel = guardian.get('notify_channel')
    if notify_channel:
        notify_channel = _normalized_notify_channel(notify_channel)
        if parent.notify_channel != notify_channel:
            parent.notify_channel = notify_channel
            parent.save(update_fields=['notify_channel', 'updated_at'])

    make_primary = guardian.get('is_primary', False)
    if make_primary:
        StudentParent.objects.filter(student=student, is_primary=True).update(is_primary=False)

    has_primary = StudentParent.objects.filter(student=student, is_primary=True).exists()
    link = StudentParent.objects.create(
        student=student,
        parent=parent,
        relationship=guardian['relationship'],
        is_primary=make_primary or not has_primary,
        is_emergency_contact=guardian.get('is_emergency_contact', False),
    )
    return _serialize_guardian_link(link)


@transaction.atomic
def update_student_guardian(*, school, student_id, link_id, actor=None, **fields):
    link = _get_student_parent_link(school=school, student_id=student_id, link_id=link_id)
    parent = link.parent

    parent_updates = []
    for key in ('name', 'phone_number', 'phone_number_alt', 'email', 'address', 'notify_channel'):
        if key not in fields:
            continue
        value = fields[key]
        if key == 'phone_number':
            try:
                value = format_phone_number(value)
            except ValueError as exc:
                raise ValidationError({'phone_number': str(exc)}) from exc
            if (
                Parent.objects.filter(school=school, phone_number=value)
                .exclude(id=parent.id)
                .exists()
            ):
                raise ValidationError({
                    'phone_number': 'Another parent in this school already uses this phone number.',
                })
        elif key == 'notify_channel':
            value = _normalized_notify_channel(value)
        elif isinstance(value, str) and key != 'email':
            value = value.strip()
        elif key == 'email' and isinstance(value, str):
            value = value.strip()
        if getattr(parent, key) == value:
            continue
        setattr(parent, key, value)
        parent_updates.append(key)
    if parent_updates:
        parent.save(update_fields=[*parent_updates, 'updated_at'])

    link_updates = []
    if 'relationship' in fields:
        if link.relationship != fields['relationship']:
            link.relationship = fields['relationship']
            link_updates.append('relationship')
    if 'is_emergency_contact' in fields:
        if link.is_emergency_contact != fields['is_emergency_contact']:
            link.is_emergency_contact = fields['is_emergency_contact']
            link_updates.append('is_emergency_contact')
    if fields.get('is_primary') is True and not link.is_primary:
        StudentParent.objects.filter(student_id=student_id, is_primary=True).update(
            is_primary=False,
        )
        link.is_primary = True
        link_updates.append('is_primary')
    elif fields.get('is_primary') is False and link.is_primary:
        raise ValidationError({
            'is_primary': 'Promote another guardian to primary instead of unsetting this one.',
        })

    if link_updates:
        link.save(update_fields=[*link_updates, 'updated_at'])

    if parent_updates or link_updates:
        from activities.models import Activity
        from activities.services import record_activity

        student = link.student
        term = Term.objects.filter(school=school, is_active=True).first()
        enrollment = (
            ClassEnrollment.objects.filter(student=student, term=term)
            .select_related('stream')
            .first()
            if term is not None
            else None
        )
        name = _student_display_name(student)
        actor_name = (
            (actor.get_full_name() or '').strip() if actor is not None else 'Someone'
        ) or 'Someone'
        record_activity(
            school=school,
            actor=actor,
            verb=Activity.Verb.GUARDIAN_UPDATED,
            summary=f'{actor_name} updated a guardian for {name}.',
            href=f'/students/{student.id}',
            term=term,
            target_kind='student',
            target_id=student.id,
            stream=enrollment.stream if enrollment else None,
        )

    link.refresh_from_db()
    return _serialize_guardian_link(
        StudentParent.objects.select_related('parent').get(id=link.id),
    )


@transaction.atomic
def remove_student_guardian(*, school, student_id, link_id):
    link = _get_student_parent_link(school=school, student_id=student_id, link_id=link_id)
    remaining = StudentParent.objects.filter(student_id=student_id).exclude(id=link.id)
    if not remaining.exists():
        raise ValidationError({
            'detail': 'Cannot remove the last guardian. A student must have at least one.',
        })

    was_primary = link.is_primary
    link.delete()

    if was_primary:
        next_link = remaining.order_by('created_at').first()
        if next_link is not None:
            next_link.is_primary = True
            next_link.save(update_fields=['is_primary', 'updated_at'])
