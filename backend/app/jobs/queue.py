"""A job queue in the application database, so no Redis or paid service is needed.

PostgreSQL workers claim with SELECT ... FOR UPDATE SKIP LOCKED and are woken by NOTIFY.
SQLite (development) uses the same conditional UPDATE, which only one claimant can win.
Jobs run at least once, so handlers must be safe to repeat.
"""
from __future__ import annotations

import time

import structlog
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..models import Job

CHANNEL = "bulkpool_jobs"
MAX_ATTEMPTS = 5
STALE_AFTER = 600  # a worker that died: hand its job to someone else
log = structlog.get_logger()


def enqueue(db: Session, kind: str, payload: dict | None = None, *, dedupe_key: str | None = None,
            delay: int = 0) -> bool:
    """Add a job inside the caller's transaction. False if the dedupe key already exists."""
    job = Job(kind=kind, payload=payload or {}, run_at=int(time.time()) + delay,
              dedupe_key=dedupe_key)
    if dedupe_key:
        if db.query(Job.id).filter(Job.dedupe_key == dedupe_key).first():
            return False
        try:
            with db.begin_nested():  # lose a race without undoing the caller's work
                db.add(job)
        except IntegrityError:
            return False
    else:
        db.add(job)
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text(f"NOTIFY {CHANNEL}"))  # delivered when the transaction commits
    return True


def claim(db: Session) -> Job | None:
    now = int(time.time())
    stale = (Job.status == "running") & (Job.locked_at < now - STALE_AFTER)
    db.execute(update(Job).where(stale, Job.attempts >= MAX_ATTEMPTS)
               .values(status="failed", finished_at=now))
    db.execute(update(Job).where(stale).values(status="queued"))
    query = (select(Job.id).where(Job.status == "queued", Job.run_at <= now)
             .order_by(Job.run_at, Job.id).limit(1))
    if db.get_bind().dialect.name == "postgresql":
        query = query.with_for_update(skip_locked=True)
    for _ in range(5):
        job_id = db.execute(query).scalar()
        if job_id is None:
            break
        won = db.execute(
            update(Job).where(Job.id == job_id, Job.status == "queued")
            .values(status="running", locked_at=now, attempts=Job.attempts + 1)).rowcount
        if won:
            db.commit()
            return db.get(Job, job_id, populate_existing=True)
    db.commit()
    return None


def run_one(handlers: dict) -> str | None:
    """Run the next due job. Returns 'done', 'retry', 'failed', or None when idle."""
    with SessionLocal() as db:
        job = claim(db)
        if job is None:
            return None
        job_id, kind, payload, attempts = job.id, job.kind, dict(job.payload or {}), job.attempts
        try:
            after_commit = handlers[kind](db, payload)
            db.execute(update(Job).where(Job.id == job_id)
                       .values(status="done", finished_at=int(time.time()), last_error=None))
            db.commit()
            if callable(after_commit):
                after_commit()
            return "done"
        except Exception as exc:
            db.rollback()
            log.exception("job.failed", job_id=job_id, kind=kind, attempts=attempts)
            final = attempts >= MAX_ATTEMPTS
            db.execute(update(Job).where(Job.id == job_id).values(
                status="failed" if final else "queued",
                finished_at=int(time.time()) if final else None,
                run_at=int(time.time()) + 60 * 2 ** (attempts - 1),
                last_error=type(exc).__name__[:500]))  # no messages: they can hold addresses
            db.commit()
            return "failed" if final else "retry"
