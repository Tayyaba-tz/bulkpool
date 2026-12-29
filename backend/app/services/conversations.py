"""Conversation lifecycle, frontend-compatible IDs, membership and unread counts.

The frontend constructs logical conversation IDs (`group:<pool>`, `org:<pool>`,
`support`) locally. We persist matching rows with stable unique keys and expose those
same IDs in API responses so live mode uses them seamlessly.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Conversation, ConversationMember, Membership, Message, Pool, User
from ..schemas import ConversationIn


def group_key(pool_id: int) -> str:
    return f"group:{pool_id}"


def org_key(pool_id: int, user_id: int) -> str:
    return f"org:{pool_id}:{user_id}"


def support_key(user_id: int) -> str:
    return f"support:{user_id}"


def _add_members(db: Session, cid: int, user_ids: set[int]) -> None:
    existing = {
        row.user_id
        for row in db.query(ConversationMember).filter(ConversationMember.conversation_id == cid).all()
    }
    for uid in user_ids - existing:
        db.add(ConversationMember(conversation_id=cid, user_id=uid))


def _create_unique(db: Session, **kwargs) -> Conversation:
    convo = Conversation(**kwargs)
    db.add(convo)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.query(Conversation).filter_by(key=kwargs.get("key")).first()
        if existing:
            return existing
        raise
    return convo


def get_or_create_pool_group(db: Session, pool: Pool) -> Conversation:
    key = group_key(pool.id)
    convo = db.query(Conversation).filter_by(key=key).first()
    if not convo:
        convo = _create_unique(
            db,
            kind="group",
            pool_id=pool.id,
            title=f"{pool.name} participants",
            key=key,
            scope_user_id=None,
        )
    member_ids = {
        pool.owner_id,
        *(row.user_id for row in db.query(Membership).filter(Membership.pool_id == pool.id).all()),
    }
    _add_members(db, convo.id, member_ids)
    return convo


def get_or_create_organizer_direct(db: Session, pool: Pool, joiner: User) -> Conversation:
    key = org_key(pool.id, joiner.id)
    convo = db.query(Conversation).filter_by(key=key).first()
    if not convo:
        convo = _create_unique(
            db,
            kind="direct",
            pool_id=pool.id,
            title=f"{pool.owner.name} · {pool.name}",
            key=key,
            scope_user_id=joiner.id,
        )
    _add_members(db, convo.id, {joiner.id, pool.owner_id})
    return convo


def get_or_create_support(db: Session, user: User) -> Conversation:
    key = support_key(user.id)
    convo = db.query(Conversation).filter_by(key=key).first()
    if not convo:
        convo = _create_unique(
            db,
            kind="support",
            pool_id=None,
            title="Support team",
            key=key,
            scope_user_id=user.id,
        )
    _add_members(db, convo.id, {user.id})
    return convo


def ensure_user_conversations(db: Session, user: User) -> None:
    """Create the user's support chat and any pool group chats they belong to."""
    get_or_create_support(db, user)
    member_pool_ids = {
        row.pool_id for row in db.query(Membership).filter(Membership.user_id == user.id).all()
    }
    owned = db.query(Pool).filter(Pool.owner_id == user.id).all() + [
        db.get(Pool, pid) for pid in member_pool_ids
    ]
    for pool in {p.id: p for p in owned if p}.values():
        get_or_create_pool_group(db, pool)
    db.commit()


def require_member(db: Session, cid: int, user_id: int) -> ConversationMember:
    convo = db.get(Conversation, cid)
    if not convo:
        raise HTTPException(404, "Conversation not found")
    row = (
        db.query(ConversationMember)
        .filter_by(conversation_id=cid, user_id=user_id)
        .first()
    )
    if not row:
        raise HTTPException(403, "Not a conversation member")
    return row


def resolve_conversation(db: Session, cid: str, user: User) -> tuple[Conversation, ConversationMember]:
    """Resolve numeric IDs and the frontend's logical IDs, enforcing membership."""
    cid = str(cid)
    convo: Conversation | None = None

    if cid == "support":
        convo = get_or_create_support(db, user)
        db.commit()
    elif cid.startswith("group:"):
        try:
            pool_id = int(cid.split(":", 1)[1])
        except ValueError as exc:
            raise HTTPException(404, "Conversation not found") from exc
        pool = db.get(Pool, pool_id)
        if not pool:
            raise HTTPException(404, "Pool not found")
        is_member = (
            pool.owner_id == user.id
            or db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first() is not None
        )
        if not is_member:
            raise HTTPException(403, "Join the pool to access its group chat")
        convo = get_or_create_pool_group(db, pool)
        db.commit()
    elif cid.startswith("org:"):
        try:
            pool_id = int(cid.split(":", 1)[1])
        except ValueError as exc:
            raise HTTPException(404, "Conversation not found") from exc
        pool = db.get(Pool, pool_id)
        if not pool:
            raise HTTPException(404, "Pool not found")
        if pool.owner_id == user.id:
            convo = (
                db.query(Conversation)
                .filter(Conversation.key.like(f"org:{pool_id}:%"), ConversationMember.user_id == user.id)
                .join(ConversationMember, ConversationMember.conversation_id == Conversation.id)
                .order_by(Conversation.id.desc())
                .first()
            )
        else:
            is_member = (
                db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first() is not None
            )
            if not is_member:
                raise HTTPException(403, "Join the pool to message its organizer")
            convo = get_or_create_organizer_direct(db, pool, user)
            db.commit()
        if not convo:
            raise HTTPException(404, "Conversation not found")
    else:
        try:
            numeric_id = int(cid)
        except ValueError as exc:
            raise HTTPException(404, "Conversation not found") from exc
        convo = db.get(Conversation, numeric_id)

    if not convo:
        raise HTTPException(404, "Conversation not found")
    row = require_member(db, convo.id, user.id)
    return convo, row


def unread_count(db: Session, cid: int, member: ConversationMember) -> int:
    query = db.query(func.count(Message.id)).filter(
        Message.conversation_id == cid,
        Message.sender_id != member.user_id,
    )
    if member.last_read_at is not None:
        query = query.filter(Message.created_at > member.last_read_at)
    return query.scalar() or 0


def conversation_out(db: Session, convo: Conversation, viewer: User, member: ConversationMember) -> dict:
    pool = db.get(Pool, convo.pool_id) if convo.pool_id else None
    last = (
        db.query(Message)
        .filter(Message.conversation_id == convo.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .first()
    )
    common = {
        "unread": unread_count(db, convo.id, member),
        "muted": False,
        "archived": False,
        "lastMessage": last.text if last else "",
    }
    if convo.kind == "group" and pool:
        member_count = (
            db.query(func.count(ConversationMember.id))
            .filter(ConversationMember.conversation_id == convo.id)
            .scalar()
            or 0
        )
        return {
            **common,
            "id": group_key(pool.id),
            "name": f"{pool.name} participants",
            "subtitle": f"{member_count} buyers · product group",
            "initials": (pool.name[:2] or "GP").upper(),
            "role": "group",
            "kind": "group",
            "poolId": str(pool.id),
        }
    if convo.kind == "support":
        return {
            **common,
            "id": "support",
            "name": "Support team",
            "subtitle": "Help with orders and pools",
            "initials": "ST",
            "role": "support",
            "kind": "direct",
            "poolId": None,
        }
    if convo.scope_user_id is not None and pool:
        is_owner = pool.owner_id == viewer.id
        other = pool.owner if not is_owner else db.get(User, convo.scope_user_id)
        return {
            **common,
            "id": str(convo.id) if is_owner else f"org:{pool.id}",
            "name": other.name if other else convo.title,
            "subtitle": f"{'Buyer' if is_owner else 'Organizer'} · {pool.name}",
            "initials": ((other.name if other else convo.title)[:2] or "DM").upper(),
            "role": "buyer" if is_owner else "seller",
            "kind": "direct",
            "poolId": str(pool.id),
        }
    return {
        **common,
        "id": str(convo.id),
        "name": convo.title,
        "subtitle": "Conversation",
        "initials": (convo.title[:2] or "DM").upper(),
        "role": "buyer",
        "kind": "group" if convo.kind == "pool" else "direct",
        "poolId": str(convo.pool_id) if convo.pool_id else None,
    }


def list_conversations(db: Session, user: User) -> dict:
    ensure_user_conversations(db, user)
    rows = (
        db.query(ConversationMember)
        .filter(ConversationMember.user_id == user.id)
        .order_by(ConversationMember.id)
        .all()
    )
    items = []
    for row in rows:
        convo = db.get(Conversation, row.conversation_id)
        if convo:
            items.append(conversation_out(db, convo, user, row))
    return {"items": items}


def create_conversation(db: Session, data: ConversationIn, user: User) -> dict:
    if data.kind not in ("private", "pool", "support"):
        raise HTTPException(400, "Invalid conversation kind")
    if data.kind == "pool":
        if not data.poolId:
            raise HTTPException(400, "poolId is required for pool conversations")
        pool = db.get(Pool, data.poolId)
        if not pool:
            raise HTTPException(404, "Pool not found")
        convo = get_or_create_pool_group(db, pool)
    elif data.kind == "support":
        convo = get_or_create_support(db, user)
    else:
        ids = set(data.participantIds + [user.id])
        for uid in ids:
            target = db.get(User, uid)
            if not target or not target.active:
                raise HTTPException(404, f"User {uid} not found")
        convo = Conversation(kind="private", title=data.title[:180] or "Conversation")
        db.add(convo)
        db.flush()
        _add_members(db, convo.id, ids)
    db.commit()
    return {"id": str(convo.id), "kind": convo.kind, "poolId": convo.pool_id, "title": convo.title}

