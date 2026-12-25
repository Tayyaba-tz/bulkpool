import asyncio

import asyncpg
import pytest
from fastapi.testclient import TestClient

from app.activity import record_event, write_audit
from app.config import get_settings
from app.db import clean_dsn, create_pool
from app.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        yield c


def test_health_ok(client):
    response = client.get("/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "up"}
    assert response.headers["x-request-id"]
    assert client.head("/v1/health").status_code == 200


def test_health_reports_database_down(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://x:x@127.0.0.1:1/none")
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as c:
            assert c.get("/v1/health").status_code == 503
    finally:
        get_settings.cache_clear()


def test_cors_allows_only_the_frontend(client):
    ok = client.get("/v1/health", headers={"Origin": "http://localhost:8765"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:8765"
    other = client.get("/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in other.headers


def test_events_and_audit_logs():
    async def scenario():
        pool = await create_pool(get_settings().database_url)
        try:
            async with pool.acquire() as conn:
                tx = conn.transaction()
                await tx.start()
                await record_event(conn, "test.event", properties={"n": 1})
                await write_audit(conn, "test.action", ip="127.0.0.1")
                assert await conn.fetchval(
                    "SELECT properties FROM events WHERE name = 'test.event'"
                ) == {"n": 1}
                with pytest.raises(asyncpg.RaiseError):
                    await conn.execute("DELETE FROM audit_logs")
                await tx.rollback()
        finally:
            await pool.close()

    asyncio.run(scenario())


def test_clean_dsn():
    assert clean_dsn("postgresql://u:p@h/db?sslmode=require&channel_binding=require") == (
        "postgresql://u:p@h/db?sslmode=require"
    )
