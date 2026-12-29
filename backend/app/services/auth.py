"""Session lifecycle, single-use credentials and email/SMS verification workflows."""
from __future__ import annotations

import hmac
import secrets
import uuid
from datetime import timedelta
from urllib.parse import quote

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from ..core import config
from ..core.email import EmailNotConfiguredError, EmailProvider
from ..core.whatsapp import WhatsAppProvider as SmsProvider
from ..core.time import as_utc, db_now, now_utc
from ..models import AuthCredential, Session as AuthSession, User
from ..security import (
    create_token,
    hash_password,
    hash_secret,
    needs_rehash,
    sha256_hex,
    verify_password,
)

KIND_EMAIL_OTP = "email_otp"
KIND_PASSWORD_RESET = "password_reset"
KIND_PHONE_OTP = "phone_otp"
GENERIC_OTP_ERROR = "Invalid or expired verification code."
GENERIC_RESET_ERROR = "Invalid or expired reset link."


def client_ip(request: Request) -> str:
    if config.settings.trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if forwarded:
            return forwarded
    return request.client.host if request.client else "unknown"


def purge_expired_sessions(db: Session, user_id: int) -> None:
    db.query(AuthSession).filter(
        AuthSession.user_id == user_id,
        AuthSession.expires_at <= db_now(db),
    ).delete(synchronize_session=False)


def create_session(db: Session, user: User) -> str:
    purge_expired_sessions(db, user.id)
    expires_at = now_utc() + timedelta(minutes=config.settings.access_token_minutes)
    session_id = str(uuid.uuid4())
    token = create_token(session_id, user.id, expires_at)
    db.add(
        AuthSession(
            id=session_id,
            user_id=user.id,
            token_hash=sha256_hex(token),
            created_at=now_utc(),
            expires_at=expires_at,
        )
    )
    db.commit()
    return token


def revoke_session(db: Session, session: AuthSession) -> None:
    if session.revoked_at is None:
        session.revoked_at = now_utc()
        db.commit()


def revoke_all_sessions(db: Session, user_id: int, except_session_id: str | None = None) -> None:
    query = db.query(AuthSession).filter(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    if except_session_id:
        query = query.filter(AuthSession.id != except_session_id)
    for session in query.all():
        session.revoked_at = now_utc()
    db.commit()


def upgrade_password_hash(db: Session, user: User, password: str) -> None:
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        db.commit()


def generate_numeric_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def generate_reset_token() -> str:
    return secrets.token_urlsafe(32)


def _invalidate_credentials(db: Session, user_id: int, kind: str, target_hash: str) -> None:
    rows = (
        db.query(AuthCredential)
        .filter(
            AuthCredential.user_id == user_id,
            AuthCredential.kind == kind,
            AuthCredential.target_hash == target_hash,
            AuthCredential.consumed_at.is_(None),
        )
        .all()
    )
    for row in rows:
        row.consumed_at = now_utc()
    if rows:
        db.commit()


def issue_credential(
    db: Session,
    user: User,
    kind: str,
    target: str,
    secret: str,
    ttl_minutes: int,
) -> None:
    target_hash = sha256_hex(target.strip().lower())
    _invalidate_credentials(db, user.id, kind, target_hash)
    db.add(
        AuthCredential(
            user_id=user.id,
            kind=kind,
            target_hash=target_hash,
            secret_hash=hash_secret(secret, kind),
            created_at=now_utc(),
            expires_at=now_utc() + timedelta(minutes=ttl_minutes),
            consumed_at=None,
            attempts=0,
        )
    )
    db.commit()


def _latest_credential(db: Session, user: User, kind: str, target: str) -> AuthCredential | None:
    return (
        db.query(AuthCredential)
        .filter(
            AuthCredential.user_id == user.id,
            AuthCredential.kind == kind,
            AuthCredential.target_hash == sha256_hex(target.strip().lower()),
            AuthCredential.consumed_at.is_(None),
        )
        .order_by(AuthCredential.id.desc())
        .first()
    )


def consume_credential(
    db: Session,
    user: User,
    kind: str,
    target: str,
    secret: str,
    max_attempts: int,
) -> bool:
    row = _latest_credential(db, user, kind, target)
    if row is None or as_utc(row.expires_at) <= now_utc():
        return False
    expected = hash_secret(secret, kind)
    if not hmac.compare_digest(row.secret_hash, expected):
        row.attempts += 1
        if row.attempts >= max_attempts:
            row.consumed_at = now_utc()
        db.commit()
        return False
    row.consumed_at = now_utc()
    db.commit()
    return True


def _require_provider(provider: EmailProvider | None) -> EmailProvider:
    if provider is None:
        raise EmailNotConfiguredError("Email delivery is not configured on this server.")
    return provider


def request_email_otp(db: Session, user: User, provider: EmailProvider | None) -> None:
    email_provider = _require_provider(provider)
    code = generate_numeric_code()
    issue_credential(db, user, KIND_EMAIL_OTP, user.email, code, config.settings.otp_ttl_minutes)
    email_provider.send_otp(user.email, code, config.settings.otp_ttl_minutes)


def verify_email_otp(db: Session, user: User, code: str) -> bool:
    ok = consume_credential(
        db, user, KIND_EMAIL_OTP, user.email, code.strip(), config.settings.otp_max_attempts
    )
    from .accounts_extra import record_verification

    if ok and not user.email_verified:
        user.email_verified = True
        record_verification(db, user, "email", user.email)
        db.commit()
    return ok


def request_password_reset(db: Session, user: User, provider: EmailProvider | None) -> None:
    email_provider = _require_provider(provider)
    token = generate_reset_token()
    issue_credential(
        db, user, KIND_PASSWORD_RESET, user.email, token, config.settings.reset_ttl_minutes
    )
    link = f"{config.settings.frontend_url}/#reset-password?token={quote(token)}"
    email_provider.send_password_reset(user.email, link, config.settings.reset_ttl_minutes)


def confirm_password_reset(db: Session, token: str, new_password: str) -> User:
    candidate = hash_secret(token.strip(), KIND_PASSWORD_RESET)
    row = (
        db.query(AuthCredential)
        .filter(
            AuthCredential.kind == KIND_PASSWORD_RESET,
            AuthCredential.secret_hash == candidate,
            AuthCredential.consumed_at.is_(None),
        )
        .order_by(AuthCredential.id.desc())
        .first()
    )
    if row is None or as_utc(row.expires_at) <= now_utc():
        raise HTTPException(400, GENERIC_RESET_ERROR)
    if not hmac.compare_digest(row.secret_hash, candidate):
        raise HTTPException(400, GENERIC_RESET_ERROR)
    user = db.get(User, row.user_id)
    if not user or not user.active:
        raise HTTPException(400, GENERIC_RESET_ERROR)
    row.consumed_at = now_utc()
    user.password_hash = hash_password(new_password)
    user.email_verified = True  # Possession of the reset email proves email ownership.
    db.commit()
    revoke_all_sessions(db, user.id)
    return user


def change_password(db: Session, user: User, current_password: str, new_password: str, current_session_id: str | None = None) -> None:
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect.")
    user.password_hash = hash_password(new_password)
    db.commit()
    revoke_all_sessions(db, user.id, except_session_id=current_session_id)


def request_phone_otp(db: Session, user: User, phone: str, provider: SmsProvider | None) -> None:
    if provider is None:
        raise RuntimeError("SMS provider is not configured.")
    code = generate_numeric_code()
    issue_credential(db, user, KIND_PHONE_OTP, phone, code, config.settings.otp_ttl_minutes)
    provider.send_otp(phone, code, config.settings.otp_ttl_minutes)


def confirm_phone_otp(db: Session, user: User, phone: str, code: str) -> User:
    ok = consume_credential(
        db, user, KIND_PHONE_OTP, phone, code.strip(), config.settings.otp_max_attempts
    )
    if not ok:
        raise HTTPException(400, GENERIC_OTP_ERROR)
    user.phone = phone.strip()
    user.phone_verified = True
    db.commit()
    return user


def consume_link(db: Session, kind: str, token: str) -> User | None:
    """Single-use emailed link: find the row by the token's hash and use it up."""
    row = db.query(AuthCredential).filter(
        AuthCredential.kind == kind, AuthCredential.secret_hash == hash_secret(token.strip(), kind),
        AuthCredential.consumed_at.is_(None), AuthCredential.expires_at > db_now(db)).first()
    if row is None:
        return None
    won = db.query(AuthCredential).filter(AuthCredential.id == row.id, AuthCredential.consumed_at.is_(None)
                                          ).update({"consumed_at": now_utc()}, synchronize_session=False)
    db.commit()
    user = db.get(User, row.user_id)
    return user if won and user and user.active else None
