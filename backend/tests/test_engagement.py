"""Part 7 tests: notifications, pool alerts, sharing, referrals, savings and recurring orders."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.database import SessionLocal
from app.models import User
from app.engagement import notify
from app.engagement.alerts import run_pool_alerts, run_recurring_orders
from app.models_engagement import Notification

JOB = "j" * 40


def _create_pool(client, headers, payload):
    res = client.post("/pools", headers=headers, json=payload)
    assert res.status_code == 200, res.text
    return res.json()


def _join(client, headers, pool_id, quantity):
    res = client.post(f"/pools/{pool_id}/join", headers=headers, json={"quantity": quantity})
    assert res.status_code == 200, res.text


def _run_alerts(client, monkeypatch):
    monkeypatch.setenv("ENGAGEMENT_JOB_TOKEN", JOB)
    res = client.post("/engagement/run-alerts", headers={"X-Job-Token": JOB})
    assert res.status_code == 200, res.text
    return res.json()


def test_moq_80_alert_goes_to_every_member_once(client, auth_headers, pool_payload, monkeypatch):
    owner, owner_user = auth_headers("Hamza", "hamza@example.com")
    joiner, joiner_user = auth_headers("Sara", "sara@example.com")
    pool = _create_pool(client, owner, pool_payload)
    _join(client, joiner, pool["id"], 84)  # 1 + 84 = 85 of 100 units
    _run_alerts(client, monkeypatch)
    _run_alerts(client, monkeypatch)  # running again must not duplicate

    with SessionLocal() as db:
        rows = db.query(Notification).filter_by(kind="moq_80").all()
        assert sorted(r.user_id for r in rows) == sorted([owner_user["id"], joiner_user["id"]])
    assert client.get("/notifications", headers=joiner).json()["unread"] == 1


def test_deadline_alerts_for_48_and_24_hours(client, auth_headers, pool_payload):
    owner, owner_user = auth_headers("Hamza", "hamza@example.com")
    _create_pool(client, owner, pool_payload)  # deadline 2099-12-31
    now = datetime(2099, 12, 31, 0, 0, tzinfo=timezone.utc)  # about 19 hours before the end
    with SessionLocal() as db:
        run_pool_alerts(db, now=now)
        db.commit()
        kinds = {r.kind for r in db.query(Notification).filter_by(user_id=owner_user["id"]).all()}
    assert {"deadline_48h", "deadline_24h"} <= kinds
    assert "deadline_2h" not in kinds


def test_new_quote_alerts_members_but_not_the_owner(client, auth_headers, pool_payload, monkeypatch):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    joiner, _ = auth_headers("Sara", "sara@example.com")
    pool = _create_pool(client, owner, pool_payload)
    _join(client, joiner, pool["id"], 3)
    _run_alerts(client, monkeypatch)  # sets the starting point, alerts nothing

    quote = {"supplierName": "Acme Traders", "moq": 50, "tiers": [{"minQty": 1, "unitPrice": 90}]}
    assert client.post(f"/pools/{pool['id']}/quotes", headers=owner, json=quote).status_code == 200
    _run_alerts(client, monkeypatch)

    assert client.get("/notifications", headers=owner).json()["items"] == []
    items = client.get("/notifications", headers=joiner).json()["items"]
    assert [item["kind"] for item in items] == ["new_quote"]


def test_notification_channel_preferences(client, auth_headers):
    headers, _ = auth_headers("Sara", "sara@example.com")
    assert client.get("/me/notification-channels", headers=headers).json() == {
        "inApp": True, "email": True, "telegram": False, "push": False, "telegramLinked": False}
    # Telegram cannot be turned on without a chat ID.
    assert client.put("/me/notification-channels", headers=headers,
                      json={"telegram": True}).status_code == 422
    saved = client.put("/me/notification-channels", headers=headers,
                       json={"telegram": True, "telegramChatId": "12345", "email": False}).json()
    assert saved["telegram"] is True and saved["telegramLinked"] is True and saved["email"] is False


def test_share_link_counts_clicks_and_only_members_can_create_it(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    stranger, _ = auth_headers("Ali", "ali@example.com")
    pool = _create_pool(client, owner, pool_payload)
    link = client.post(f"/pools/{pool['id']}/share", headers=owner).json()
    assert f"#order?id={pool['id']}" in link["url"]

    opened = client.get(f"/share/{link['token']}").json()
    client.get(f"/share/{link['token']}")
    assert opened["name"] == pool_payload["name"] and "participants" not in opened
    assert client.post(f"/pools/{pool['id']}/share", headers=owner).json()["clicks"] == 2
    assert client.post(f"/pools/{pool['id']}/share", headers=stranger).status_code == 403
    assert client.get("/share/unknown-token").status_code == 404


def test_referral_claim_and_join_tracking(client, auth_headers, pool_payload):
    inviter, _ = auth_headers("Amna", "amna@example.com")
    friend, _ = auth_headers("Bilal", "bilal@example.com")
    code = client.get("/me/referral", headers=inviter).json()["code"]

    assert client.post("/referrals/claim", headers=friend, json={"code": code}).json()["result"] == "recorded"
    assert client.post("/referrals/claim", headers=friend, json={"code": code}).json()["result"] == "already_recorded"
    stats = client.get("/me/referrals", headers=inviter).json()
    assert stats["invited"] == 1 and stats["joined"] == 0

    pool = _create_pool(client, inviter, pool_payload)
    _join(client, friend, pool["id"], 2)
    assert client.get("/me/referrals", headers=inviter).json()["joined"] == 1
    assert client.post("/referrals/claim", headers=inviter, json={"code": code}).json()["result"] == "own_link"


def test_savings_summary_for_a_member(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    member, _ = auth_headers("Sara", "sara@example.com")
    pool = _create_pool(client, owner, {**pool_payload, "goal": 10})
    quote = {"supplierName": "Acme Traders", "moq": 10, "individualUnitPrice": 100,
             "tiers": [{"minQty": 5, "unitPrice": 80}]}
    assert client.post(f"/pools/{pool['id']}/quotes", headers=owner, json=quote).status_code == 200
    _join(client, member, pool["id"], 5)  # 1 + 5 = 6 units: tier 80 applies, MOQ 10 not yet met

    summary = client.get("/me/savings", headers=member).json()
    assert summary["pools"] == 1
    assert summary["potential"] == 100.0  # (100 - 80) x 5 units
    assert summary["realized"] == 0


def test_repeat_and_recurring_orders_copy_the_pool(client, auth_headers, pool_payload):
    owner, _ = auth_headers("Hamza", "hamza@example.com")
    pool = _create_pool(client, owner, pool_payload)

    repeated = client.post(f"/pools/{pool['id']}/repeat", headers=owner, json={"deadlineDate": "2099-06-30"})
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["name"] == pool_payload["name"]
    assert repeated.json()["deadlineDate"] == "2099-06-30"

    order = client.post(f"/pools/{pool['id']}/recurring", headers=owner, json={"intervalDays": 7}).json()
    assert order["active"] is True
    with SessionLocal() as db:
        created = run_recurring_orders(db, today=date.today() + timedelta(days=7))
        db.commit()
    assert created == 1
    assert len(client.get("/pools").json()["items"]) == 3  # original + repeat + recurring copy


def test_digest_marks_emails_sent_only_when_delivery_works(client, auth_headers, pool_payload, monkeypatch):
    owner, owner_user = auth_headers("Hamza", "hamza@example.com")
    _create_pool(client, owner, pool_payload)
    with SessionLocal() as db:
        notify.create_notification(db, owner_user["id"], kind="test", title="Test update", dedupe_key="test:1")
        db.get(User, int(owner_user["id"])).email_verified = True
        db.commit()

    monkeypatch.setenv("ENGAGEMENT_JOB_TOKEN", JOB)
    monkeypatch.setattr(notify, "send_email", lambda *args, **kwargs: False)
    assert client.post("/engagement/run-digest", headers={"X-Job-Token": JOB}).json() == {"sent": 0, "skipped": 1}

    monkeypatch.setattr(notify, "send_email", lambda *args, **kwargs: True)
    assert client.post("/engagement/run-digest", headers={"X-Job-Token": JOB}).json() == {"sent": 1, "skipped": 0}
    with SessionLocal() as db:
        assert db.query(Notification).filter_by(emailed=False).count() == 0


def test_engagement_jobs_need_the_token(client, monkeypatch):
    monkeypatch.delenv("ENGAGEMENT_JOB_TOKEN", raising=False)
    assert client.post("/engagement/run-alerts", headers={"X-Job-Token": JOB}).status_code == 503
    monkeypatch.setenv("ENGAGEMENT_JOB_TOKEN", JOB)
    assert client.post("/engagement/run-digest", headers={"X-Job-Token": "wrong"}).status_code == 403
