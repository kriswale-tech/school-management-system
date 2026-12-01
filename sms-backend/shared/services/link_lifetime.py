"""How long a parent download link stays valid.

The platform settings page stores this in days. The environment variables
only seed a new database. A token records the expiry it was given, so a later
change does not shorten or extend links that were already sent. Older tokens
with no stored expiry still use the lifetime that is in force when they are opened.
"""

from __future__ import annotations

import os
import time

from django.core import signing

DAY_SECONDS = 24 * 60 * 60
MIN_LINK_DAYS = 1
MAX_LINK_DAYS = 365

_LINKS = {
    'receipt': ('receipt_link_days', 'RECEIPT_LINK_MAX_AGE_SECONDS', 30),
    'report': ('report_link_days', 'REPORT_LINK_MAX_AGE_SECONDS', 30),
    'fee_schedule': ('fee_schedule_link_days', 'FEE_SCHEDULE_LINK_MAX_AGE_SECONDS', 90),
}


def clamp_link_days(value: int) -> int:
    return max(MIN_LINK_DAYS, min(MAX_LINK_DAYS, int(value)))


def days_from_env(name: str, default_days: int) -> int:
    raw = (os.getenv(name) or '').strip()
    if not raw:
        return default_days
    try:
        seconds = int(raw)
    except ValueError:
        return default_days
    if seconds <= 0:
        return default_days
    return clamp_link_days(round(seconds / DAY_SECONDS) or 1)


def initial_link_days() -> dict[str, int]:
    """Values used when the platform settings row is first created."""
    return {
        field: days_from_env(env_name, default)
        for field, env_name, default in _LINKS.values()
    }


def max_age_seconds(kind: str) -> int:
    field, env_name, default_days = _LINKS[kind]
    from platform_admin.services.settings import get_platform_settings

    days = getattr(get_platform_settings(refresh=True), field, None)
    if days is None:
        days = days_from_env(env_name, default_days)
    return clamp_link_days(days) * DAY_SECONDS


def dump_link(payload: dict, *, salt: str, max_age_seconds: int) -> str:
    body = dict(payload)
    body['exp'] = int(time.time()) + int(max_age_seconds)
    return signing.dumps(body, salt=salt)


def load_link(token: str, *, salt: str, legacy_max_age_seconds: int) -> dict:
    """Return the payload, or raise SignatureExpired / BadSignature."""
    payload = signing.loads(token, salt=salt)
    exp = payload.get('exp')
    if exp is None:
        return signing.loads(token, salt=salt, max_age=legacy_max_age_seconds)
    if int(time.time()) > int(exp):
        raise signing.SignatureExpired('Link expired')
    return payload
