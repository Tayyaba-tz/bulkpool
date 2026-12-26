"""Conversations, messages, read tracking and durable real-time delivery."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from ..core import config
from ..database import get_db
from ..models import Membership, Message, Pool
from ..schemas import ConversationIn, MessageIn
from ..security import authenticate_websocket_token, current_user
from ..services.conversations import (
    create_conversation,
    list_conversations,
    resolve_conversation,
)
from ..services.realtime import conversation_channel, get_hub, pool_channel, publish

router = APIRouter(tags=["Messaging"])


async def _serve_websocket(ws: WebSocket, hub, user_id: int, channels: set[str]) -> None:
    """Register, heartbeat and guarantee cleanup on every exit path."""
    hub.manager.register(ws, user_id, channels)
    try:
        await ws.accept()
        await ws.send_json({"type": "ready", "channels": sorted(channels)})
        while True:
            try:
                await asyncio.wait_for(
                    ws.receive_text(), timeout=config.settings.realtime_heartbeat_seconds
                )
            except asyncio.TimeoutError:
                await hub.manager.ping(ws)
    except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError, OSError):
        pass
    finally:
        hub.manager.unregister(ws)


@router.post("/conversations")
def create_convo(
    data: ConversationIn,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    return create_conversation(db, data, user)


@router.get("/conversations")
def get_conversations(user=Depends(current_user), db: Session = Depends(get_db)):
    return list_conversations(db, user)


@router.get("/conversations/{cid}/messages")
def get_messages(cid: str, user=Depends(current_user), db: Session = Depends(get_db)):
    convo, _ = resolve_conversation(db, cid, user)
    rows = (
        db.query(Message)
        .filter(Message.conversation_id == convo.id)
        .order_by(Message.created_at, Message.id)
        .all()
    )
    return {
        "items": [
            {
                "id": str(m.id),
                "text": m.text,
                "mine": m.sender_id == user.id,
                "createdAt": m.created_at.isoformat(),
            }
            for m in rows
        ]
    }


@router.post("/conversations/{cid}/messages")
async def send_message(
    request: Request,
    cid: str,
    data: MessageIn,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    convo, _ = resolve_conversation(db, cid, user)
    msg = Message(conversation_id=convo.id, sender_id=user.id, text=data.text)
    db.add(msg)
    db.flush()
    publish(
        db,
        conversation_channel(convo.id),
        "message_created",
        {
            "id": str(msg.id),
            "conversationId": str(convo.id),
            "text": msg.text,
            "senderId": user.id,
            "createdAt": msg.created_at.isoformat(),
        },
        actor_id=user.id,
    )
    db.commit()
    msg_id = msg.id
    get_hub(request).broadcaster.wake()
    return {"id": msg_id}


@router.post("/conversations/{cid}/read")
def mark_read(cid: str, user=Depends(current_user), db: Session = Depends(get_db)):
    convo, row = resolve_conversation(db, cid, user)
    row.last_read_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Read position updated", "conversationId": str(convo.id)}


@router.websocket("/ws/conversations/{cid}")
async def websocket_chat(ws: WebSocket, cid: str, token: str):
    hub = get_hub(ws)
    db = next(get_db())
    try:
        user = authenticate_websocket_token(db, token)
        if user is None:
            await ws.close(code=1008)
            return
        convo, _ = resolve_conversation(db, cid, user)
        channels = {conversation_channel(convo.id)}
        user_id = user.id
    except HTTPException:
        await ws.close(code=1008)
        return
    finally:
        db.close()
    await _serve_websocket(ws, hub, user_id, channels)


@router.websocket("/ws/pools/{pool_id}")
async def websocket_pool(ws: WebSocket, pool_id: int, token: str):
    hub = get_hub(ws)
    db = next(get_db())
    try:
        user = authenticate_websocket_token(db, token)
        if user is None:
            await ws.close(code=1008)
            return
        pool = db.get(Pool, pool_id)
        if not pool:
            await ws.close(code=1008)
            return
        is_member = (
            pool.owner_id == user.id
            or db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first() is not None
        )
        if not is_member:
            await ws.close(code=1008)
            return
        channels = {pool_channel(pool_id)}
        user_id = user.id
    finally:
        db.close()
    await _serve_websocket(ws, hub, user_id, channels)
