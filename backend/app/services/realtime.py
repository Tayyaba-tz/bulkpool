"""Durable real-time events, WebSocket hub and cross-process broadcaster.

Events are committed in the same DB transaction as the underlying message/pool change.
Each backend process wakes its local hub immediately for local writes and polls the event
log for writes from other processes, so no Redis or extra service is required.
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket
from sqlalchemy.orm import Session

from ..core import config
from ..database import SessionLocal
from ..models import ConversationMember, Membership, Pool, RealtimeEvent


def conversation_channel(cid: int) -> str:
    return f"conversation:{cid}"


def pool_channel(pool_id: int) -> str:
    return f"pool:{pool_id}"


def publish(
    db: Session,
    channel: str,
    event_type: str,
    payload: dict[str, Any],
    actor_id: int | None = None,
) -> RealtimeEvent:
    """Stage an event; caller commits it together with its domain mutation."""
    event = RealtimeEvent(
        channel=channel,
        event_type=event_type,
        payload_json=json.dumps(payload, separators=(",", ":")),
        actor_id=actor_id,
    )
    db.add(event)
    return event


@dataclass(eq=False)  # identity hash so subscribers can live in channel sets
class Subscriber:
    ws: WebSocket
    user_id: int
    channels: set[str] = field(default_factory=set)


class ConnectionManager:
    def __init__(self) -> None:
        self._by_channel: dict[str, set[Subscriber]] = {}
        self._by_ws: dict[WebSocket, Subscriber] = {}

    def register(self, ws: WebSocket, user_id: int, channels: set[str]) -> None:
        sub = Subscriber(ws=ws, user_id=user_id, channels=set(channels))
        self._by_ws[ws] = sub
        for channel in sub.channels:
            self._by_channel.setdefault(channel, set()).add(sub)

    def unregister(self, ws: WebSocket) -> None:
        sub = self._by_ws.pop(ws, None)
        if sub is None:
            return
        for channel in sub.channels:
            bucket = self._by_channel.get(channel)
            if bucket:
                bucket.discard(sub)
                if not bucket:
                    self._by_channel.pop(channel, None)

    async def _send(self, sub: Subscriber, message: dict) -> None:
        try:
            await sub.ws.send_json(message)
        except Exception:
            self.unregister(sub.ws)

    async def broadcast(self, event: RealtimeEvent) -> None:
        subscribers = set(self._by_channel.get(event.channel, set()))
        if not subscribers:
            return
        base = json.loads(event.payload_json)
        for sub in subscribers:
            data = dict(base)
            # Never leak the sender's "mine" flag to other recipients.
            if event.event_type == "message_created":
                data["mine"] = data.get("senderId") == sub.user_id
            await self._send(
                sub,
                {
                    "type": event.event_type,
                    "channel": event.channel,
                    "eventId": event.id,
                    "data": data,
                },
            )

    async def ping(self, ws: WebSocket) -> None:
        sub = self._by_ws.get(ws)
        if sub is not None:
            await self._send(sub, {"type": "ping"})


class EventBroadcaster:
    def __init__(self, manager: ConnectionManager) -> None:
        self.manager = manager
        self._wake = asyncio.Event()
        self._stop = asyncio.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._last_id = 0

    def wake(self) -> None:
        """Safe to call from sync endpoints running in FastAPI's thread pool."""
        if self._loop is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._wake.set)

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._last_id = self._max_event_id()
        self._stop.clear()
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._task is not None:
            await self._task
            self._task = None
        self._loop = None

    @staticmethod
    def _max_event_id() -> int:
        with SessionLocal() as db:
            return db.query(RealtimeEvent.id).order_by(RealtimeEvent.id.desc()).limit(1).scalar() or 0

    @staticmethod
    def _fetch_after(last_id: int) -> list[RealtimeEvent]:
        with SessionLocal() as db:
            return (
                db.query(RealtimeEvent)
                .filter(RealtimeEvent.id > last_id)
                .order_by(RealtimeEvent.id)
                .limit(200)
                .all()
            )

    async def _run(self) -> None:
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(
                    self._wake.wait(), timeout=max(0.1, config.settings.realtime_poll_seconds)
                )
            except asyncio.TimeoutError:
                pass
            self._wake.clear()
            for event in self._fetch_after(self._last_id):
                self._last_id = event.id
                await self.manager.broadcast(event)


class EventHub:
    """Per-application hub, avoiding shared asyncio primitives across workers/tests."""

    def __init__(self) -> None:
        self.manager = ConnectionManager()
        self.broadcaster = EventBroadcaster(self.manager)


def get_hub(request) -> EventHub:
    hub = getattr(request.app.state, "event_hub", None)
    if hub is None:
        hub = EventHub()
        request.app.state.event_hub = hub
    return hub


def authorized_channels(db: Session, user_id: int) -> set[str]:
    channels = {
        conversation_channel(row.conversation_id)
        for row in db.query(ConversationMember).filter(ConversationMember.user_id == user_id).all()
    }
    pool_ids = {
        row.pool_id for row in db.query(Membership).filter(Membership.user_id == user_id).all()
    }
    pool_ids.update(
        row.id for row in db.query(Pool.id).filter(Pool.owner_id == user_id).all()
    )
    channels.update(pool_channel(pid) for pid in pool_ids)
    return channels


def authorized_events(
    db: Session,
    user_id: int,
    after: int,
    channel: str | None,
    limit: int,
) -> dict:
    allowed = authorized_channels(db, user_id)
    if channel and channel not in allowed:
        return {"items": [], "latestId": after}
    channels = {channel} if channel else allowed
    if not channels:
        return {"items": [], "latestId": after}
    rows = (
        db.query(RealtimeEvent)
        .filter(RealtimeEvent.id > after, RealtimeEvent.channel.in_(channels))
        .order_by(RealtimeEvent.id)
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "channel": r.channel,
                "type": r.event_type,
                "data": json.loads(r.payload_json),
                "createdAt": r.created_at.isoformat(),
            }
            for r in rows
        ],
        "latestId": rows[-1].id if rows else after,
    }
