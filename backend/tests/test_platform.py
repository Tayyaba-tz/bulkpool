from app.database import SessionLocal
from app.models import AuditLog, Event


def test_health_and_request_id(client):
    assert client.get("/health").status_code == 200
    assert client.head("/health").status_code == 200
    assert client.get("/health").headers["x-request-id"]


def test_events_and_audit_trail(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Owner One", "owner@example.com")
    buyer, _ = auth_headers("Buyer Two", "buyer@example.com")
    pool = client.post("/pools", json={**pool_payload, "goal": 10, "qty": 4}, headers=owner).json()
    join = client.post(f"/pools/{pool['id']}/join", json={"quantity": 6}, headers=buyer)
    assert join.status_code == 200, join.text
    with SessionLocal() as db:
        names = [e.name for e in db.query(Event).order_by(Event.id)]
        actions = {a.action for a in db.query(AuditLog)}
    assert names.count("user.registered") == 2
    assert names.count("pool.moq_reached") == 1
    assert {"pool.created", "pool.joined"} <= set(names)
    assert {"user.signup", "pool.created", "pool.joined"} <= actions
