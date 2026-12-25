"""Conversations, messages, read tracking and WebSocket broadcast."""
from __future__ import annotations

from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Message, User
from ..schemas import ConversationIn, MessageIn
from ..security import ALGORITHM, SECRET_KEY, current_user
from ..services.conversations import (
    create_conversation,
    list_conversations,
    resolve_conversation,
)

router = APIRouter(tags=["Messaging"])
connections: dict[int, set[WebSocket]] = {}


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
    cid: str,
    data: MessageIn,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    convo, _ = resolve_conversation(db, cid, user)
    msg = Message(conversation_id=convo.id, sender_id=user.id, text=data.text)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    payload = {"id": msg.id, "text": msg.text, "mine": True, "createdAt": msg.created_at.isoformat()}
    for ws in list(connections.get(convo.id, set())):
        try:
            await ws.send_json(payload)
        except Exception:
            connections[convo.id].discard(ws)
    return {"id": msg.id}


@router.post("/conversations/{cid}/read")
def mark_read(cid: str, user=Depends(current_user), db: Session = Depends(get_db)):
    convo, row = resolve_conversation(db, cid, user)
    row.last_read_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Read position updated", "conversationId": str(convo.id)}


@router.websocket("/ws/conversations/{cid}")
async def websocket_chat(ws: WebSocket, cid: str, token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        uid = int(payload["sub"])
    except Exception:
        await ws.close(code=1008)
        return
    db = next(get_db())
    try:
        user = db.get(User, uid)
        if not user or not user.active:
            await ws.close(code=1008)
            return
        convo, _ = resolve_conversation(db, cid, user)
    except HTTPException:
        await ws.close(code=1008)
        return
    finally:
        db.close()
    await ws.accept()
    connections.setdefault(convo.id, set()).add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        connections[convo.id].discard(ws)
