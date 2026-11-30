"""Celery tasks for students domain."""

from pathlib import Path

from celery import shared_task
from django.conf import settings
from django.utils import timezone


@shared_task(
    bind=True,
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={'max_retries': 3},
    name='students.notify_bulk_ward_enrolled',
)
def notify_bulk_ward_enrolled_task(self, notices: list) -> dict:
    """Send ward-enrolled guardian notices for bulk-imported students.

    ``notices``: list of ``{'student_id': str, 'class_name': str}``.
    """
    from notifications.services.guardians import notify_guardians_ward_enrolled
    from students.models import Student

    notified = 0
    skipped = 0
    for notice in notices or []:
        student_id = notice.get('student_id')
        if not student_id:
            skipped += 1
            continue
        student = (
            Student.objects.select_related('school')
            .filter(id=student_id)
            .first()
        )
        if student is None:
            skipped += 1
            continue
        result = notify_guardians_ward_enrolled(
            student=student,
            class_name=notice.get('class_name') or '',
        )
        if result.get('sms') or result.get('email'):
            notified += 1
        else:
            skipped += 1

    return {
        'requested': len(notices or []),
        'notified': notified,
        'skipped': skipped,
    }


@shared_task(name='students.cleanup_bulk_import_failure_exports')
def cleanup_bulk_import_failure_exports() -> dict:
    """Delete expired student and teacher bulk-import failure downloads."""
    root = Path(settings.BULK_IMPORT_LOCAL_MEDIA_ROOT)
    expiry_by_area = {
        'students': settings.STUDENT_BULK_IMPORT_FAILURE_TTL,
        'teachers': settings.TEACHER_BULK_IMPORT_FAILURE_TTL,
    }
    now_timestamp = timezone.now().timestamp()
    deleted = 0

    for area, ttl in expiry_by_area.items():
        area_root = root / area
        if not area_root.exists():
            continue

        expires_before = now_timestamp - ttl.total_seconds()
        for path in area_root.rglob('*'):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                if path.stat().st_mtime < expires_before:
                    path.unlink()
                    deleted += 1
            except FileNotFoundError:
                continue

    return {'deleted': deleted}
