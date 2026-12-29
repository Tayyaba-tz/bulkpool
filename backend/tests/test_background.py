"""Job queue, scheduled tasks, notifications and saved alerts."""
import time
from datetime import date, datetime, timedelta, timezone

import pytest

from app.core import config
from app.database import SessionLocal
from app.jobs import queue, runner, tasks
from app.models import AuditLog, Job, Membership, Pool, RealtimeEvent, Upload, User
from app.models_engagement import Notification

pytestmark = pytest.mark.usefixtures("client")  # starts each test with an empty database


def soon(days):
    return (date.today() + timedelta(days=days)).isoformat()


@pytest.fixture()
def outbox(tmp_path):
    before = (config.settings.email_provider, config.settings.local_outbox_dir)
    object.__setattr__(config.settings, "email_provider", "local")
    object.__setattr__(config.settings, "local_outbox_dir", tmp_path)
    yield tmp_path
    object.__setattr__(config.settings, "email_provider", before[0])
    object.__setattr__(config.settings, "local_outbox_dir", before[1])


def mails(outbox):
    return [p.read_text() for p in outbox.glob("*.json")]


def verify(email, summaries=False):
    with SessionLocal() as db:
        user = db.query(User).filter_by(email=email).one()
        user.email_verified = True
        user.settings_email_summaries = summaries
        db.commit()


def make_pool(client, headers, payload, **changes):
    response = client.post("/pools", headers=headers, json={**payload, **changes})
    assert response.status_code == 200, response.text
    return response.json()


def notes(client, headers):
    return client.get("/notifications", headers=headers).json()["items"]


@pytest.fixture()
def people(auth_headers):
    return (auth_headers("Owner One", "owner@example.com")[0],
            auth_headers("Buyer Two", "buyer@example.com")[0])


def test_queue_runs_once_and_dedupes():
    seen = []
    with SessionLocal() as db:
        assert queue.enqueue(db, "t", {"n": 1}, dedupe_key="same")
        assert not queue.enqueue(db, "t", {"n": 2}, dedupe_key="same")
        db.commit()
    handlers = {"t": lambda db, payload: seen.append(payload["n"])}
    assert queue.run_one(handlers) == "done"
    assert queue.run_one(handlers) is None and seen == [1]


def test_failed_job_backs_off_then_gives_up():
    def broken(db, payload):
        raise RuntimeError("secret@example.com")

    with SessionLocal() as db:
        queue.enqueue(db, "t")
        db.commit()
    for attempt in range(1, queue.MAX_ATTEMPTS + 1):
        result = queue.run_one({"t": broken})
        with SessionLocal() as db:
            job = db.query(Job).one()
            assert job.last_error == "RuntimeError"
            if attempt < queue.MAX_ATTEMPTS:
                assert result == "retry" and job.run_at > time.time()
                job.run_at = 0
                db.commit()
            else:
                assert result == "failed" and job.status == "failed"


def test_job_of_a_dead_worker_is_recovered():
    with SessionLocal() as db:
        db.add(Job(kind="t", payload={}, status="running", run_at=0, attempts=1,
                   locked_at=int(time.time()) - queue.STALE_AFTER - 5))
        db.commit()
    assert queue.run_one({"t": lambda db, payload: None}) == "done"


def test_two_claimants_get_different_jobs():
    with SessionLocal() as db:
        queue.enqueue(db, "t")
        queue.enqueue(db, "t")
        db.commit()
    with SessionLocal() as a, SessionLocal() as b:
        first, second = queue.claim(a), queue.claim(b)
        assert first.id != second.id and queue.claim(a) is None


def test_reminders_and_milestones_once(client, people, pool_payload):
    owner, buyer = people
    pool = make_pool(client, owner, pool_payload, deadlineDate=soon(1), goal=50, qty=40)
    client.post(f"/pools/{pool['id']}/join", headers=buyer, json={"quantity": 2})
    for _ in range(2):
        runner.schedule_due()
        with SessionLocal() as db:
            after = tasks.engagement(db, {})
            db.commit()
        if after:
            after()
    kinds = [n["kind"] for n in notes(client, buyer)]
    assert "moq_80" in kinds and "deadline_48h" in kinds and "moq_95" not in kinds
    assert len(kinds) == len(set(kinds))


def test_status_changes_and_completed_order(client, people, pool_payload):
    owner, buyer = people
    pool = make_pool(client, owner, pool_payload, goal=10, qty=4)
    client.post(f"/pools/{pool['id']}/join", headers=buyer, json={"quantity": 6})
    runner.drain()
    assert "met" in [n["kind"] for n in notes(client, buyer)]
    with SessionLocal() as db:
        db.get(Pool, int(pool["id"])).deadline_date = soon(-1)
        db.commit()
        tasks.update_statuses(db, {})
        db.commit()
        assert db.get(Pool, int(pool["id"])).completed_at
    names = [r["type"] for r in client.get(f"/pools/{pool['id']}/timeline").json()["items"]]
    assert "pool.moq_reached" in names and "order.completed" in names


def test_saved_search_reaches_the_bell(client, people, pool_payload):
    owner, buyer = people
    made = client.post("/saved-searches", headers=buyer,
                       json={"name": "Lamps", "keywords": "desk lamp", "minScore": 20})
    assert made.status_code in (200, 201), made.text
    make_pool(client, owner, pool_payload, name="Desk lamp order")
    runner.schedule_due()
    runner.drain()
    assert "alert" in [n["kind"] for n in notes(client, buyer)]


def test_cleanup_keeps_what_matters(client, people):
    old = datetime.now(timezone.utc) - timedelta(days=200)
    with SessionLocal() as db:
        user = db.query(User).first()
        db.add(Upload(id="x" * 32, user_id=user.id, filename="a.txt", size=1,
                      content_type="text/plain", key="staging/x", status="pending", expires_at=1))
        db.add(Notification(user_id=user.id, kind="due", title="t", dedupe_key="old", created_at=old))
        db.add_all([RealtimeEvent(channel="pool:1", event_type="x", payload_json="{}", created_at=old)
                    for _ in range(2)])
        db.commit()
        audits = db.query(AuditLog).count()
        after = tasks.cleanup(db, {})
        db.commit()
        if after:
            after()
        assert db.query(Upload).count() == 0 and db.query(Notification).count() == 0
        assert db.query(RealtimeEvent).count() == 1
        assert db.query(AuditLog).count() == audits and db.query(Membership).count() == 0


def test_cron_endpoint(client, monkeypatch):
    assert client.post("/internal/jobs/run").status_code == 404
    monkeypatch.setenv("CRON_SECRET", "a-long-test-secret-0123456789")
    assert client.post("/internal/jobs/run", headers={"X-Cron-Secret": "no"}).status_code == 403
    headers = {"X-Cron-Secret": "a-long-test-secret-0123456789"}
    first = client.post("/internal/jobs/run", headers=headers).json()
    assert first["scheduled"] >= 4 and first["failed"] == 0
