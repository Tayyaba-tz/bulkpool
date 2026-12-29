"""Part 7 endpoints: notifications, channel preferences, push subscriptions, share links,
referrals, savings summary, repeat/recurring orders and the background job triggers."""
from __future__ import annotations

import hmac
import json
import os
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..engagement.alerts import copy_pool, run_pool_alerts, run_quote_alerts, run_recurring_orders
from ..engagement.growth import (
    claim_referral,
    frontend_url,
    get_or_create_code,
    get_or_create_share,
    pool_total,
    referral_stats,
    savings_summary,
    share_url,
)
from ..engagement.push import public_key, send_push
from ..engagement.notify import channel_settings, deliver_telegram, send_digests, to_ms
from ..models import Membership, Pool
from ..models_engagement import (
    Notification,
    NotificationChannel,
    PoolShare,
    PushSubscription,
    RecurringOrder,
)
from ..security import current_user
from ..services.activity import write_audit
from ..services.pools import pool_out

router = APIRouter(tags=["Engagement"])


class ChannelsIn(BaseModel):
    inApp: bool = True
    email: bool = True
    telegram: bool = False
    push: bool = False
    telegramChatId: Optional[str] = Field(default=None, max_length=20, pattern=r"^-?\d+$")


class PushIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=500)
    keys: dict[str, str] = Field(default_factory=dict)


class ClaimIn(BaseModel):
    code: Optional[str] = Field(default=None, max_length=16)
    shareToken: Optional[str] = Field(default=None, max_length=32)


class RecurringIn(BaseModel):
    intervalDays: Literal[7, 14, 30] = 14


class RepeatIn(BaseModel):
    deadlineDate: date


def _owned_pool(db: Session, pool_id: int, user) -> Pool:
    pool = db.get(Pool, pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    if pool.owner_id != user.id:
        raise HTTPException(403, "Only the pool owner can do this")
    return pool


def _require_job_token(token: str | None) -> None:
    expected = os.getenv("ENGAGEMENT_JOB_TOKEN", "").strip()
    if len(expected) < 32:
        raise HTTPException(503, "ENGAGEMENT_JOB_TOKEN is not configured (use 32+ characters).")
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(403, "Invalid job token.")


def _channels_out(settings: dict) -> dict:
    return {
        "inApp": settings["in_app"]["enabled"],
        "email": settings["email"]["enabled"],
        "telegram": settings["telegram"]["enabled"],
        "push": settings["push"]["enabled"],
        "telegramLinked": bool(settings["telegram"]["target"]),
    }


def _recurring_out(order: RecurringOrder) -> dict:
    return {
        "id": order.id,
        "poolId": str(order.source_pool_id),
        "intervalDays": order.interval_days,
        "nextRunDate": order.next_run_date,
        "active": order.active,
    }


# ---- Notifications (in-app bell) -------------------------------------------------

@router.get("/notifications")
def list_notifications(user=Depends(current_user), db: Session = Depends(get_db)):
    if not channel_settings(db, user.id)["in_app"]["enabled"]:
        return {"unread": 0, "items": []}
    rows = (
        db.query(Notification)
        .filter_by(user_id=user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    unread = db.query(Notification).filter_by(user_id=user.id, read=False).count()
    return {
        "unread": unread,
        "items": [
            {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body,
             "poolId": None if n.pool_id is None else str(n.pool_id),
             "read": n.read, "createdAt": to_ms(n.created_at)}
            for n in rows
        ],
    }


@router.post("/notifications/read")
def mark_all_read(user=Depends(current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter_by(user_id=user.id, read=False).update(
        {"read": True}, synchronize_session=False)
    db.commit()
    return {"message": "Notifications marked as read"}


@router.get("/me/notification-channels")
def get_channels(user=Depends(current_user), db: Session = Depends(get_db)):
    return _channels_out(channel_settings(db, user.id))


@router.put("/me/notification-channels")
def save_channels(data: ChannelsIn, user=Depends(current_user), db: Session = Depends(get_db)):
    current = channel_settings(db, user.id)
    chat_id = (data.telegramChatId or "").strip() or current["telegram"]["target"]
    if data.telegram and not chat_id:
        raise HTTPException(422, "Add your Telegram chat ID to turn on Telegram messages.")
    values = {"in_app": data.inApp, "email": data.email,
              "telegram": data.telegram, "push": data.push}
    for channel, enabled in values.items():
        row = db.query(NotificationChannel).filter_by(user_id=user.id, channel=channel).first()
        if row is None:
            row = NotificationChannel(user_id=user.id, channel=channel)
            db.add(row)
        row.enabled = enabled
        if channel == "telegram":
            row.target = chat_id
    db.commit()
    return _channels_out(channel_settings(db, user.id))


@router.get("/push/key")
def push_key():
    return {"publicKey": public_key()}


@router.post("/push/subscriptions")
def save_push_subscription(data: PushIn, user=Depends(current_user), db: Session = Depends(get_db)):
    if not data.endpoint.startswith("https://"):
        raise HTTPException(422, "Push endpoint must start with https://")
    row = db.query(PushSubscription).filter_by(endpoint=data.endpoint).first()
    if row is None:
        row = PushSubscription(user_id=user.id, endpoint=data.endpoint)
        db.add(row)
    row.user_id = user.id
    row.keys_json = json.dumps(data.keys)
    db.commit()
    # Saving only. Sending web push needs VAPID keys and a sender, which are not built yet.
    return {"message": "Push subscription saved"}


@router.delete("/push/subscriptions/{subscription_id}")
def delete_push_subscription(subscription_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    row = db.query(PushSubscription).filter_by(id=subscription_id, user_id=user.id).first()
    if row is None:
        raise HTTPException(404, "Subscription not found")
    db.delete(row)
    db.commit()
    return {"message": "Push subscription removed"}


# ---- Sharing and referrals -------------------------------------------------------

@router.post("/pools/{pool_id}/share")
def create_share_link(pool_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    is_member = db.query(Membership.id).filter_by(pool_id=pool_id, user_id=user.id).first() is not None
    if pool.owner_id != user.id and not is_member:
        raise HTTPException(403, "Only members can share this pool")
    share = get_or_create_share(db, pool, user.id)
    return {"token": share.token, "url": share_url(share), "clicks": share.clicks}


@router.get("/share/{token}")
def open_share_link(token: str, db: Session = Depends(get_db)):
    """Public. Shows only the pool summary, never the members or their details."""
    share = db.query(PoolShare).filter_by(token=token).first()
    if share is None:
        raise HTTPException(404, "Link not found")
    pool = db.get(Pool, share.pool_id)
    share.clicks += 1
    db.commit()
    return {"poolId": str(pool.id), "name": pool.name, "subtitle": pool.subtitle,
            "cat": pool.category, "goal": pool.goal, "qty": pool_total(db, pool.id),
            "deadlineDate": pool.deadline_date}


@router.get("/me/referral")
def my_referral_link(user=Depends(current_user), db: Session = Depends(get_db)):
    row = get_or_create_code(db, user)
    return {"code": row.code, "url": f"{frontend_url()}/#signup?ref={row.code}"}


@router.post("/referrals/claim")
def claim(data: ClaimIn, user=Depends(current_user), db: Session = Depends(get_db)):
    """Call after sign-up, or when a shared pool link was opened. Only the first claim is kept."""
    return {"result": claim_referral(db, user, code=data.code, share_token=data.shareToken)}


@router.get("/me/referrals")
def my_referrals(user=Depends(current_user), db: Session = Depends(get_db)):
    return referral_stats(db, user.id)


@router.get("/me/savings")
def my_savings(user=Depends(current_user), db: Session = Depends(get_db)):
    return savings_summary(db, user.id)


# ---- Repeat and recurring orders -------------------------------------------------

@router.post("/pools/{pool_id}/repeat")
def repeat_pool(pool_id: int, data: RepeatIn, user=Depends(current_user), db: Session = Depends(get_db)):
    source = _owned_pool(db, pool_id, user)
    if data.deadlineDate <= date.today():
        raise HTTPException(422, "The new deadline must be in the future")
    membership = db.query(Membership).filter_by(pool_id=source.id, user_id=user.id).first()
    pool = copy_pool(db, source, owner_id=user.id, deadline=data.deadlineDate,
                     quantity=membership.quantity if membership else 1)
    write_audit(db, "pool.repeated", actor_id=user.id, entity_type="pool", entity_id=pool.id,
                source_pool_id=source.id)
    db.commit()
    db.refresh(pool)
    return pool_out(pool, db, user.id)


@router.post("/pools/{pool_id}/recurring")
def start_recurring(pool_id: int, data: RecurringIn, user=Depends(current_user), db: Session = Depends(get_db)):
    source = _owned_pool(db, pool_id, user)
    order = RecurringOrder(
        user_id=user.id, source_pool_id=source.id, interval_days=data.intervalDays,
        next_run_date=(date.today() + timedelta(days=data.intervalDays)).isoformat(), active=True,
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return _recurring_out(order)


@router.get("/me/recurring")
def my_recurring(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(RecurringOrder).filter_by(user_id=user.id, active=True).all()
    return {"items": [_recurring_out(row) for row in rows]}


@router.delete("/recurring/{order_id}")
def stop_recurring(order_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    order = db.query(RecurringOrder).filter_by(id=order_id, user_id=user.id).first()
    if order is None:
        raise HTTPException(404, "Recurring order not found")
    order.active = False
    db.commit()
    return {"message": "Recurring order stopped"}


# ---- Background jobs (called by GitHub Actions with ENGAGEMENT_JOB_TOKEN) --------

@router.post("/engagement/run-alerts")
def job_run_alerts(x_job_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Every 15 minutes: milestones, deadlines, new quotes, recurring orders, Telegram."""
    _require_job_token(x_job_token)
    created = run_pool_alerts(db)
    created += run_quote_alerts(db)
    recurring = run_recurring_orders(db)
    db.commit()
    telegram_sent = deliver_telegram(db, created)
    for note in created:
        send_push(db, note)
    db.commit()
    return {"notifications": len(created), "recurringCreated": recurring,
            "telegramSent": telegram_sent}


@router.post("/engagement/run-digest")
def job_run_digest(x_job_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Once a day: one email summary per user."""
    _require_job_token(x_job_token)
    return send_digests(db)
