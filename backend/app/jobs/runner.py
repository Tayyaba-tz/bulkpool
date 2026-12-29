"""Schedules periodic work and drains the queue.

Three ways to run it (any mix is safe, because scheduled jobs are deduplicated):
  * BACKGROUND_WORKER=true: a thread inside the API process
  * python -m app.worker: a separate process
  * POST /internal/jobs/run: called by the GitHub Actions schedule
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

import structlog

from ..core import config
from ..database import SessionLocal, engine
from .queue import CHANNEL, enqueue, run_one
from .tasks import HANDLERS

SUMMARY_HOUR_UTC = 3  # 08:00 in Pakistan
log = structlog.get_logger()


def schedule_due(now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    hour, day = now.strftime("%Y-%m-%dT%H"), now.strftime("%Y-%m-%d")
    due = [("update_statuses", hour), ("engagement", now.strftime("%Y-%m-%dT%H:") + str(now.minute // 15)), ("match_alerts", hour),
           ("cleanup", day)]
    if now.hour >= SUMMARY_HOUR_UTC:
        due.append(("email_summaries", day))
    with SessionLocal() as db:
        added = sum(enqueue(db, kind, dedupe_key=f"{kind}:{bucket}") for kind, bucket in due)
        db.commit()
    return added


def drain(budget_seconds: float = 25) -> dict:
    counts = {"done": 0, "retry": 0, "failed": 0}
    end = time.monotonic() + budget_seconds
    while time.monotonic() < end:
        result = run_one(HANDLERS)
        if result is None:
            break
        counts[result] += 1
    return counts


def _listener():
    """A LISTEN connection, or None (SQLite, or a transaction pooler): then we just poll."""
    if engine.dialect.name != "postgresql":
        return None
    try:
        import psycopg

        dsn = config.settings.database_url.replace("+psycopg", "")
        conn = psycopg.connect(dsn, autocommit=True, connect_timeout=5)
        conn.execute(f"LISTEN {CHANNEL}")
        return conn
    except Exception:
        log.warning("jobs.listen_unavailable")
        return None


def run_forever(stop: threading.Event, poll_seconds: float = 30) -> None:
    conn = _listener()
    while not stop.is_set():
        try:
            schedule_due()
            drain()
        except Exception:
            log.exception("jobs.loop_failed")
        if conn is None:
            stop.wait(min(poll_seconds, 5))
            continue
        try:
            waited = 0.0
            while waited < poll_seconds and not stop.is_set():
                if any(True for _ in conn.notifies(timeout=1.0, stop_after=1)):
                    break
                waited += 1.0
        except Exception:
            log.warning("jobs.listen_lost")
            conn.close()
            conn = None
    if conn is not None:
        conn.close()
