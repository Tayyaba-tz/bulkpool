"""Isolated test database and app fixtures.

Environment variables are set here before any application module is imported so
tests never touch the developer's real SQLite database or production secrets.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="bulkpool_test_"))
# SQLite by default. TEST_DATABASE_URL may name an EMPTY, disposable PostgreSQL database.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", f"sqlite:///{(_TEST_DB_DIR / 'test.db').as_posix()}"
)
os.environ["UPLOAD_DIR"] = str(_TEST_DB_DIR / "uploads")
os.environ["SECRET_KEY"] = "test-only-secret-key-at-least-32-characters-long-0123456789"
os.environ["ACCESS_TOKEN_MINUTES"] = "60"
os.environ["EMAIL_PROVIDER"] = "none"
os.environ["WHATSAPP_ACCESS_TOKEN"] = ""
os.environ["WHATSAPP_PHONE_NUMBER_ID"] = ""
# Never inherit the developer's live scheduler settings: a real .env otherwise
# starts the background worker and cron endpoint inside the test app.
os.environ["BACKGROUND_WORKER"] = "false"
os.environ["CRON_SECRET"] = ""
# Generous defaults so unrelated test suites aren't tripped by auth rate limits;
# Phase 4 tests override settings explicitly with strict limits.
os.environ["SIGNUP_MAX_PER_IP_PER_HOUR"] = "10000"
os.environ["LOGIN_MAX_PER_IP_PER_MINUTE"] = "10000"
os.environ["LOGIN_MAX_PER_EMAIL_PER_MINUTE"] = "10000"
os.environ["LOGIN_MAX_FAILURES"] = "10000"
os.environ["OTP_REQUEST_MAX_PER_EMAIL_PER_HOUR"] = "10000"
os.environ["OTP_REQUEST_MAX_PER_IP_PER_HOUR"] = "10000"
os.environ["OTP_VERIFY_MAX_PER_EMAIL_PER_15M"] = "10000"
os.environ["RESET_MAX_PER_EMAIL_PER_HOUR"] = "10000"
os.environ["RESET_MAX_PER_IP_PER_HOUR"] = "10000"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated_schema():
    """Validate the real Alembic migration chain before running any tests."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(cfg, "head")
    yield
    engine.dispose()


@pytest.fixture()
def client():
    with engine.begin() as conn:
        postgres = engine.dialect.name == "postgresql"
        if postgres:  # the append-only trigger would block test cleanup
            conn.exec_driver_sql("ALTER TABLE audit_logs DISABLE TRIGGER USER")
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())
        if postgres:
            conn.exec_driver_sql("ALTER TABLE audit_logs ENABLE TRIGGER USER")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def auth_headers(client):
    def register(name: str, email: str, password: str = "StrongPass123!") -> dict[str, str]:
        res = client.post("/auth/signup", json={"name": name, "email": email, "password": password})
        assert res.status_code == 200, res.text
        return {"Authorization": f"Bearer {res.json()['token']}"}, res.json()["user"]

    return register


@pytest.fixture()
def pool_payload():
    return {
        "name": "Mechanical Keyboards",
        "subtitle": "Keychron K8 Pro",
        "description": "Wireless 75% mechanical keyboards",
        "cat": "Electronics",
        "goal": 100,
        "deadlineDate": "2099-12-31",
        "locationLabel": "Gulshan-e-Iqbal, Karachi",
        "city": "Karachi",
        "lat": 24.9215,
        "lng": 67.0932,
    }
