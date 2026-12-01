"""Phone numbers are stored as +233XXXXXXXXX, which is what login looks up."""

from __future__ import annotations

from accounts.models import User
from shared.helpers import format_phone_number


def canonical_phone(phone_number: str) -> str | None:
    try:
        return format_phone_number(phone_number)
    except ValueError:
        return None


def resolve_user_for_phone(phone_number: str) -> User | None:
    """Find the user for a login or invite phone, rewriting a legacy 0XXXXXXXXX row."""
    canonical = canonical_phone(phone_number)
    if canonical is None:
        return User.objects.filter(phone_number=phone_number.strip()).first()

    user = User.objects.filter(phone_number=canonical).first()
    if user is not None:
        return user

    if not canonical.startswith('+233') or len(canonical) != 13:
        return None
    legacy = User.objects.filter(phone_number=f'0{canonical[4:]}').first()
    if legacy is None:
        return None
    legacy.phone_number = canonical
    legacy.save(update_fields=['phone_number', 'updated_at'])
    return legacy
