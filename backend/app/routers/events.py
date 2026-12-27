"""REST polling fallback for real-time events (WebSocket-compatible contract)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..security import current_user
from ..services.realtime import authorized_events

router = APIRouter(tags=["Real-Time Events"])


@router.get("/events")
def get_events(
    after: int = Query(default=0, ge=0),
    channel: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    return authorized_events(db, user.id, after, channel, limit)
