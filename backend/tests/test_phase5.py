"""Phase 5 regression tests: durable real-time events, WebSocket auth/delivery/cleanup."""
from __future__ import annotations

import dataclasses
import json
from starlette.websockets import WebSocketDisconnect

import pytest
from fastapi.testclient import TestClient

from app.core import config
from app.database import SessionLocal
from app.models import RealtimeEvent
from app.services.realtime import conversation_channel, pool_channel

from .test_pool_contract import frontend_fields, multipart


def test_websocket_message_delivery_per_recipient_mine_and_cleanup(client: TestClient, auth_headers):
    alice_headers, alice = auth_headers("Alice", "alice@example.com")
    bob_headers, bob = auth_headers("Bob", "bob@example.com")
    created = client.post(
        "/conversations",
        headers=alice_headers,
        json={"kind": "private", "title": "Alice & Bob", "participantIds": [bob["id"]]},
    )
    cid = int(created.json()["id"])
    alice_token = alice_headers["Authorization"].split(" ", 1)[1]
    bob_token = bob_headers["Authorization"].split(" ", 1)[1]
    hub = client.app.state.event_hub

    with client.websocket_connect(f"/ws/conversations/{cid}?token={alice_token}") as ws_a, \
         client.websocket_connect(f"/ws/conversations/{cid}?token={bob_token}") as ws_b:
        assert ws_a.receive_json()["type"] == "ready"
        assert ws_b.receive_json()["type"] == "ready"
        assert len(hub.manager._by_ws) == 2

        res = client.post(f"/conversations/{cid}/messages", headers=alice_headers, json={"text": "Hello Bob"})
        assert res.status_code == 200
        ev_a = ws_a.receive_json()
        ev_b = ws_b.receive_json()
        assert ev_a["type"] == ev_b["type"] == "message_created"
        assert ev_a["channel"] == ev_b["channel"] == conversation_channel(cid)
        assert ev_a["eventId"] == ev_b["eventId"]
        assert ev_a["data"]["text"] == ev_b["data"]["text"] == "Hello Bob"
        assert ev_a["data"]["mine"] is True
        assert ev_b["data"]["mine"] is False
        assert ev_b["data"]["senderId"] == alice["id"]

    assert hub.manager._by_ws == {}
    assert hub.manager._by_channel == {}


def test_websocket_pool_progress_and_events_api(client: TestClient, auth_headers):
    owner_headers, _ = auth_headers("Owner", "owner@example.com")
    joiner_headers, joiner = auth_headers("Joiner", "joiner@example.com")
    outsider_headers, _ = auth_headers("Outsider", "outsider@example.com")
    token = owner_headers["Authorization"].split(" ", 1)[1]

    pool = client.post("/pools", headers=owner_headers, json=frontend_fields(qty=10, goal=100)).json()
    pid = int(pool["id"])
    with client.websocket_connect(f"/ws/pools/{pid}?token={token}") as ws:
        assert ws.receive_json()["type"] == "ready"
        assert client.post(f"/pools/{pid}/join", headers=joiner_headers, json={"quantity": 70, "consent": True}).status_code == 200
        ev = ws.receive_json()
        assert ev["type"] == "pool_updated"
        assert ev["channel"] == pool_channel(pid)
        assert ev["data"]["qty"] == 80 and ev["data"]["status"] == "Almost There"
        assert ev["data"]["members"] == 2

        assert client.delete(f"/pools/{pid}/membership", headers=joiner_headers).status_code == 200
        ev2 = ws.receive_json()
        assert ev2["data"]["qty"] == 10 and ev2["data"]["status"] == "Gathering"

    # REST polling fallback with authorization and cursor.
    assert client.get("/events").status_code == 401
    owner_events = client.get("/events", headers=owner_headers).json()
    assert owner_events["items"] and owner_events["latestId"] >= ev2["eventId"]
    assert client.get("/events", headers=owner_headers, params={"after": owner_events["latestId"]}).json()["items"] == []
    assert client.get("/events", headers=owner_headers, params={"channel": pool_channel(pid)}).json()["items"]
    assert client.get("/events", headers=outsider_headers).json()["items"] == []
    assert client.get("/events", headers=outsider_headers, params={"channel": pool_channel(pid)}).json()["items"] == []


def test_websocket_auth_revocation_and_membership(client: TestClient, auth_headers):
    owner_headers, owner = auth_headers("Owner", "owner@example.com")
    joiner_headers, joiner = auth_headers("Joiner", "joiner@example.com")
    outsider_headers, _ = auth_headers("Outsider", "outsider@example.com")
    pool = client.post("/pools", headers=owner_headers, json=frontend_fields(qty=5)).json()
    pid = int(pool["id"])
    assert client.post(f"/pools/{pid}/join", headers=joiner_headers, json={"quantity": 2, "consent": True}).status_code == 200

    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect(f"/ws/pools/{pid}?token=bad"):
            pass
    assert exc.value.code == 1008
    outsider_token = outsider_headers["Authorization"].split(" ", 1)[1]
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/pools/{pid}?token={outsider_token}"):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/conversations/group:{pid}?token={outsider_token}"):
            pass

    # Leaving the pool revokes group chat membership.
    joiner_token = joiner_headers["Authorization"].split(" ", 1)[1]
    assert client.get(f"/conversations/group:{pid}/messages", headers=joiner_headers).status_code == 200
    assert client.delete(f"/pools/{pid}/membership", headers=joiner_headers).status_code == 200
    assert client.get(f"/conversations/group:{pid}/messages", headers=joiner_headers).status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/conversations/group:{pid}?token={joiner_token}"):
            pass

    # Revoked session cannot open WebSocket.
    owner_token = owner_headers["Authorization"].split(" ", 1)[1]
    assert client.post("/auth/logout", headers=owner_headers).status_code == 200
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/pools/{pid}?token={owner_token}"):
            pass


def test_cross_process_event_visibility_via_db_polling(client: TestClient, auth_headers, monkeypatch):
    monkeypatch.setattr(config, "settings", dataclasses.replace(config.settings, realtime_poll_seconds=0.1))
    headers, user = auth_headers("Owner", "owner@example.com")
    token = headers["Authorization"].split(" ", 1)[1]
    pool = client.post("/pools", headers=headers, json=frontend_fields(qty=5)).json()
    pid = int(pool["id"])

    with client.websocket_connect(f"/ws/pools/{pid}?token={token}") as ws:
        assert ws.receive_json()["type"] == "ready"
        # Simulate another backend process committing an event without local wake().
        with SessionLocal() as db:
            db.add(
                RealtimeEvent(
                    channel=pool_channel(pid),
                    event_type="pool_updated",
                    payload_json=json.dumps({"poolId": str(pid), "qty": 42, "goal": 100, "status": "Gathering", "members": 1}),
                    actor_id=user["id"],
                )
            )
            db.commit()
        ev = ws.receive_json()
        assert ev["type"] == "pool_updated" and ev["data"]["qty"] == 42
