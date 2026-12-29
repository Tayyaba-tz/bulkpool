"""Magic links, sessions, export, deletion, privacy, moderation and WhatsApp."""
import json
import re

from app.core import config, whatsapp
from app.database import SessionLocal
from app.models import User


def token_of(text):
    return re.search(r"#magic\?token=([\w\-%]+)", text).group(1)


def test_magic_link_and_refresh(client, auth_headers, tmp_path):
    auth_headers("Magic User", "magic@example.com")
    before = (config.settings.email_provider, config.settings.local_outbox_dir)
    object.__setattr__(config.settings, "email_provider", "local")
    object.__setattr__(config.settings, "local_outbox_dir", tmp_path)
    try:
        assert client.post("/auth/magic-link", json={"email": "magic@example.com"}).status_code == 200
        token = token_of(next(tmp_path.glob("*.json")).read_text())
    finally:
        object.__setattr__(config.settings, "email_provider", before[0])
        object.__setattr__(config.settings, "local_outbox_dir", before[1])
    first = client.post("/auth/magic-link/verify", json={"token": token})
    assert first.status_code == 200, first.text
    assert client.post("/auth/magic-link/verify", json={"token": token}).status_code == 401
    old = {"Authorization": f"Bearer {first.json()['token']}"}
    new = {"Authorization": f"Bearer {client.post('/auth/refresh', headers=old).json()['token']}"}
    assert client.get("/me", headers=old).status_code == 401
    assert client.get("/me", headers=new).status_code == 200


def test_location_is_approximate_for_outsiders(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Owner", "o@example.com")
    other, _ = auth_headers("Other", "x@example.com")
    pool = client.post("/pools", headers=owner, json={
        **pool_payload, "lat": 31.520412, "lng": 74.358749,
        "locationLabel": "House 7, Street 2, Gulberg, Lahore"}).json()
    assert pool["lat"] == 31.520412
    public = client.get(f"/pools/{pool['id']}").json()
    assert public["lat"] == 31.52 and public["locationLabel"] == "Gulberg, Lahore"
    assert client.get("/pools", headers=other).json()["items"][0]["lat"] == 31.52


def test_counters_export_and_delete(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Owner", "o@example.com")
    client.post("/pools", headers=owner, json=pool_payload)
    assert client.get("/counters", headers=owner).json()["orders"] == 1
    data = client.get("/me/export", headers=owner).json()
    assert data["profile"]["email"] == "o@example.com" and "password_hash" not in data["profile"]
    assert client.delete("/me", headers=owner).status_code == 200
    assert client.get("/me", headers=owner).status_code == 401
    with SessionLocal() as db:
        user = db.query(User).one()
        assert user.name == "Deleted user" and "example.com" not in user.email
    assert client.get("/pools").json()["items"] == []


def test_reports_need_a_moderator(client, auth_headers, pool_payload, monkeypatch):
    owner, _ = auth_headers("Owner", "o@example.com")
    admin, _ = auth_headers("Admin", "admin@example.com")
    pool = client.post("/pools", headers=owner, json=pool_payload).json()
    assert client.post("/reports", headers=admin, json={"poolId": int(pool["id"]), "reason": "spam"}).status_code == 201
    monkeypatch.setenv("ADMIN_EMAILS", "admin@example.com")
    assert client.get("/admin/reports", headers=admin).status_code == 403  # address not verified yet
    with SessionLocal() as db:
        db.query(User).filter_by(email="admin@example.com").one().email_verified = True
        db.commit()
    report = client.get("/admin/reports", headers=admin).json()["items"][0]
    assert client.post(f"/admin/reports/{report['id']}", headers=admin, json={"action": "hide_pool"}).status_code == 200
    assert client.get(f"/pools/{pool['id']}").status_code == 404


def test_whatsapp_request_matches_the_cloud_api(monkeypatch):
    seen = {}

    class Ok:
        status_code = 200

    def post(url, **kwargs):
        seen.update(url=url, **kwargs)
        return Ok()

    monkeypatch.setattr(whatsapp.httpx, "post", post)
    whatsapp.WhatsAppProvider("t", "42", "verification_code", "en_US", "v25.0").send_otp("0300-7654321", "998877", 10)
    assert seen["url"] == "https://graph.facebook.com/v25.0/42/messages"
    assert seen["json"]["to"] == "923007654321"
    assert json.dumps(seen["json"]).count("998877") == 2
