"""UTC time helpers that behave consistently on SQLite (naive) and PostgreSQL/TiDB (aware)."""
from __future__ import annotations

from datetime import datetime, timezone


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def db_now(db) -> datetime:
    """UTC datetime formatted for the active dialect's DateTime(timezone=True) storage."""
    value = now_utc()
    try:
        if db.get_bind().dialect.name == "sqlite":
            return value.replace(tzinfo=None)
    except Exception:
        pass
    return value
