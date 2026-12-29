"""The scheduler trigger called by the GitHub Actions workflow."""
from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Header, HTTPException

from ..jobs.runner import drain, schedule_due

router = APIRouter(tags=["Background Tasks"])


@router.post("/internal/jobs/run", include_in_schema=False)
def run_jobs(x_cron_secret: str = Header(default="")):
    secret = os.getenv("CRON_SECRET", "")
    if len(secret) < 24:
        raise HTTPException(404, "Not found")  # off unless a long secret is configured
    if not hmac.compare_digest(x_cron_secret.encode(), secret.encode()):
        raise HTTPException(403, "Not allowed")
    scheduled = schedule_due()
    return {"scheduled": scheduled, **drain()}
