"""Final Junior High class: which term they finish, and graduating them early."""

from __future__ import annotations

from django.db import transaction
from rest_framework.exceptions import ValidationError

from academics.models import ClassLevel
from assessments.models import StudentResult
from schools.models import AcademicYear, Term
from students.models import ClassEnrollment, Student


def _folded(value: str) -> str:
    return (value or '').strip().casefold()


def is_jhs_label(name: str) -> bool:
    """True for a Junior High level or a JHS class name such as JHS 3."""
    folded = _folded(name)
    if not folded:
        return False
    compact = folded.replace(' ', '').replace('-', '').replace('_', '')
    if 'juniorhigh' in compact:
        return True
    return compact == 'jhs' or compact.startswith('jhs')


def final_active_class(school) -> ClassLevel | None:
    """Last active class in curriculum order."""
    ordered = (
        ClassLevel.objects.filter(school=school, is_migration_snapshot=False)
        .exclude(level__is_migration_snapshot=True)
        .select_related('level')
        .order_by('level__order', 'order', 'name')
    )
    last = None
    for class_level in ordered:
        if class_level.is_active and class_level.level_id and class_level.level.is_active:
            last = class_level
    return last


def jhs_leaving_class(school) -> ClassLevel | None:
    """The school's final class when that class is Junior High.

    A school that continues into Senior High does not graduate JHS 3 here.
    A primary-only school keeps the ordinary year-end rule.
    """
    last = final_active_class(school)
    if last is None:
        return None
    level_name = last.level.name if last.level_id else ''
    if is_jhs_label(level_name) or is_jhs_label(last.name):
        return last
    return None


def leaving_class_payload(class_level: ClassLevel | None) -> dict | None:
    if class_level is None:
        return None
    return {
        'class_level_id': class_level.id,
        'name': class_level.name,
    }


def is_jhs_final_term(*, term, class_level) -> bool:
    """True when this term is the configured last term for the JHS leaving class."""
    if term is None or class_level is None:
        return False
    leaving = jhs_leaving_class(class_level.school)
    if leaving is None or leaving.id != class_level.id:
        return False
    year = term.academic_year
    return term.term == (year.jhs_last_term or Term.TermChoices.THIRD_TERM)


def graduation_context_for_stream(*, school, stream, term) -> dict | None:
    """Class-page graduate action. Only the active last term of the leaving class."""
    if term is None or not term.is_active:
        return None
    if not is_jhs_final_term(term=term, class_level=stream.class_level):
        return None
    return {
        'enabled': True,
        'class_name': stream.class_level.name,
        'term_name': term.get_term_display(),
    }


def update_jhs_last_term(school, year: AcademicYear, term_key: str, *, today=None):
    from datetime import date

    from schools.services.academic_calendar import _year_status, list_academic_calendar

    today = today or date.today()
    if year.school_id != school.id:
        raise ValidationError({'academic_year': 'Academic year not found for this school.'})
    if jhs_leaving_class(school) is None:
        raise ValidationError({
            'jhs_last_term': 'This school’s final class is not Junior High.',
        })
    if term_key not in Term.TermChoices.values:
        raise ValidationError({'jhs_last_term': 'Choose first, second, or third term.'})
    if _year_status(year, today) == 'past':
        raise ValidationError({'jhs_last_term': 'Past academic years are read-only.'})

    year.jhs_last_term = term_key
    year.save(update_fields=['jhs_last_term', 'updated_at'])
    return list_academic_calendar(school, today=today)


@transaction.atomic
def graduate_stream_students(*, school, membership, stream_id, student_ids):
    """Mark selected pupils graduated without removing this term's enrollment."""
    from django.utils import timezone

    from activities.models import Activity
    from activities.services import record_activity
    from students.services import get_active_term

    if not student_ids:
        raise ValidationError({'student_ids': 'Select at least one student.'})

    term = get_active_term(school, detail='Set an active term before graduating students.')
    from academics.services.class_detail import get_stream_for_school

    stream = get_stream_for_school(school=school, stream_id=stream_id)
    context = graduation_context_for_stream(school=school, stream=stream, term=term)
    if context is None:
        raise ValidationError({
            'detail': (
                'Pupils can be graduated from this class only during the last term '
                'set for the final Junior High class.'
            ),
        })

    unique_ids = []
    seen = set()
    for raw in student_ids:
        key = str(raw)
        if key in seen:
            continue
        seen.add(key)
        unique_ids.append(raw)

    enrollments = {
        str(row.student_id): row
        for row in ClassEnrollment.objects.filter(
            term=term,
            stream=stream,
            student_id__in=unique_ids,
        ).select_related('student')
    }
    if len(enrollments) != len(unique_ids):
        raise ValidationError({
            'student_ids': 'One or more students are not in this class for the current term.',
        })

    students = []
    for key in (str(item) for item in unique_ids):
        student = enrollments[key].student
        if student.school_id != school.id:
            raise ValidationError({'student_ids': 'One or more students are not in this school.'})
        if not student.is_active:
            raise ValidationError({
                'student_ids': f'{student.first_name} {student.last_name} has already left the school.',
            })
        if student.is_graduated:
            raise ValidationError({
                'student_ids': f'{student.first_name} {student.last_name} has already graduated.',
            })
        students.append(student)

    Student.objects.filter(id__in=[student.id for student in students], school=school).update(
        is_graduated=True,
        updated_at=timezone.now(),
    )

    released_ids = set(
        StudentResult.objects.filter(
            term=term,
            stream=stream,
            student_id__in=[student.id for student in students],
            status=StudentResult.Status.RELEASED,
        ).values_list('student_id', flat=True)
    )
    missing_report_count = sum(1 for student in students if student.id not in released_ids)

    actor_name = (membership.user.get_full_name() or '').strip() or 'Admin'
    count = len(students)
    noun = 'pupil' if count == 1 else 'pupils'
    record_activity(
        school=school,
        actor=membership.user,
        verb=Activity.Verb.STUDENTS_GRADUATED,
        summary=f'{actor_name} graduated {count} {noun} from {stream.full_name}.',
        href=f'/classes/{stream.id}',
        term=term,
        target_kind='stream',
        target_id=stream.id,
        stream=stream,
    )

    return {
        'graduated_count': count,
        'missing_report_count': missing_report_count,
        'class_name': stream.class_level.name,
    }
