"""Password hashing, JWT creation/validation and active-session enforcement."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .core import config
from .core.time import as_utc, now_utc
from .database import get_db
from .models import Session as AuthSession, User

ALGORITHM = "HS256"
JWT_ISSUER = "bulkpool"
JWT_AUDIENCE = "bulkpool-web"
SECRET_KEY = config.settings.secret_key  # exported for WebSocket auth compatibility

# Argon2id: memory-hard, side-channel resistant, explicit parameters for reproducible upgrades.
hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,  # 64 MiB
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)
bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        return hasher.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError, ValueError):
        return False


def needs_rehash(stored_hash: str) -> bool:
    try:
        return hasher.check_needs_rehash(stored_hash)
    except (InvalidHashError, ValueError):
        return True


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_secret(secret: str, purpose: str) -> str:
    """Keyed, domain-separated hash for OTP/reset secrets stored in the database."""
    key = config.settings.secret_key.encode("utf-8")
    return hmac.new(key, f"{purpose}:{secret}".encode("utf-8"), hashlib.sha256).hexdigest()


def create_token(session_id: str, user_id: int, expires_at: datetime) -> str:
    issued = now_utc()
    payload = {
        "sub": str(user_id),
        "jti": session_id,
        "typ": "access",
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "iat": int(issued.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return jwt.encode(payload, config.settings.secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> dict:
    return jwt.decode(
        token,
        config.settings.secret_key,
        algorithms=[ALGORITHM],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
        options={"require": ["sub", "jti", "typ", "iat", "exp"]},
    )


def current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    try:
        payload = decode_token(credentials.credentials)
        if payload["typ"] != "access":
            raise ValueError("Wrong token type")
        user_id = int(payload["sub"])
        session_id = str(payload["jti"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    session = db.get(AuthSession, session_id)
    expected_hash = sha256_hex(credentials.credentials)
    now = now_utc()
    if (
        session is None
        or session.user_id != user_id
        or not hmac.compare_digest(session.token_hash, expected_hash)
        or session.revoked_at is not None
        or as_utc(session.expires_at) <= now
    ):
        raise HTTPException(status_code=401, detail="Invalid or expired session")

    user = db.get(User, user_id)
    if not user or not user.active:
        raise HTTPException(status_code=401, detail="Account unavailable")

    if session.last_used_at is None or (now - as_utc(session.last_used_at)) > timedelta(minutes=5):
        session.last_used_at = now
        db.commit()

    request.state.auth_session = session
    return user


def authenticate_websocket_token(db: Session, token: str) -> User | None:
    """Same session checks as HTTP, used by WebSocket handshake."""
    try:
        payload = decode_token(token)
        if payload["typ"] != "access":
            return None
        user_id = int(payload["sub"])
        session = db.get(AuthSession, str(payload["jti"]))
        now = now_utc()
        if (
            session is None
            or session.user_id != user_id
            or not hmac.compare_digest(session.token_hash, sha256_hex(token))
            or session.revoked_at is not None
            or as_utc(session.expires_at) <= now
        ):
            return None
        user = db.get(User, user_id)
        return user if user and user.active else None
    except Exception:
        return None


def active_session(request: Request, user: User = Depends(current_user)) -> AuthSession:
    """Dependency for endpoints that need to revoke the caller's own session."""
    return request.state.auth_session


def optional_user(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
                  db: Session = Depends(get_db)) -> User | None:
    """For public pages that show more to members."""
    try:
        return current_user(request, credentials, db) if credentials else None
    except HTTPException:
        return None
