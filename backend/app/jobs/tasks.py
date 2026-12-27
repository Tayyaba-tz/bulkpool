"""The work itself. Every handler is safe to run twice.

A handler gets (db, payload); the queue commits. It may return a function to call after commit.
"""
from __future__ import annotations

import time
from datetime import date, timedelta

from sqlalchemy import delete, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..core import config
from ..core.email import get_email_provider
from ..models import (AuthCredential, AuthRateLimit, Job, Membership, Notification, Pool,
                      RealtimeEvent, SavedAlert, Upload, User, now_utc)
from ..models import Session as LoginSession
from ..services.pools import pool_status
from ..services.realtime import pool_channel, publish
from ..services.uploads import delete_objects
from .queue import enqueue

REMINDER_DAYS = 2


def _link(pool_id: int) -> str:
    return f"{config.settings.frontend_url.rstrip('/')}/#order?id={pool_id}"


def _total(db: Session, pool_id: int) -> int:
    return db.query(func.coalesce(func.sum(Membership.quantity), 0)).filter(
        Membership.pool_id == pool_id).scalar()


def _audience(db: Session, pool: Pool) -> list[User]:
    ids = {pool.owner_id} | {row.user_id for row in
                            db.query(Membership.user_id).filter(Membership.pool_id == pool.id)}
    return db.query(User).filter(User.id.in_(ids), User.active.is_(True),
                                 User.settings_milestones.is_(True)).all()


def notify(db: Session, user: User, kind: str, pool: Pool, key: str, title: str, detail: str,
           email: bool = False) -> bool:
    """Create a notification once. Optionally queue an email to a verified address."""
    if db.query(Notification.id).filter(Notification.dedupe_key == key).first():
        return False
    try:
        with db.begin_nested():
            db.add(Notification(user_id=user.id, kind=kind, pool_id=pool.id, dedupe_key=key,
                                title=title[:255], detail=detail[:255]))
    except IntegrityError:
        return False
    if email and user.email_verified and config.settings.email_provider != "none":
        enqueue(db, "send_email", {"user_id": user.id, "subject": title[:200],
                                   "text": f"{detail}\n\n{_link(pool.id)}"}, dedupe_key=f"mail:{key}")
    return True


def deadline_reminders(db: Session, payload: dict) -> None:
    today = date.today()
    pools = db.query(Pool).filter(Pool.deadline_date >= today.isoformat(),
                                  Pool.deadline_date <= (today + timedelta(REMINDER_DAYS)).isoformat())
    for pool in pools.all():
        total = _total(db, pool.id)
        if total >= pool.goal:
            continue
        days = (date.fromisoformat(pool.deadline_date) - today).days
        when = "today" if days == 0 else f"in {days} day{'s' if days > 1 else ''}"
        for user in _audience(db, pool):
            notify(db, user, "due", pool, f"due:{pool.id}:{pool.deadline_date}:{user.id}",
                   f"{pool.name} ends {when}", f"{pool.goal - total} units still needed to reach the MOQ.",
                   email=True)


def update_statuses(db: Session, payload: dict) -> None:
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
            "Expired": ("expired", f"{pool.name} expired",
                        "The deadline passed before the MOQ was reached."),
        }
        if status in messages:
            kind, title, detail = messages[status]
            for user in _audience(db, pool):
                notify(db, user, kind, pool, f"{kind}:{pool.id}:{pool.deadline_date}:{user.id}",
                       title, detail)


def match_alerts(db: Session, payload: dict) -> None:
    query = db.query(Pool).filter(Pool.deadline_date >= date.today().isoformat())
    if payload.get("pool_id"):
        query = query.filter(Pool.id == payload["pool_id"])
    else:  # the scheduled sweep only needs recent pools
        query = query.filter(Pool.created_at >= now_utc() - timedelta(days=3))
    alerts = db.query(SavedAlert, User).join(User, User.id == SavedAlert.user_id).filter(
        User.active.is_(True)).all()
    for pool in query.all():
        words = f"{pool.name} {pool.subtitle} {pool.description}".casefold()
        for alert, user in alerts:
            if (pool.owner_id == user.id
                    or pool.created_at.replace(tzinfo=None) < alert.created_at.replace(tzinfo=None)
                    or (alert.keyword and alert.keyword.casefold() not in words)
                    or (alert.category and alert.category != pool.category)
                    or (alert.city and alert.city.casefold() != pool.city.casefold())):
                continue
            notify(db, user, "alert", pool, f"alert:{pool.id}:{user.id}",
                   f"New pool for your alert: {pool.name}",
                   f"{pool.category} in {pool.city or 'your area'}, open until {pool.deadline_date}.",
                   email=True)


def email_summaries(db: Session, payload: dict) -> None:
    if config.settings.email_provider == "none":
        return
    users = db.query(User).filter(User.active.is_(True), User.email_verified.is_(True),
                                  User.settings_email_summaries.is_(True)).all()
    for user in users:
        rows = (db.query(Notification).filter(Notification.user_id == user.id,
                                              Notification.summarized.is_(False),
                                              Notification.read.is_(False))
                .order_by(Notification.id).limit(20).all())
        if not rows:
            continue
        body = "\n".join(f"- {row.title}: {row.detail}" for row in rows)
        enqueue(db, "send_email", {
            "user_id": user.id, "subject": "Your BulkPool summary",
            "text": f"Updates since your last summary:\n\n{body}\n\n{config.settings.frontend_url}\n\n"
                    "Turn these off in Settings."})
        for row in rows:
            row.summarized = True


def send_email(db: Session, payload: dict) -> None:
    # Only the user id is queued; the address is read now, so a changed one is respected.
    user = db.get(User, payload["user_id"])
    provider = get_email_provider()
    if provider and user and user.active and user.email_verified:
        provider.send_message(user.email, payload["subject"], payload["text"])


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
    "deadline_reminders": deadline_reminders,
    "update_statuses": update_statuses,
    "match_alerts": match_alerts,
    "email_summaries": email_summaries,
    "send_email": send_email,
    "cleanup": cleanup,
}
