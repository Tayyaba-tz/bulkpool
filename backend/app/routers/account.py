"""Magic links, session refresh, data export, counters, timeline, reporting and moderation."""
from __future__ import annotations

import os
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from ..core import config
from ..core.email import get_email_provider
from ..database import get_db
from ..models import ContentReport, Event, Membership, Pool, User
from ..models_engagement import Notification
from ..security import active_session, current_user
from ..services import auth as auth_service
from ..services import rate_limit
from ..services.accounts_extra import export_data, record_verification
from ..services.activity import record_event, write_audit
from ..services.conversations import list_conversations
from .auth import user_payload

router = APIRouter(tags=["Account and moderation"])
KIND_MAGIC = "magic_link"


class EmailIn(BaseModel):
    email: EmailStr


class TokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


class ReportIn(BaseModel):
    poolId: int
    reason: Literal["spam", "scam", "offensive", "prohibited", "other"]
    details: str = Field(default="", max_length=1000)


class DecisionIn(BaseModel):
    action: Literal["dismiss", "hide_pool", "suspend_user"]


def _ip(request: Request) -> str:
    return auth_service.client_ip(request)


@router.post("/auth/magic-link")
def magic_link(data: EmailIn, request: Request, db: Session = Depends(get_db)):
    email = str(data.email).strip().lower()
    rate_limit.check_rate_limit(db, rate_limit.scope_key("magic_ip", _ip(request)), 10, 3600)
    rate_limit.check_rate_limit(db, rate_limit.scope_key("magic_email", email), 4, 3600)
    provider = get_email_provider()
    if provider is None:
        raise HTTPException(501, "Email is not configured on this server.")
    user = db.query(User).filter(User.email == email, User.active.is_(True)).first()
    if user:
        token = auth_service.generate_reset_token()
        auth_service.issue_credential(db, user, KIND_MAGIC, user.email, token, 15)
        link = f"{config.settings.frontend_url}/#magic?token={quote(token)}"
        try:
            provider.send_message(user.email, "Your BulkPool sign-in link",
                                  f"Open this link to log in. It works once, for 15 minutes.\n\n{link}")
        except Exception as exc:
            raise HTTPException(503, "The email could not be sent. Try again later.") from exc
    return {"message": "If that account exists, a sign-in link has been sent."}


@router.post("/auth/magic-link/verify")
def magic_verify(data: TokenIn, request: Request, db: Session = Depends(get_db)):
    rate_limit.check_rate_limit(db, rate_limit.scope_key("magic_verify_ip", _ip(request)), 20, 900)
    user = auth_service.consume_link(db, KIND_MAGIC, data.token)
    if user is None:
        raise HTTPException(401, "This sign-in link is invalid or has expired.")
    if not user.email_verified:
        user.email_verified = True
        record_verification(db, user, "email", user.email)
    record_event(db, "user.login", user_id=user.id, method="magic_link")
    write_audit(db, "user.login", actor_id=user.id, entity_type="user", entity_id=user.id)
    return {"token": auth_service.create_session(db, user), "user": user_payload(user)}


@router.post("/auth/refresh")
def refresh(user=Depends(current_user), session=Depends(active_session), db: Session = Depends(get_db)):
    """Swap a still-valid token for a fresh one; the old one stops working."""
    token = auth_service.create_session(db, user)
    auth_service.revoke_session(db, session)
    return {"token": token}


@router.get("/me/export")
def export(user=Depends(current_user), db: Session = Depends(get_db)):
    write_audit(db, "user.data_exported", actor_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    return export_data(db, user)


@router.get("/counters")
def counters(user=Depends(current_user), db: Session = Depends(get_db)):
    found = list_conversations(db, user)
    messages = sum(c["unread"] for c in (found.get("items", []) if isinstance(found, dict) else found))
    return {"orders": db.query(Membership).filter_by(user_id=user.id).count(),
            "unreadMessages": messages,
            "unreadNotifications": db.query(Notification).filter_by(user_id=user.id, read=False).count()}


TIMELINE = {"pool.created": "Pool created", "pool.joined": "A member joined", "pool.left": "A member left",
            "pool.moq_reached": "MOQ reached", "order.completed": "Order completed"}


@router.get("/pools/{pool_id}/timeline")
def timeline(pool_id: int, db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if not pool or pool.hidden:
        raise HTTPException(404, "Pool not found")
    rows = db.query(Event).filter(Event.pool_id == pool_id, Event.name.in_(TIMELINE)).order_by(Event.id).all()
    return {"items": [{"type": r.name, "text": TIMELINE[r.name], "quantity": (r.properties or {}).get("quantity"),
                       "at": r.created_at.isoformat()} for r in rows]}


# ---------- moderation ----------
def is_admin(user: User) -> bool:
    admins = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}
    # A verified address only: otherwise anyone could sign up as the admin.
    return bool(user.email_verified and user.email.lower() in admins)


def require_admin(user=Depends(current_user)) -> User:
    if not is_admin(user):
        raise HTTPException(403, "Moderators only")
    return user


@router.post("/reports", status_code=201)
def report(data: ReportIn, request: Request, user=Depends(current_user), db: Session = Depends(get_db)):
    rate_limit.check_rate_limit(db, rate_limit.scope_key("report_user", str(user.id)), 10, 3600)
    pool = db.get(Pool, data.poolId)
    if not pool or pool.hidden:
        raise HTTPException(404, "Pool not found")
    row = ContentReport(reporter_id=user.id, pool_id=pool.id, reason=data.reason, details=data.details.strip())
    db.add(row)
    db.flush()
    write_audit(db, "content.reported", actor_id=user.id, entity_type="pool", entity_id=pool.id)
    db.commit()
    return {"id": row.id, "status": row.status}


@router.get("/admin/reports")
def reports(admin=Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(ContentReport).order_by(ContentReport.id.desc()).limit(100).all()
    return {"items": [{"id": r.id, "poolId": str(r.pool_id), "pool": (db.get(Pool, r.pool_id) or Pool(name="")).name,
                       "reason": r.reason, "details": r.details, "status": r.status} for r in rows]}


@router.post("/admin/reports/{report_id}")
def decide(report_id: int, data: DecisionIn, admin=Depends(require_admin), db: Session = Depends(get_db)):
    row = db.get(ContentReport, report_id)
    if not row:
        raise HTTPException(404, "Report not found")
    pool = db.get(Pool, row.pool_id)
    if pool and data.action != "dismiss":
        pool.hidden = True
        if data.action == "suspend_user" and pool.owner_id != admin.id:
            db.get(User, pool.owner_id).active = False
            db.query(Pool).filter(Pool.owner_id == pool.owner_id).update({"hidden": True})
    row.status = "dismissed" if data.action == "dismiss" else "actioned"
    write_audit(db, f"moderation.{data.action}", actor_id=admin.id, entity_type="pool", entity_id=row.pool_id)
    db.commit()
    return {"status": row.status}
