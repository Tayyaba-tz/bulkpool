"""The work itself. Every handler is safe to run twice.

A handler gets (db, payload); the queue commits. It may return a function to call after commit.
"""
from __future__ import annotations

import time
from datetime import date, timedelta

from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from ..database import SessionLocal
from ..engagement.alerts import run_pool_alerts, run_quote_alerts, run_recurring_orders
from ..engagement.notify import create_notification, send_digests
from ..engagement.push import deliver
from ..matching.service import run_alerts as run_matching
from ..models import (AuthCredential, AuthRateLimit, Job, Membership, Pool, RealtimeEvent, Upload, now_utc)
from ..models import Session as LoginSession
from ..models_engagement import Notification
from ..models_matching import MatchNotification
from ..services.activity import record_event
from ..services.pools import pool_status
from ..services.realtime import pool_channel, publish
from ..services.uploads import delete_objects



def _total(db: Session, pool_id: int) -> int:
    return db.query(func.coalesce(func.sum(Membership.quantity), 0)).filter(
        Membership.pool_id == pool_id).scalar()



def update_statuses(db: Session, payload: dict):
    notes = []
    query = db.query(Pool)
    if payload.get("pool_id"):
        query = query.filter(Pool.id == payload["pool_id"])
    for pool in query.with_for_update().all():
        total = _total(db, pool.id)
        status, old = pool_status(pool, total), pool.status
        if status == old:
            continue
        pool.status = status
        if old is None:  # existed before this feature: record, do not announce
            continue
        publish(db, pool_channel(pool.id), "pool_updated",
                {"poolId": str(pool.id), "status": status, "qty": total})
        messages = {
            "MOQ Reached": ("met", f"{pool.name} reached its MOQ", "Review the next step with your pool."),
            "Expired": ("expired", f"{pool.name} expired", "The deadline passed before the MOQ was reached."),
        }
        if status in messages:
            kind, title, body = messages[status]
            for user_id in {pool.owner_id} | {r.user_id for r in db.query(Membership.user_id).filter_by(pool_id=pool.id)}:
                notes.append(create_notification(db, user_id, kind=kind, title=title, body=body, pool_id=pool.id,
                                                 dedupe_key=f"{kind}:{pool.id}:{pool.deadline_date}"))
    complete_orders(db)
    return _deliver_later(db, notes)


def complete_orders(db: Session) -> None:
    """An order is complete once a pool that reached its MOQ has passed its deadline."""
    for pool in db.query(Pool).filter(Pool.completed_at.is_(None), Pool.deadline_date < date.today().isoformat()):
        total = _total(db, pool.id)
        if total >= pool.goal:
            pool.completed_at = int(time.time())
            record_event(db, "order.completed", pool_id=pool.id, quantity=total)


def _deliver_later(db: Session, notes: list):
    """Push and Telegram go out only after the notifications are committed."""
    db.flush()
    ids = [n.id for n in notes if n is not None]

    def after():
        with SessionLocal() as other:
            deliver(other, other.query(Notification).filter(Notification.id.in_(ids)).all())
    return after if ids else None


def engagement(db: Session, payload: dict):
    """80%/95% of MOQ, 48/24/2 hours left, new quotes and recurring orders."""
    notes = run_pool_alerts(db) + run_quote_alerts(db)
    run_recurring_orders(db)
    return _deliver_later(db, notes)


def match_alerts(db: Session, payload: dict):
    run_matching(db)
    notes = []
    fresh = db.query(MatchNotification).filter(MatchNotification.read.is_(False)).all()
    for match in fresh:  # show matches under the same bell as everything else
        notes.append(create_notification(db, match.user_id, kind="alert", title=match.title,
                            body="Matches your saved search.", pool_id=match.pool_id,
                            dedupe_key=f"match:{match.pool_id}"))
    return _deliver_later(db, notes)


def email_summaries(db: Session, payload: dict) -> None:
    send_digests(db)


def cleanup(db: Session, payload: dict):
    """Remove data that has no further use. Audit logs and analytics events are kept."""
    now, unix = now_utc(), int(time.time())
    stale = db.query(Upload).filter(Upload.expires_at <= unix).all()
    keys = [row.key for row in stale]
    for row in stale:
        db.delete(row)
    db.execute(delete(LoginSession).where(LoginSession.expires_at < now - timedelta(days=30)))
    db.execute(delete(AuthCredential).where(AuthCredential.expires_at < now - timedelta(days=7)))
    db.execute(delete(AuthRateLimit).where(
        AuthRateLimit.window_start < now - timedelta(days=2),
        (AuthRateLimit.blocked_until.is_(None)) | (AuthRateLimit.blocked_until < now)))
    # Keep the newest row so SQLite never hands out an id the broadcaster has passed.
    newest = db.query(func.max(RealtimeEvent.id)).scalar() or 0
    db.execute(delete(RealtimeEvent).where(RealtimeEvent.created_at < now - timedelta(days=7),
                                           RealtimeEvent.id < newest))
    db.execute(delete(Notification).where(Notification.created_at < now - timedelta(days=90)))
    db.execute(delete(Job).where(Job.status == "done", Job.finished_at < unix - 14 * 86400))
    db.execute(delete(Job).where(Job.status == "failed", Job.finished_at < unix - 30 * 86400))
    return lambda: delete_objects(keys)


HANDLERS = {
    "engagement": engagement,
    "update_statuses": update_statuses,
    "match_alerts": match_alerts,
    "email_summaries": email_summaries,
    "cleanup": cleanup,
}
