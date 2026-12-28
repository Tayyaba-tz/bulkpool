"""Notification storage, delivery preferences, email digests and Telegram messages.

Email and Telegram calls use only the standard library (urllib), so no new packages
are needed. If the keys are not set, nothing is sent and the notification waits.
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import User
from ..models_engagement import Notification, NotificationChannel

CHANNELS = ("in_app", "email", "telegram", "push")
DEFAULT_ENABLED = {"in_app": True, "email": True, "telegram": False, "push": False}
log = logging.getLogger("bulkpool.engagement")


def to_ms(value: datetime) -> int:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return int(value.timestamp() * 1000)


def channel_settings(db: Session, user_id: int) -> dict[str, dict]:
    rows = {row.channel: row for row in db.query(NotificationChannel).filter_by(user_id=user_id).all()}
    settings = {}
    for channel in CHANNELS:
        row = rows.get(channel)
        settings[channel] = {
            "enabled": row.enabled if row else DEFAULT_ENABLED[channel],
            "target": row.target if row else None,
        }
    return settings


def create_notification(db: Session, user_id: int, *, kind: str, title: str, body: str = "",
                        pool_id: int | None = None, dedupe_key: str) -> Notification | None:
    """Store one notification. The caller commits. Same user and dedupe_key is stored only once."""
    if db.query(Notification.id).filter_by(user_id=user_id, dedupe_key=dedupe_key).first():
        return None
    note = Notification(user_id=user_id, kind=kind, title=title[:180], body=body,
                        pool_id=pool_id, dedupe_key=dedupe_key)
    db.add(note)
    return note


def send_email(to: str, subject: str, text: str) -> bool:
    """Send through Resend. Returns False (and sends nothing) if RESEND_API_KEY or EMAIL_FROM is missing."""
    key = os.getenv("RESEND_API_KEY", "").strip()
    sender = os.getenv("EMAIL_FROM", "").strip()
    if not key or not sender:
        log.warning("email.not_configured")
        return False
    body = json.dumps({"from": sender, "to": [to], "subject": subject, "text": text}).encode()
    request = urllib.request.Request(
        "https://api.resend.com/emails", data=body, method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                 "User-Agent": "BulkPool/0.2"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return 200 <= response.status < 300
    except Exception:
        log.exception("email.send_failed")
        return False


def send_telegram(chat_id: str, text: str) -> bool:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        log.warning("telegram.not_configured")
        return False
    body = json.dumps({"chat_id": chat_id, "text": text[:4000]}).encode()
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=body, method="POST",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return 200 <= response.status < 300
    except Exception:
        log.exception("telegram.send_failed")
        return False


def deliver_telegram(db: Session, notes: list[Notification]) -> int:
    """Send each new notification to users who turned on Telegram and linked a chat ID."""
    sent = 0
    for note in notes:
        telegram = channel_settings(db, note.user_id)["telegram"]
        if telegram["enabled"] and telegram["target"]:
            if send_telegram(telegram["target"], f"{note.title}\n{note.body}".strip()):
                sent += 1
    return sent


def send_digests(db: Session) -> dict[str, int]:
    """Email one summary per user with all unsent notifications. Run once a day."""
    pending = (
        db.query(Notification)
        .filter_by(emailed=False)
        .order_by(Notification.user_id, Notification.created_at)
        .all()
    )
    grouped: dict[int, list[Notification]] = {}
    for note in pending:
        grouped.setdefault(note.user_id, []).append(note)

    sent = skipped = 0
    for user_id, notes in grouped.items():
        user = db.get(User, user_id)
        if user is None or not user.active or not user.email:
            for note in notes:
                note.emailed = True
            continue
        if not channel_settings(db, user_id)["email"]["enabled"]:
            # The user turned email off. Mark these as done so old items are not sent later.
            for note in notes:
                note.emailed = True
            continue
        lines = "\n".join(f"- {note.title}" for note in notes[:30])
        text = (f"Hi {user.name},\n\nHere is your BulkPool summary:\n\n{lines}\n\n"
                "Open BulkPool to see the details.")
        if send_email(user.email, f"BulkPool: {len(notes)} update(s)", text):
            for note in notes:
                note.emailed = True
            sent += 1
        else:
            skipped += 1
    db.commit()
    return {"sent": sent, "skipped": skipped}
