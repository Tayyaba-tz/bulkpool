"""Phase 3 behavioral tests: profiles, support, concurrency/consent, messaging, quotes."""
from __future__ import annotations

import base64
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import IntegrityError
from starlette.websockets import WebSocketDisconnect

from app.database import SessionLocal
from app.main import app
from app.models import Membership, Quote, QuoteTier, SupportDispute

from .test_pool_contract import frontend_fields, multipart


def tiny_jpeg_data_uri() -> str:
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "green").save(buf, format="JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def test_profile_settings_and_supported_fields_persist(client: TestClient, auth_headers):
    headers, user = auth_headers("Ayesha", "ayesha@example.com")
    assert client.get("/me", headers=headers).json()["settings"] == {
        "milestones": True,
        "buyerMessages": True,
        "sellerMessages": True,
        "publicPosts": True,
    }

    saved = client.put(
        "/me/settings",
        headers=headers,
        json={"milestones": False, "buyerMessages": True, "sellerMessages": False, "publicPosts": False},
    )
    assert saved.status_code == 200
    assert saved.json()["settings"]["milestones"] is False
    assert client.get("/me", headers=headers).json()["settings"] == saved.json()["settings"]
    login = client.post(
        "/auth/login", json={"email": "ayesha@example.com", "password": "StrongPass123!"}
    ).json()
    assert login["user"]["settings"] == saved.json()["settings"]
    assert client.put("/me/settings", headers=headers, json={"milestones": "maybe"}).status_code == 422
    assert client.put("/me/settings", json={"milestones": False}).status_code == 401

    avatar = tiny_jpeg_data_uri()
    patched = client.patch(
        "/me",
        headers=headers,
        json={
            "email": "new.email@example.com",
            "currentPassword": "StrongPass123!",
            "phone": "+92 300 1112223",
            "location": "Clifton, Karachi",
            "bio": "Organizer",
            "avatar": avatar,
            "emailVerified": True,   # client must never be able to grant verification
            "phoneVerified": True,
        },
    )
    assert patched.status_code == 200, patched.text
    me = patched.json()
    assert me["email"] == "new.email@example.com"
    assert me["avatar"] == avatar
    assert me["emailVerified"] is False and me["phoneVerified"] is False
    assert client.get("/me", headers=headers).json()["avatar"] == avatar

    # Invalid profile inputs and unsafe avatar rejected.
    assert client.patch("/me", headers=headers, json={"email": "not-an-email"}).status_code == 422
    assert client.patch("/me", headers=headers, json={"avatar": "data:text/html;base64,PHNjcmlwdD4="}).status_code == 422
    assert client.patch(
        "/me", headers=headers, json={"avatar": "data:image/jpeg;base64," + base64.b64encode(b"<html>").decode()}
    ).status_code == 422
    auth_headers("Other", "other@example.com")
    assert client.patch("/me", headers=headers, json={"email": "other@example.com", "currentPassword": "StrongPass123!"}).status_code == 409
    assert client.patch("/me", headers=headers, json={"avatar": ""}).status_code == 200
    assert client.get("/me", headers=headers).json()["avatar"] == ""


def test_support_disputes_storage_and_authorization(client: TestClient, auth_headers):
    reporter_headers, _ = auth_headers("Reporter", "reporter@example.com")
    other_headers, _ = auth_headers("Other", "other@example.com")
    owner_headers, _ = auth_headers("Owner", "owner@example.com")
    pool = client.post("/pools", headers=owner_headers, json=frontend_fields(qty=1)).json()

    created = client.post(
        "/support/disputes",
        headers=reporter_headers,
        json={
            "poolId": pool["id"],
            "poolName": pool["name"],
            "type": "A quantity or price looks wrong",
            "description": "The listed tier price does not match what the supplier quoted us.",
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["status"] == "Submitted"
    assert created.json()["id"].isdigit()

    mine = client.get("/support/disputes", headers=reporter_headers).json()["items"]
    assert len(mine) == 1
    assert mine[0]["poolId"] == pool["id"]
    assert client.get("/support/disputes", headers=other_headers).json()["items"] == []
    assert client.post("/support/disputes", headers=other_headers, json={"type": "Bad", "description": "short"}).status_code == 422
    assert client.post(
        "/support/disputes",
        headers=reporter_headers,
        json={"poolId": "999999", "type": "Something else", "description": "Description that is long enough."},
    ).status_code == 404
    assert client.post(
        "/support/disputes",
        json={"type": "Something else", "description": "Description that is long enough."},
    ).status_code == 401
    with SessionLocal() as db:
        assert db.query(SupportDispute).count() == 1


def test_consent_is_recorded_honestly(client: TestClient, auth_headers):
    owner_headers, _ = auth_headers("Owner", "owner@example.com")
    joiner_headers, joiner = auth_headers("Joiner", "joiner@example.com")
    pool_id = client.post("/pools", headers=owner_headers, json=frontend_fields(qty=1)).json()["id"]

    # Frontend currently omits consent: must not be silently recorded as True.
    assert client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 2}).status_code == 200
    with SessionLocal() as db:
        m = db.query(Membership).filter_by(pool_id=int(pool_id), user_id=joiner["id"]).one()
        assert m.consent is False

    assert client.post(
        f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 3, "consent": True}
    ).status_code == 200
    with SessionLocal() as db:
        m = db.query(Membership).filter_by(pool_id=int(pool_id), user_id=joiner["id"]).one()
        assert m.consent is True
    # Updating quantity without consent preserves the previously recorded consent.
    assert client.post(f"/pools/{pool_id}/join", headers=joiner_headers, json={"quantity": 4}).status_code == 200
    with SessionLocal() as db:
        m = db.query(Membership).filter_by(pool_id=int(pool_id), user_id=joiner["id"]).one()
        assert m.consent is True and m.quantity == 4


def test_concurrent_joins_cannot_overshoot_moq(auth_headers):
    owner_headers, _ = auth_headers("Owner", "owner@example.com")
    with TestClient(app) as c:
        created = c.post("/pools", headers=owner_headers, json=frontend_fields(qty=1, goal=10))
    assert created.status_code == 200
    pool_id = created.json()["id"]

    joiners = []
    for i in range(8):
        with TestClient(app) as c:
            res = c.post(
                "/auth/signup",
                json={"name": f"Joiner {i}", "email": f"joiner{i}@example.com", "password": "StrongPass123!"},
            )
            assert res.status_code == 200
            joiners.append(res.json()["token"])

    def attempt(token: str) -> int:
        with TestClient(app) as c:
            return c.post(
                f"/pools/{pool_id}/join",
                headers={"Authorization": f"Bearer {token}"},
                json={"quantity": 3},
            ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool_executor:
        statuses = list(pool_executor.map(attempt, joiners))

    assert statuses.count(200) == 3  # 1 + 3*3 = 10 (exact MOQ)
    assert statuses.count(409) == 5
    with TestClient(app) as c:
        final = c.get(f"/pools/{pool_id}").json()
    assert final["qty"] == 10 and final["status"] == "MOQ Reached"


def test_frontend_conversation_ids_auto_creation_and_unread(client: TestClient, auth_headers):
    owner_headers, owner = auth_headers("Owner", "owner@example.com")
    joiner_headers, joiner = auth_headers("Joiner", "joiner@example.com")
    outsider_headers, _ = auth_headers("Outsider", "outsider@example.com")

    # Support conversation exists for every user with frontend-compatible ID.
    support_items = client.get("/conversations", headers=owner_headers).json()["items"]
    assert any(c["id"] == "support" and c["role"] == "support" and c["kind"] == "direct" for c in support_items)
    assert client.post("/conversations/support/messages", headers=owner_headers, json={"text": "Need help"}).status_code == 200

    pool = client.post("/pools", headers=owner_headers, **multipart(frontend_fields(qty=5))).json()
    pid = pool["id"]
    owner_convs = client.get("/conversations", headers=owner_headers).json()["items"]
    assert any(
        c["id"] == f"group:{pid}" and c["kind"] == "group" and c["role"] == "group" and c["poolId"] == pid
        for c in owner_convs
    )
    assert client.get(f"/conversations/group:{pid}/messages", headers=outsider_headers).status_code == 403

    assert client.post(f"/pools/{pid}/join", headers=joiner_headers, json={"quantity": 5, "consent": True}).status_code == 200
    joiner_convs = client.get("/conversations", headers=joiner_headers).json()["items"]
    group = next(c for c in joiner_convs if c["id"] == f"group:{pid}")
    org = next(c for c in joiner_convs if c["id"] == f"org:{pid}")
    assert org["kind"] == "direct" and org["role"] == "seller" and org["name"] == owner["name"]
    assert group["unread"] == 0

    # Sending via logical IDs works for group, organizer and support.
    assert client.post(
        f"/conversations/group:{pid}/messages", headers=owner_headers, json={"text": "Supplier confirmed"}
    ).status_code == 200
    msgs = client.get(f"/conversations/group:{pid}/messages", headers=joiner_headers).json()["items"]
    assert len(msgs) == 1 and msgs[0]["text"] == "Supplier confirmed" and msgs[0]["mine"] is False

    after = client.get("/conversations", headers=joiner_headers).json()["items"]
    assert next(c for c in after if c["id"] == f"group:{pid}")["unread"] == 1
    # Sender's own message never counts as unread.
    assert next(c for c in client.get("/conversations", headers=owner_headers).json()["items"] if c["id"] == f"group:{pid}")["unread"] == 0

    assert client.post(f"/conversations/group:{pid}/read", headers=joiner_headers).status_code == 200
    unread_zero = client.get("/conversations", headers=joiner_headers).json()["items"]
    assert next(c for c in unread_zero if c["id"] == f"group:{pid}")["unread"] == 0

    assert client.post(f"/conversations/org:{pid}/messages", headers=joiner_headers, json={"text": "Hi organizer"}).status_code == 200
    owner_org = [
        c for c in client.get("/conversations", headers=owner_headers).json()["items"]
        if c["poolId"] == pid and c["kind"] == "direct"
    ]
    assert len(owner_org) == 1 and owner_org[0]["unread"] == 1 and owner_org[0]["role"] == "buyer"

    # Authorization on logical IDs.
    assert client.get(f"/conversations/org:{pid}/messages", headers=outsider_headers).status_code == 403
    assert client.post(f"/conversations/group:{pid}/read", headers=outsider_headers).status_code == 403
    assert client.post(f"/conversations/group:{pid}/messages", headers=outsider_headers, json={"text": "spam"}).status_code == 403
    own_support = client.get("/conversations/support/messages", headers=joiner_headers).json()["items"]
    assert own_support == []

    # WebSocket accepts logical IDs for members only.
    token = joiner_headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/ws/conversations/group:{pid}?token={token}"):
        pass
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/ws/conversations/group:{pid}?token=bad"):
            pass
    assert exc.value.code == 1008
    assert client.post("/conversations", headers=owner_headers, json={"kind": "invalid"}).status_code == 400


def test_quote_validation_expiry_and_pricing(client: TestClient, auth_headers):
    owner_headers, _ = auth_headers("Owner", "owner@example.com")
    other_headers, _ = auth_headers("Other", "other@example.com")
    pool_id = client.post("/pools", headers=owner_headers, json=frontend_fields(qty=10, goal=100)).json()["id"]

    base = {
        "supplierName": "BulkHub",
        "moq": 50,
        "shipping": 20,
        "taxPercent": 10,
        "expiresAt": (date.today() + timedelta(days=5)).isoformat(),
        "individualUnitPrice": 15,
        "tiers": [
            {"minQty": 50, "unitPrice": 10},
            {"minQty": 100, "unitPrice": 8},
        ],
    }
    assert client.post(f"/pools/{pool_id}/quotes", headers=other_headers, json=base).status_code == 403
    assert client.post(f"/pools/{pool_id}/quotes", json=base).status_code == 401

    invalid_patches = [
        {"supplierName": "x"},
        {"expiresAt": "not-a-date"},
        {"expiresAt": (date.today() - timedelta(days=1)).isoformat()},
        {"shipping": -1},
        {"taxPercent": 101},
        {"tiers": [{"minQty": 50, "unitPrice": 10}, {"minQty": 100, "unitPrice": 12}]},
        {"tiers": [{"minQty": 50, "unitPrice": 10}, {"minQty": 50, "unitPrice": 8}]},
    ]
    for patch in invalid_patches:
        res = client.post(f"/pools/{pool_id}/quotes", headers=owner_headers, json={**base, **patch})
        assert res.status_code == 422, (patch, res.text)
        assert isinstance(res.json()["detail"], str)

    # Demand 10 < first tier 50: no eligible tier price.
    created = client.post(f"/pools/{pool_id}/quotes", headers=owner_headers, json=base)
    assert created.status_code == 200, created.text
    q = created.json()
    assert q["currentTier"] is None and q["currentUnitPrice"] is None and q["savingsPerUnit"] is None
    assert q["unitsToNextTier"] == 40 and q["moqMet"] is False and q["unitsToMoq"] == 40

    # Raise demand to 100 -> tier 100, landed = 8*1.10 + 20/100 = 9.0, savings = 6.0.
    assert client.post(f"/pools/{pool_id}/join", headers=other_headers, json={"quantity": 90}).status_code == 200
    q = client.get(f"/pools/{pool_id}/quotes", headers=owner_headers).json()["items"][0]
    assert q["currentTier"] == 100
    assert q["currentUnitPrice"] == pytest.approx(9.0)
    assert q["savingsPerUnit"] == pytest.approx(6.0)
    assert q["unitsToNextTier"] == 0 and q["moqMet"] is True

    # DB constraint prevents duplicate tier quantities for one quote.
    with SessionLocal() as db:
        with pytest.raises(IntegrityError):
            with db.begin():
                db.add(QuoteTier(quote_id=q["id"], min_qty=100, unit_price=7))
    # Past-date quote is rejected; expired stored quote is excluded from listings.
    past = client.post(
        f"/pools/{pool_id}/quotes",
        headers=owner_headers,
        json={**base, "expiresAt": (date.today() - timedelta(days=1)).isoformat()},
    )
    assert past.status_code == 422
    with SessionLocal() as db:
        db.get(Quote, q["id"]).expires_at = (date.today() - timedelta(days=1)).isoformat()
        db.commit()
    assert client.get(f"/pools/{pool_id}/quotes", headers=owner_headers).json()["items"] == []
