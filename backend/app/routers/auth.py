"""Authentication, sessions, email OTP and password recovery routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..core import config
from ..core.email import EmailNotConfiguredError, get_email_provider
from ..database import get_db
from ..models import User
from ..schemas import (
    LoginIn,
    OtpRequestIn,
    OtpVerifyIn,
    PasswordResetConfirmIn,
    PasswordResetIn,
    SignupIn,
)
from ..security import active_session, current_user, hash_password, verify_password
from ..services import auth as auth_service
from ..services import rate_limit
from ..services.accounts import settings_payload
from ..services.activity import record_event, write_audit

router = APIRouter(prefix="/auth", tags=["Authentication"])

LOGIN_FAILED = "Email or password is incorrect."
OTP_FAILED = "Invalid or expired verification code."
EMAIL_NOT_CONFIGURED = "Email delivery is not configured on this server."


def user_payload(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "phone": user.phone,
        "location": user.location,
        "bio": user.bio,
        "avatar": user.avatar,
        "emailVerified": user.email_verified,
        "phoneVerified": user.phone_verified,
        "memberSince": user.created_at.strftime("%B %Y"),
        "settings": settings_payload(user),
    }


def _ip(request: Request) -> str:
    return auth_service.client_ip(request)


def _record_login(db: Session, user: User) -> None:
    """Saved by the commit inside create_session."""
    record_event(db, "user.login", user_id=user.id)
    write_audit(db, "user.login", actor_id=user.id, entity_type="user", entity_id=user.id)


def _delivery_message(kind: str) -> str:
    """Never imply real delivery when using the local development outbox."""
    if config.settings.email_provider == "local":
        if kind == "otp":
            return "If an account exists, a code has been queued in the local development outbox (no email was delivered)."
        return "If that email has an account, a reset link has been queued in the local development outbox (no email was delivered)."
    if kind == "otp":
        return "If an account exists, a code has been sent."
    return "If that email has an account, a reset link is on its way."


@router.post("/signup")
def signup(data: SignupIn, request: Request, db: Session = Depends(get_db)):
    s = config.settings
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("signup_ip", _ip(request)),
        s.signup_max_per_ip_per_hour, 3600,
    )
    email = str(data.email).strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists")
    user = User(name=data.name.strip(), email=email, password_hash=hash_password(data.password))
    db.add(user)
    db.flush()
    record_event(db, "user.registered", user_id=user.id)
    write_audit(db, "user.signup", actor_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    db.refresh(user)
    return {"token": auth_service.create_session(db, user), "user": user_payload(user)}


@router.post("/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    s = config.settings
    email = str(data.email).strip().lower()
    ip_scope = rate_limit.scope_key("login_ip", _ip(request))
    email_scope = rate_limit.scope_key("login_email", email)
    fail_scope = rate_limit.scope_key("login_fail", email)
    with rate_limit.attempt_lock(fail_scope):
        rate_limit.check_rate_limit(db, ip_scope, s.login_max_per_ip_per_minute, 60)
        rate_limit.check_rate_limit(db, email_scope, s.login_max_per_email_per_minute, 60)
        rate_limit.before_login_attempt(db, fail_scope)

        user = db.query(User).filter(User.email == email).first()
        if not user or not user.active or not verify_password(data.password, user.password_hash):
            rate_limit.record_failure(db, fail_scope, s.login_max_failures, s.login_lockout_minutes)
            raise HTTPException(401, LOGIN_FAILED)

        rate_limit.clear_failures(db, fail_scope)
        auth_service.upgrade_password_hash(db, user, data.password)
        _record_login(db, user)
        return {"token": auth_service.create_session(db, user), "user": user_payload(user)}


@router.post("/logout")
def logout(user=Depends(current_user), session=Depends(active_session), db: Session = Depends(get_db)):
    write_audit(db, "user.logout", actor_id=user.id, entity_type="user", entity_id=user.id)
    auth_service.revoke_session(db, session)
    return {"message": "Logged out."}


@router.post("/otp/request")
def otp_request(data: OtpRequestIn, request: Request, db: Session = Depends(get_db)):
    s = config.settings
    email = str(data.email).strip().lower()
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("otp_req_ip", _ip(request)), s.otp_request_max_per_ip_per_hour, 3600
    )
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("otp_req_email", email), s.otp_request_max_per_email_per_hour, 3600
    )
    try:
        provider = get_email_provider()
        if provider is None:
            raise EmailNotConfiguredError(EMAIL_NOT_CONFIGURED)
        user = db.query(User).filter(User.email == email, User.active.is_(True)).first()
        if user:
            auth_service.request_email_otp(db, user, provider)
    except EmailNotConfiguredError as exc:
        raise HTTPException(503, EMAIL_NOT_CONFIGURED) from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Email delivery failed. Please try again later.") from exc
    return {"message": _delivery_message("otp")}


@router.post("/otp/verify")
def otp_verify(data: OtpVerifyIn, request: Request, db: Session = Depends(get_db)):
    s = config.settings
    email = str(data.email).strip().lower()
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("otp_verify_ip", _ip(request)), s.otp_verify_max_per_email_per_15m, 900
    )
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("otp_verify_email", email), s.otp_verify_max_per_email_per_15m, 900
    )
    user = db.query(User).filter(User.email == email, User.active.is_(True)).first()
    if not user or not auth_service.verify_email_otp(db, user, data.code):
        raise HTTPException(401, OTP_FAILED)
    _record_login(db, user)
    return {"token": auth_service.create_session(db, user), "user": user_payload(user)}


@router.post("/password/reset")
def password_reset(data: PasswordResetIn, request: Request, db: Session = Depends(get_db)):
    s = config.settings
    email = str(data.email).strip().lower()
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("reset_ip", _ip(request)), s.reset_max_per_ip_per_hour, 3600
    )
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("reset_email", email), s.reset_max_per_email_per_hour, 3600
    )
    try:
        provider = get_email_provider()
        if provider is None:
            raise EmailNotConfiguredError(EMAIL_NOT_CONFIGURED)
        user = db.query(User).filter(User.email == email, User.active.is_(True)).first()
        if user:
            auth_service.request_password_reset(db, user, provider)
    except EmailNotConfiguredError as exc:
        raise HTTPException(503, EMAIL_NOT_CONFIGURED) from exc
    except RuntimeError as exc:
        raise HTTPException(503, "Email delivery failed. Please try again later.") from exc
    return {"message": _delivery_message("reset")}


@router.post("/password/reset/confirm")
def password_reset_confirm(
    data: PasswordResetConfirmIn,
    request: Request,
    db: Session = Depends(get_db),
):
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("reset_confirm_ip", _ip(request)), 10, 900
    )
    auth_service.confirm_password_reset(db, data.token, data.newPassword)
    write_audit(db, "user.password_reset")
    db.commit()
    return {"message": "Password updated. All existing sessions were revoked. Please sign in again."}
