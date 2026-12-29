"""Web push (pywebpush + VAPID) and delivery of new notifications."""
from __future__ import annotations

import json
import logging
import os

from sqlalchemy.orm import Session

from ..models_engagement import Notification, PushSubscription
from .notify import channel_settings, deliver_telegram

log = logging.getLogger(__name__)


def public_key() -> str:
    return os.getenv("VAPID_PUBLIC_KEY", "").strip()


def send_push(db: Session, note: Notification) -> int:
    private = os.getenv("VAPID_PRIVATE_KEY", "").strip()
    if not (private and public_key()) or not channel_settings(db, note.user_id)["push"]["enabled"]:
        return 0
    from pywebpush import WebPushException, webpush

    payload = json.dumps({"title": note.title, "body": note.body,
                          "url": f"#order?id={note.pool_id}" if note.pool_id else "#home"})
    sent = 0
    for sub in db.query(PushSubscription).filter_by(user_id=note.user_id).all():
        try:
            webpush({"endpoint": sub.endpoint, "keys": json.loads(sub.keys_json)}, payload,
                    vapid_private_key=private,
                    vapid_claims={"sub": os.getenv("VAPID_SUBJECT", "mailto:admin@example.com")},
                    timeout=10)
            sent += 1
        except WebPushException as exc:
            if getattr(exc.response, "status_code", None) in (404, 410):
                db.delete(sub)  # the browser dropped this subscription
            else:
                log.warning("push.send_failed")
        except Exception:
            log.warning("push.send_failed")
    return sent


def deliver(db: Session, notes: list[Notification]) -> None:
    """Call after the notifications are committed."""
    deliver_telegram(db, notes)
    for note in notes:
        send_push(db, note)
    db.commit()
