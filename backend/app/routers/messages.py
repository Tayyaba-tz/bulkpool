from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Conversation, ConversationMember, Message, User
from ..schemas import ConversationIn, MessageIn
from ..security import current_user, SECRET_KEY, ALGORITHM
import jwt

router=APIRouter(tags=["Messaging"])
connections: dict[int,set[WebSocket]] = {}

def member(db,cid,uid):
    return db.query(ConversationMember).filter_by(conversation_id=cid,user_id=uid).first()

@router.post("/conversations")
def create_conversation(data:ConversationIn,user=Depends(current_user),db:Session=Depends(get_db)):
    if data.kind not in ("private","pool","support"): raise HTTPException(400,"Invalid conversation kind")
    c=Conversation(kind=data.kind,pool_id=data.poolId,title=data.title)
    db.add(c); db.flush()
    ids=set(data.participantIds+[user.id])
    for uid in ids:
        if not db.get(User,uid): raise HTTPException(404,f"User {uid} not found")
        db.add(ConversationMember(conversation_id=c.id,user_id=uid))
    db.commit()
    return {"id":c.id,"kind":c.kind,"poolId":c.pool_id,"title":c.title}

@router.get("/conversations")
def list_conversations(user=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.query(ConversationMember).filter_by(user_id=user.id).all()
    items=[]
    for row in rows:
        c=db.get(Conversation,row.conversation_id)
        last=db.query(Message).filter_by(conversation_id=c.id).order_by(Message.created_at.desc()).first()
        items.append({"id":str(c.id),"name":c.title,"subtitle":"Conversation","initials":c.title[:2].upper(),
                      "role":"member","kind":c.kind,"poolId":c.pool_id,"unread":0,"muted":False,"archived":False,
                      "lastMessage":last.text if last else ""})
    return {"items":items}

@router.get("/conversations/{cid}/messages")
def get_messages(cid:int,user=Depends(current_user),db:Session=Depends(get_db)):
    if not member(db,cid,user.id): raise HTTPException(403,"Not a conversation member")
    rows=db.query(Message).filter_by(conversation_id=cid).order_by(Message.created_at).all()
    return {"items":[{"id":m.id,"text":m.text,"mine":m.sender_id==user.id,"createdAt":m.created_at.isoformat()} for m in rows]}

@router.post("/conversations/{cid}/messages")
async def send_message(cid:int,data:MessageIn,user=Depends(current_user),db:Session=Depends(get_db)):
    if not member(db,cid,user.id): raise HTTPException(403,"Not a conversation member")
    msg=Message(conversation_id=cid,sender_id=user.id,text=data.text)
    db.add(msg); db.commit(); db.refresh(msg)
    payload={"id":msg.id,"text":msg.text,"mine":True,"createdAt":msg.created_at.isoformat()}
    for ws in list(connections.get(cid,set())):
        try: await ws.send_json(payload)
        except Exception: connections[cid].discard(ws)
    return {"id":msg.id}

@router.post("/conversations/{cid}/read")
def mark_read(cid:int,user=Depends(current_user),db:Session=Depends(get_db)):
    row=member(db,cid,user.id)
    if not row: raise HTTPException(403,"Not a conversation member")
    row.last_read_at=datetime.now(timezone.utc); db.commit()
    return {"message":"Read position updated"}

@router.websocket("/ws/conversations/{cid}")
async def websocket_chat(ws:WebSocket,cid:int,token:str):
    try:
        payload=jwt.decode(token,SECRET_KEY,algorithms=[ALGORITHM])
        uid=int(payload["sub"])
    except Exception:
        await ws.close(code=1008); return
    db=next(get_db())
    try:
        if not member(db,cid,uid):
            await ws.close(code=1008); return
    finally:
        db.close()
    await ws.accept(); connections.setdefault(cid,set()).add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        connections[cid].discard(ws)
