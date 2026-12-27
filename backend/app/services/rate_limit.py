"""DB-backed rate limiting and lockouts shared across backend processes."""
from __future__ import annotations

import hashlib
import threading
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core.time import as_utc, db_now, now_utc
from ..models import AuthRateLimit

_locks_guard = threading.Lock()
_locks: dict[str, threading.RLock] = {}
TOO_MANY = "Too many attempts. Please try again later."


def scope_key(kind: str, identifier: str) -> str:
    """Hash IP/email identifiers so raw PII is not stored in the rate-limit table."""
    digest = hashlib.sha256(identifier.strip().lower().encode("utf-8")).hexdigest()[:32]
    return f"{kind}:{digest}"


def _lock(scope: str) -> threading.RLock:
    with _locks_guard:
        return _locks.setdefault(scope, threading.RLock())


def attempt_lock(scope: str) -> threading.RLock:
    """Hold around an entire login attempt so concurrent guesses cannot bypass lockout."""
    return _lock(scope)


def _get_for_update(db: Session, scope: str) -> AuthRateLimit | None:
    query = db.query(AuthRateLimit).filter(AuthRateLimit.scope == scope)
    if db.get_bind().dialect.name != "sqlite":
        query = query.with_for_update()
    else:
        # SQLite has no row locks. A no-op write takes the database write lock before the
        # read, so two processes cannot both count from the same old value.
        db.execute(update(AuthRateLimit).where(AuthRateLimit.scope == scope)
                   .values(count=AuthRateLimit.count))
    return query.first()


def _ensure_row(db: Session, scope: str, now) -> AuthRateLimit:
    """Create a scope row safely across processes using a savepoint + unique constraint.

    On PostgreSQL/TiDB, `SELECT ... FOR UPDATE` locks an existing row; for a brand-new
    scope, concurrent inserts are settled by the unique index on `scope` and the losing
    process re-reads the winner's row inside its savepoint-protected transaction.
    SQLite uses the same savepoint/unique-constraint path plus DB-level write locking.
    """
    db.expire_all()
    row = _get_for_update(db, scope)
    if row is not None:
        return row
    try:
        with db.begin_nested():
            db.add(AuthRateLimit(scope=scope, window_start=now, count=0))
            db.flush()
    except IntegrityError:
        pass  # Another process created the scope; read its committed row below.
    db.expire_all()
    row = _get_for_update(db, scope)
    if row is None:
        raise RuntimeError("Rate-limit scope could not be created")
    return row


def check_rate_limit(
    db: Session,
    scope: str,
    limit: int,
    window_seconds: int,
    block_seconds: int | None = None,
) -> None:
    """Fixed-window counter with optional cooldown; raises 429 when exceeded."""
    with _lock(scope):
        now = now_utc()
        row = _ensure_row(db, scope, now)
        if row.blocked_until and as_utc(row.blocked_until) > now:
            raise HTTPException(429, TOO_MANY)
        if (now - as_utc(row.window_start)) >= timedelta(seconds=window_seconds):
            row.window_start = now
            row.count = 1
            row.blocked_until = None
            db.commit()
            return
        if row.count >= limit:
            row.blocked_until = now + timedelta(seconds=block_seconds or window_seconds)
            db.commit()
            raise HTTPException(429, TOO_MANY)
        row.count += 1
        db.commit()


def record_failure(db: Session, scope: str, max_failures: int, lockout_minutes: int) -> None:
    """Track consecutive auth failures; lock the scope once max_failures is reached."""
    with _lock(scope):
        now = now_utc()
        row = _ensure_row(db, scope, now)
        window = timedelta(minutes=max(lockout_minutes, 15))
        if (now - as_utc(row.window_start)) >= window:
            row.window_start = now
            row.count = 1
            row.blocked_until = None
        else:
            row.count += 1
        if row.count >= max_failures:
            row.blocked_until = now + timedelta(minutes=lockout_minutes)
        db.commit()


def before_login_attempt(db: Session, scope: str) -> None:
    """ATOMIC pre-attempt lock check (fresh read + row lock on RDBMS)."""
    with _lock(scope):
        db.expire_all()
        row = _get_for_update(db, scope)
        if row and row.blocked_until and as_utc(row.blocked_until) > now_utc():
            raise HTTPException(429, TOO_MANY)


def clear_failures(db: Session, scope: str) -> None:
    db.query(AuthRateLimit).filter(AuthRateLimit.scope == scope).delete(synchronize_session=False)
    db.commit()


def prune_expired(db: Session) -> None:
    """Cheap periodic cleanup of stale windows/cooldowns."""
    cutoff = db_now(db) - timedelta(days=1)
    db.query(AuthRateLimit).filter(
        func.coalesce(AuthRateLimit.blocked_until, AuthRateLimit.window_start) < cutoff
    ).delete(synchronize_session=False)
    db.commit()
