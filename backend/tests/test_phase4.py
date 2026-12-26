"""Phase 4 security tests: sessions, hashing, rate limits, OTP/reset, phone, authorization."""
from __future__ import annotations

import dataclasses
import json
import multiprocessing
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import jwt
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core import config
from app.core.time import db_now
from app.database import SessionLocal
from app.main import app
from app.models import AuthCredential, AuthRateLimit, Session as AuthSession, User
from app.security import ALGORITHM, JWT_AUDIENCE, JWT_ISSUER, hash_password, needs_rehash, sha256_hex, verify_password


def _rate_limit_process(db_url: str, scope: str, result_queue) -> None:
    """Top-level worker so multiprocessing spawn can import it cleanly."""
    import os
    os.environ["DATABASE_URL"] = db_url
    from app.database import SessionLocal
    from app.services.rate_limit import check_rate_limit

    with SessionLocal() as db:
        try:
            check_rate_limit(db, scope, limit=1, window_seconds=60)
            result_queue.put(200)
        except HTTPException as exc:
            result_queue.put(exc.status_code)
        except Exception as exc:
            result_queue.put(f"error:{type(exc).__name__}:{exc}")


@pytest.fixture()
def strict_settings(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(
        config,
        "settings",
        dataclasses.replace(
            config.settings,
            email_provider="local",
            local_outbox_dir=tmp_path / "outbox",
            login_max_failures=3,
            login_lockout_minutes=15,
            login_max_per_email_per_minute=5,
            login_max_per_ip_per_minute=100,
            signup_max_per_ip_per_hour=10,
            otp_request_max_per_email_per_hour=3,
            otp_request_max_per_ip_per_hour=100,
            otp_verify_max_per_email_per_15m=5,
            reset_max_per_email_per_hour=3,
            reset_max_per_ip_per_hour=100,
        ),
    )
    return config.settings


def outbox_message(folder: Path) -> dict:
    files = sorted(folder.glob("*.json"))
    assert files, "Expected a local outbox message"
    return json.loads(files[-1].read_text(encoding="utf-8"))


def test_argon2id_hashes_and_corrupt_hash_handling():
    hashed = hash_password("StrongPass123!")
    assert hashed.startswith("$argon2id$")
    assert "m=65536,t=3,p=4" in hashed
    assert not needs_rehash(hashed)
    assert verify_password("StrongPass123!", hashed)
    assert not verify_password("wrong", hashed)
    assert not verify_password("StrongPass123!", "not-a-valid-hash")
    assert needs_rehash("not-a-valid-hash")


def test_session_lifecycle_revocation_and_websocket(client: TestClient, auth_headers):
    headers1, user = auth_headers("Ayesha", "ayesha@example.com")
    token1 = headers1["Authorization"].split(" ", 1)[1]
    claims = jwt.decode(token1, config.settings.secret_key, algorithms=[ALGORITHM], audience=JWT_AUDIENCE, issuer=JWT_ISSUER)
    assert claims["sub"] == str(user["id"])
    assert claims["typ"] == "access" and claims["jti"] and claims["exp"] > claims["iat"]

    with SessionLocal() as db:
        row = db.get(AuthSession, claims["jti"])
        assert row is not None and row.revoked_at is None
        assert row.token_hash == sha256_hex(token1) and token1 not in row.token_hash
        assert db.query(AuthSession).count() == 1

    # Second login creates a separate session.
    login = client.post("/auth/login", json={"email": "ayesha@example.com", "password": "StrongPass123!"})
    assert login.status_code == 200
    token2 = login.json()["token"]
    headers2 = {"Authorization": f"Bearer {token2}"}
    with SessionLocal() as db:
        assert db.query(AuthSession).count() == 2

    assert client.post("/auth/logout", headers=headers1).status_code == 200
    assert client.get("/me", headers=headers1).status_code == 401
    assert client.get("/me", headers=headers2).status_code == 200
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/ws/conversations/support?token={token1}"):
            pass
    assert exc.value.code == 1008
    with client.websocket_connect(f"/ws/conversations/support?token={token2}"):
        pass

    # Stateless / forged JWTs without a tracked session are rejected.
    forged = jwt.encode(
        {"sub": str(user["id"]), "exp": claims["exp"], "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "typ": "access"},
        config.settings.secret_key,
        algorithm=ALGORITHM,
    )
    assert client.get("/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_deactivation_password_change_and_session_revocation(client: TestClient, auth_headers):
    h1, _ = auth_headers("Bilal", "bilal@example.com")
    h2 = {"Authorization": f"Bearer {client.post('/auth/login', json={'email': 'bilal@example.com', 'password': 'StrongPass123!'}).json()['token']}"}
    assert client.post("/me/password", headers=h1, json={"currentPassword": "wrong", "newPassword": "NewStrongPass123!"}).status_code == 400
    assert client.post("/me/password", headers=h1, json={"currentPassword": "StrongPass123!", "newPassword": "NewStrongPass123!"}).status_code == 200
    assert client.get("/me", headers=h1).status_code == 200
    assert client.get("/me", headers=h2).status_code == 401
    assert client.post("/auth/login", json={"email": "bilal@example.com", "password": "StrongPass123!"}).status_code == 401
    assert client.post("/auth/login", json={"email": "bilal@example.com", "password": "NewStrongPass123!"}).status_code == 200

    assert client.delete("/me", headers=h1).status_code == 200
    assert client.get("/me", headers=h1).status_code == 401
    assert client.post("/auth/login", json={"email": "bilal@example.com", "password": "NewStrongPass123!"}).status_code == 401
    with SessionLocal() as db:
        assert db.query(AuthSession).filter(AuthSession.revoked_at.is_(None)).count() == 0


def test_login_brute_force_lockout_and_concurrency(client: TestClient, strict_settings):
    res = client.post("/auth/signup", json={"name": "Target", "email": "target@example.com", "password": "StrongPass123!"})
    assert res.status_code == 200

    for _ in range(strict_settings.login_max_failures):
        bad = client.post("/auth/login", json={"email": "target@example.com", "password": "WrongPass123!"})
        assert bad.status_code == 401 and bad.json()["detail"] == "Email or password is incorrect."

    locked = client.post("/auth/login", json={"email": "target@example.com", "password": "StrongPass123!"})
    assert locked.status_code == 429

    # Other accounts are not denied service by one email's lockout.
    other = client.post("/auth/signup", json={"name": "Other", "email": "other@example.com", "password": "StrongPass123!"})
    assert other.status_code == 200

    with SessionLocal() as db:
        row = db.query(AuthRateLimit).filter(AuthRateLimit.scope.like("login_fail:%")).first()
        assert row is not None and row.blocked_until is not None
        row.blocked_until = db_now(db) - timedelta(seconds=1)
        db.commit()
    assert client.post("/auth/login", json={"email": "target@example.com", "password": "StrongPass123!"}).status_code == 200

    # Concurrent failures respect the DB-backed counter (no race bypass).
    client.post("/auth/logout")
    statuses = []

    def bad_attempt(_: int) -> int:
        with TestClient(app) as c:
            return c.post("/auth/login", json={"email": "other@example.com", "password": "WrongPass123!"}).status_code

    with ThreadPoolExecutor(max_workers=5) as ex:
        statuses = list(ex.map(bad_attempt, range(5)))
    assert statuses.count(401) == strict_settings.login_max_failures
    assert statuses.count(429) >= 1


def test_signup_otp_and_reset_rate_limits(client: TestClient, strict_settings):
    for i in range(50):
        res = client.post(
            "/auth/signup",
            json={"name": f"User {i}", "email": f"u{i}@example.com", "password": "StrongPass123!"},
        )
        if res.status_code == 429:
            break
    assert res.status_code == 429
    assert client.post("/auth/otp/request", json={"email": "nobody@example.com"}).status_code == 200
    for _ in range(strict_settings.otp_request_max_per_email_per_hour - 1):
        assert client.post("/auth/otp/request", json={"email": "nobody@example.com"}).status_code == 200
    assert client.post("/auth/otp/request", json={"email": "nobody@example.com"}).status_code == 429
    assert client.post("/auth/password/reset", json={"email": "nobody@example.com"}).status_code == 200


def test_email_otp_local_outbox_replay_expiry_no_enumeration(client: TestClient, strict_settings):
    auth = client.post("/auth/signup", json={"name": "Ayesha", "email": "ayesha@example.com", "password": "StrongPass123!"}).json()
    assert auth["user"]["emailVerified"] is False

    unknown = client.post("/auth/otp/request", json={"email": "unknown@example.com"})
    known = client.post("/auth/otp/request", json={"email": "ayesha@example.com"})
    assert unknown.status_code == known.status_code == known.status_code == 200
    assert unknown.json() == known.json()
    assert len(list(strict_settings.local_outbox_dir.glob("*.json"))) == 1
    msg = outbox_message(strict_settings.local_outbox_dir)
    assert msg["delivered"] is False
    code = re.search(r"One-time code: (\d{6})", msg["body"]).group(1)

    with SessionLocal() as db:
        row = db.query(AuthCredential).filter(AuthCredential.kind == "email_otp").one()
        assert code not in row.secret_hash and row.secret_hash != code
        assert row.consumed_at is None

    assert client.post("/auth/otp/verify", json={"email": "unknown@example.com", "code": code}).status_code == 401
    assert client.post("/auth/otp/verify", json={"email": "ayesha@example.com", "code": "000000" if code != "000000" else "111111"}).status_code == 401
    with SessionLocal() as db:
        assert db.query(AuthCredential).filter(AuthCredential.kind == "email_otp").one().attempts == 1

    verified = client.post("/auth/otp/verify", json={"email": "ayesha@example.com", "code": code})
    assert verified.status_code == 200, verified.text
    assert verified.json()["user"]["emailVerified"] is True
    assert verified.json()["token"]
    assert client.get("/me", headers={"Authorization": f"Bearer {verified.json()['token']}"}).status_code == 200

    # Single-use: replay fails.
    assert client.post("/auth/otp/verify", json={"email": "ayesha@example.com", "code": code}).status_code == 401

    # Resend invalidates prior code; expired credential is rejected.
    client.post("/auth/otp/request", json={"email": "ayesha@example.com"})
    code2 = re.search(r"One-time code: (\d{6})", outbox_message(strict_settings.local_outbox_dir)["body"]).group(1)
    with SessionLocal() as db:
        latest = db.query(AuthCredential).filter(AuthCredential.kind == "email_otp").order_by(AuthCredential.id.desc()).first()
        latest.expires_at = db_now(db) - timedelta(minutes=1)
        db.commit()
    assert client.post("/auth/otp/verify", json={"email": "ayesha@example.com", "code": code2}).status_code == 401


def test_unconfigured_email_provider_is_honest_503(client: TestClient, auth_headers):
    auth_headers("Ayesha", "ayesha@example.com")
    r1 = client.post("/auth/otp/request", json={"email": "ayesha@example.com"})
    r2 = client.post("/auth/otp/request", json={"email": "unknown@example.com"})
    r3 = client.post("/auth/password/reset", json={"email": "ayesha@example.com"})
    assert r1.status_code == r2.status_code == r3.status_code == 503
    assert r1.json() == r2.json() == r3.json()
    assert client.post("/auth/otp/verify", json={"email": "ayesha@example.com", "code": "123456"}).status_code == 401
    with SessionLocal() as db:
        assert db.query(AuthCredential).count() == 0


def test_password_reset_token_lifecycle_and_session_revocation(client: TestClient, strict_settings):
    old_session = client.post("/auth/signup", json={"name": "Ayesha", "email": "ayesha@example.com", "password": "StrongPass123!"}).json()["token"]
    assert client.post("/auth/password/reset", json={"email": "unknown@example.com"}).status_code == 200
    assert client.post("/auth/password/reset", json={"email": "ayesha@example.com"}).status_code == 200
    body = outbox_message(strict_settings.local_outbox_dir)["body"]
    token = re.search(r"token=([A-Za-z0-9_\-]+)", body).group(1)

    with SessionLocal() as db:
        row = db.query(AuthCredential).filter(AuthCredential.kind == "password_reset").one()
        assert token not in row.secret_hash

    assert client.post("/auth/password/reset/confirm", json={"token": "invalid-token-value-123456", "newPassword": "NewStrongPass123!"}).status_code == 400
    confirmed = client.post("/auth/password/reset/confirm", json={"token": token, "newPassword": "NewStrongPass123!"})
    assert confirmed.status_code == 200, confirmed.text
    assert client.post("/auth/password/reset/confirm", json={"token": token, "newPassword": "AnotherPass123!"}).status_code == 400
    assert client.get("/me", headers={"Authorization": f"Bearer {old_session}"}).status_code == 401
    assert client.post("/auth/login", json={"email": "ayesha@example.com", "password": "StrongPass123!"}).status_code == 401
    new_login = client.post("/auth/login", json={"email": "ayesha@example.com", "password": "NewStrongPass123!"})
    assert new_login.status_code == 200 and new_login.json()["user"]["emailVerified"] is True

    # Expired reset token is rejected.
    assert client.post("/auth/password/reset", json={"email": "ayesha@example.com"}).status_code == 200
    token2 = re.search(r"token=([A-Za-z0-9_\-]+)", outbox_message(strict_settings.local_outbox_dir)["body"]).group(1)
    with SessionLocal() as db:
        row = db.query(AuthCredential).filter(AuthCredential.kind == "password_reset", AuthCredential.consumed_at.is_(None)).one()
        row.expires_at = db_now(db) - timedelta(minutes=1)
        db.commit()
    assert client.post("/auth/password/reset/confirm", json={"token": token2, "newPassword": "ThirdPass123!"}).status_code == 400


def test_phone_verification_honest_unavailable_and_configured_flow(client: TestClient, auth_headers, monkeypatch):
    headers, _ = auth_headers("Ayesha", "ayesha@example.com")
    r1 = client.post("/me/verification/phone", headers=headers, json={"phone": "+923001234567"})
    r2 = client.post("/me/verification/phone/confirm", headers=headers, json={"code": "123456"})
    assert r1.status_code == r2.status_code == 501
    assert client.get("/me", headers=headers).json()["phoneVerified"] is False

    # With test-only Twilio configuration and a mocked transport, real verification works.
    monkeypatch.setattr(
        config,
        "settings",
        dataclasses.replace(
            config.settings,
            sms_provider="twilio",
            twilio_account_sid="test-sid",
            twilio_auth_token="test-token",
            twilio_from_number="+10000000000",
        ),
    )
    sent = []

    def fake_post(url, **kwargs):
        sent.append(kwargs["data"]["Body"])

        class R:
            status_code = 201
        return R()

    monkeypatch.setattr("app.core.sms.httpx.post", fake_post)
    assert client.post("/me/verification/phone", headers=headers, json={"phone": "+923001234567"}).status_code == 200
    code = re.search(r"code is (\d{6})", sent[-1]).group(1)
    assert client.post("/me/verification/phone/confirm", headers=headers, json={"code": "000000" if code != "000000" else "111111"}).status_code == 400
    assert client.post("/me/verification/phone/confirm", headers=headers, json={"code": code}).status_code == 200
    assert client.get("/me", headers=headers).json()["phoneVerified"] is True
    assert client.post("/me/verification/phone/confirm", headers=headers, json={"code": code}).status_code == 400
    with SessionLocal() as db:
        row = db.query(AuthCredential).filter(AuthCredential.kind == "phone_otp").one()
        assert code not in row.secret_hash


def test_authorization_mass_assignment_and_security_headers(client: TestClient, auth_headers):
    signup = client.post(
        "/auth/signup",
        json={"name": "Mallory", "email": "mallory@example.com", "password": "StrongPass123!", "active": False, "emailVerified": True},
    )
    assert signup.status_code == 200
    assert signup.json()["user"]["emailVerified"] is False
    headers = {"Authorization": f"Bearer {signup.json()['token']}"}

    patched = client.patch(
        "/me",
        headers=headers,
        json={"name": "Mallory L.", "active": False, "id": 999, "password_hash": "pwned", "emailVerified": True},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Mallory L."
    assert patched.json()["emailVerified"] is False
    with SessionLocal() as db:
        row = db.query(User).filter(User.email == "mallory@example.com").one()
        assert row.active is True and row.password_hash != "pwned"

    # Email change resets verification.
    client.post("/auth/otp/verify", json={"email": "mallory@example.com", "code": "123456"})
    changed = client.patch("/me", headers=headers, json={"email": "mallory.new@example.com", "currentPassword": "StrongPass123!"})
    assert changed.status_code == 200 and changed.json()["emailVerified"] is False

    login = client.post("/auth/login", json={"email": "mallory.new@example.com", "password": "StrongPass123!"})
    assert login.status_code == 200
    assert "StrongPass123!" not in login.text
    assert login.headers["x-content-type-options"] == "nosniff"
    assert login.headers["x-frame-options"] == "DENY"
    assert login.headers["referrer-policy"] == "no-referrer"
    assert login.headers["cache-control"] == "no-store"
    assert client.get("/me", headers=headers).headers["cache-control"] == "no-store"
    allowed = client.get("/health", headers={"Origin": "http://localhost:5500"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5500"
    denied = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in denied.headers


def test_rate_limit_row_creation_concurrent_processes():
    """Regression: brand-new scope rows must not raise IntegrityError under simultaneous processes."""
    scope = f"race:{secrets.token_hex(8)}"
    ctx = multiprocessing.get_context("spawn")
    queue = ctx.Queue()
    procs = [
        ctx.Process(target=_rate_limit_process, args=(config.settings.database_url, scope, queue))
        for _ in range(4)
    ]
    for p in procs:
        p.start()
    results = [queue.get(timeout=30) for _ in procs]
    for p in procs:
        p.join(timeout=30)
        assert p.exitcode == 0
    queue.close()
    assert all(code in (200, 429) for code in results), results
    assert results.count(200) == 1 and results.count(429) == 3, results
    with SessionLocal() as db:
        rows = db.query(AuthRateLimit).filter(AuthRateLimit.scope == scope).all()
        assert len(rows) == 1 and rows[0].count == 1 and rows[0].blocked_until is not None


def test_local_outbox_wording_never_claims_delivery(client: TestClient, strict_settings):
    otp = client.post("/auth/otp/request", json={"email": "nobody@example.com"})
    reset = client.post("/auth/password/reset", json={"email": "nobody@example.com"})
    assert otp.status_code == reset.status_code == 200
    assert "local development outbox" in otp.json()["message"]
    assert "no email was delivered" in otp.json()["message"]
    assert "sent" not in otp.json()["message"]
    assert "local development outbox" in reset.json()["message"]
    assert "no email was delivered" in reset.json()["message"]


def test_hsts_respects_trust_proxy_headers(client: TestClient, monkeypatch):
    headers = {"X-Forwarded-Proto": "https"}
    # Secure default: forwarded headers are ignored, so plain HTTP must not get HSTS.
    assert config.settings.trust_proxy_headers is False
    assert "strict-transport-security" not in client.get("/health", headers=headers).headers
    monkeypatch.setattr(config, "settings", dataclasses.replace(config.settings, trust_proxy_headers=True))
    assert "strict-transport-security" in client.get("/health", headers=headers).headers
    assert "strict-transport-security" not in client.get("/health").headers
