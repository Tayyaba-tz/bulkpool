"""Behavioral tests for the current backend foundation (Tasks 1, 2, 4, 6 basics).

These test real outcomes, not just that routes exist. Known contract gaps are
documented in backend/README_BACKEND.md and addressed in later increments.
"""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.core.config import settings
from app.database import SessionLocal
from app.models import ConversationMember, User


def test_health_and_config(client: TestClient):
    assert client.get("/").json() == {"message": "Welcome to BulkPool API", "status": "running"}
    assert client.get("/health").json() == {"status": "healthy", "service": "BulkPool API"}

    assert len(settings.secret_key) >= 32
    assert settings.secret_key != "local-development-only-change-me"
    assert "bulkpool" in settings.database_url.lower()

    ok = client.get("/health", headers={"Origin": "http://localhost:5500"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5500"
    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in blocked.headers


def test_signup_login_password_hashing_and_me(client: TestClient, auth_headers):
    headers, user = auth_headers("Ayesha Malik", "ayesha@example.com")
    assert user["name"] == "Ayesha Malik"
    assert user["email"] == "ayesha@example.com"
    assert user["emailVerified"] is False
    assert user["phoneVerified"] is False
    assert headers["Authorization"].startswith("Bearer ")

    with SessionLocal() as db:
        row = db.query(User).filter(User.email == "ayesha@example.com").one()
        assert row.password_hash != "StrongPass123!"
        assert row.password_hash.startswith("$argon2")

    dup = client.post(
        "/auth/signup",
        json={"name": "Other", "email": "AYESHA@example.com", "password": "StrongPass123!"},
    )
    assert dup.status_code == 409

    bad_login = client.post(
        "/auth/login", json={"email": "ayesha@example.com", "password": "WrongPass123!"}
    )
    assert bad_login.status_code == 401

    login = client.post(
        "/auth/login", json={"email": "ayesha@example.com", "password": "StrongPass123!"}
    )
    assert login.status_code == 200
    assert login.json()["token"]

    assert client.get("/me").status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer invalid.token.value"}).status_code == 401
    me = client.get("/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "ayesha@example.com"


def test_profile_patch_and_account_deactivation(client: TestClient, auth_headers):
    headers, _ = auth_headers("Bilal Ahmed", "bilal@example.com")
    res = client.patch(
        "/me",
        headers=headers,
        json={"name": "Bilal A.", "phone": "+92 300 1234567", "location": "Karachi", "bio": "Buyer"},
    )
    assert res.status_code == 200
    assert res.json()["name"] == "Bilal A."
    assert res.json()["phone"] == "+92 300 1234567"
    assert res.json()["bio"] == "Buyer"

    assert client.patch("/me", headers=headers, json={"name": "x"}).status_code == 422

    deleted = client.delete("/me", headers=headers)
    assert deleted.status_code == 200
    assert client.get("/me", headers=headers).status_code == 401
    assert (
        client.post("/auth/login", json={"email": "bilal@example.com", "password": "StrongPass123!"}).status_code
        == 401
    )


def test_pools_join_status_transitions_and_leave_rule(client: TestClient, auth_headers, pool_payload):
    owner_headers, owner = auth_headers("Owner", "owner@example.com")
    joiner_headers, joiner = auth_headers("Joiner", "joiner@example.com")

    created = client.post("/pools", headers=owner_headers, json=pool_payload)
    assert created.status_code == 200, created.text
    pool = created.json()
    pool_id = pool["id"]
    assert pool["status"] == "Gathering"
    # Current documented MVP behavior: creating a pool adds the owner with 1 unit.
    assert pool["qty"] == 1
    assert pool["ownerId"] == str(owner["id"])

    # Ownership checks
    assert client.patch(f"/pools/{pool_id}", headers=joiner_headers, json=pool_payload).status_code == 403
    edited = client.patch(
        f"/pools/{pool_id}", headers=owner_headers, json={**pool_payload, "subtitle": "Updated"}
    )
    assert edited.status_code == 200
    assert edited.json()["subtitle"] == "Updated"

    # Join to 80% -> Almost There
    join_res = client.post(
        f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 79, "note": "Need 79"}
    )
    assert join_res.status_code == 200, join_res.text
    assert join_res.json()["qty"] == 80
    assert join_res.json()["status"] == "Almost There"
    assert join_res.json()["members"] == 2

    # Update quantity to reach MOQ
    update_res = client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 99})
    assert update_res.status_code == 200
    assert update_res.json()["qty"] == 100
    assert update_res.json()["status"] == "MOQ Reached"

    # Backend-enforced rule: cannot leave once MOQ is reached
    assert client.delete(f"/pools/{pool_id}/membership", headers=joiner_headers).status_code == 409
    assert client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 1}).status_code == 409

    orders = client.get("/orders", headers=joiner_headers).json()["items"]
    assert len(orders) == 1
    assert orders[0]["poolId"] == pool_id
    assert orders[0]["quantity"] == 99

    assert client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 0}).status_code == 422


def test_expired_pool_rejects_new_members(client: TestClient, auth_headers, pool_payload):
    owner_headers, _ = auth_headers("Owner2", "owner2@example.com")
    joiner_headers, _ = auth_headers("Joiner2", "joiner2@example.com")
    past = (date.today() - timedelta(days=1)).isoformat()
    created = client.post("/pools", headers=owner_headers, json={**pool_payload, "deadlineDate": past})
    assert created.status_code == 200
    assert created.json()["status"] == "Expired"
    assert (
        client.post(f"/pools/{created.json()['id']}/join", headers=joiner_headers, json={"quantity": 2}).status_code
        == 409
    )


def test_leave_before_moq_updates_demand(client: TestClient, auth_headers, pool_payload):
    owner_headers, _ = auth_headers("Owner3", "owner3@example.com")
    joiner_headers, _ = auth_headers("Joiner3", "joiner3@example.com")
    pool_id = client.post("/pools", headers=owner_headers, json=pool_payload).json()["id"]
    assert client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 10}).status_code == 200
    assert client.get(f"/pools/{pool_id}").json()["qty"] == 11
    assert client.delete(f"/pools/{pool_id}/membership", headers=joiner_headers).status_code == 200
    assert client.get(f"/pools/{pool_id}").json()["qty"] == 1
    assert client.get("/orders", headers=joiner_headers).json()["items"] == []


def test_quotes_calculation_and_authorization(client: TestClient, auth_headers, pool_payload):
    owner_headers, _ = auth_headers("Owner4", "owner4@example.com")
    other_headers, _ = auth_headers("Other4", "other4@example.com")
    pool_id = client.post("/pools", headers=owner_headers, json=pool_payload).json()["id"]
    # Join updates the owner's existing membership from 1 to 99 units.
    assert client.post(f"/pools/{pool_id}/join", headers=owner_headers, json={"quantity": 99}).status_code == 200
    assert client.get(f"/pools/{pool_id}").json()["qty"] == 99
    joiner_headers, _ = auth_headers("Member4", "member4@example.com")
    assert client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 1}).status_code == 200

    quote_payload = {
        "supplierName": "BulkHub",
        "moq": 100,
        "shipping": 20,
        "taxPercent": 10,
        "expiresAt": "2099-12-31",
        "individualUnitPrice": 15,
        "tiers": [
            {"minQty": 50, "unitPrice": 10},
            {"minQty": 100, "unitPrice": 8},
        ],
    }
    forbidden = client.post(f"/pools/{pool_id}/quotes", headers=other_headers, json=quote_payload)
    assert forbidden.status_code == 403

    created = client.post(f"/pools/{pool_id}/quotes", headers=owner_headers, json=quote_payload)
    assert created.status_code == 200, created.text
    quote = created.json()
    assert quote["quantity"] == 100
    assert quote["currentUnitPrice"] == pytest.approx(9.0)  # 8 * 1.10 + 20/100
    assert quote["unitsToNextTier"] == 0
    assert quote["savingsPerUnit"] == pytest.approx(6.0)

    listed = client.get(f"/pools/{pool_id}/quotes")
    assert listed.status_code == 200
    assert len(listed.json()["items"]) == 1


def test_conversations_messages_read_tracking_and_websocket_auth(client: TestClient, auth_headers):
    alice_headers, alice = auth_headers("Alice", "alice@example.com")
    bob_headers, bob = auth_headers("Bob", "bob@example.com")
    mallory_headers, _ = auth_headers("Mallory", "mallory@example.com")

    created = client.post(
        "/conversations",
        headers=alice_headers,
        json={"kind": "private", "title": "Alice & Bob", "participantIds": [bob["id"]]},
    )
    assert created.status_code == 200, created.text
    cid = created.json()["id"]

    unauth = client.get(f"/conversations/{cid}/messages")
    assert unauth.status_code == 401
    assert client.get(f"/conversations/{cid}/messages", headers=mallory_headers).status_code == 403
    assert (
        client.post(f"/conversations/{cid}/messages", headers=mallory_headers, json={"text": "hi"}).status_code
        == 403
    )
    assert client.post(f"/conversations/{cid}/read", headers=mallory_headers).status_code == 403

    sent = client.post(f"/conversations/{cid}/messages", headers=alice_headers, json={"text": "Hello Bob"})
    assert sent.status_code == 200
    assert isinstance(sent.json()["id"], int)

    msgs_bob = client.get(f"/conversations/{cid}/messages", headers=bob_headers)
    assert msgs_bob.status_code == 200
    assert len(msgs_bob.json()["items"]) == 1
    assert msgs_bob.json()["items"][0]["text"] == "Hello Bob"
    assert msgs_bob.json()["items"][0]["mine"] is False

    assert client.post(f"/conversations/{cid}/read", headers=bob_headers).status_code == 200
    with SessionLocal() as db:
        row = (
            db.query(ConversationMember)
            .filter(ConversationMember.conversation_id == int(cid), ConversationMember.user_id == bob["id"])
            .one()
        )
        assert row.last_read_at is not None

    # WebSocket: bad token rejected, valid member accepted
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/ws/conversations/{cid}?token=invalid"):
            pass
    assert exc.value.code == 1008

    token = alice_headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/ws/conversations/{cid}?token={token}"):
        pass


@pytest.mark.parametrize(
    "path,payload",
    [
        ("/auth/otp/request", {"email": "a@example.com"}),
        ("/auth/otp/verify", {"email": "a@example.com", "code": "123456"}),
        ("/auth/password/reset", {"email": "a@example.com"}),
        ("/me/verification/phone", {"phone": "+923001234567"}),
        ("/me/verification/phone/confirm", {"code": "123456"}),
    ],
)
def test_unimplemented_features_are_explicit_501(client: TestClient, auth_headers, path, payload):
    """Unfinished features must stay visibly unimplemented, never fake success."""
    _, _ = auth_headers("Honest", "honest@example.com")
    headers = {"Authorization": f"Bearer {client.post('/auth/login', json={'email': 'honest@example.com', 'password': 'StrongPass123!'}).json()['token']}"}
    res = client.post(path, headers=headers, json=payload)
    assert res.status_code == 501
