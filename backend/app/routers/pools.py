"""Pools, memberships, orders and reference attachments."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.upload import remove_stored, stored_path
from ..database import get_db
from ..models import Conversation, ConversationMember, Membership, Pool, PoolAttachment
from ..schemas import JoinIn
from ..security import current_user
from ..services.conversations import (
    get_or_create_organizer_direct,
    get_or_create_pool_group,
    group_key,
)
from ..services.pools import (
    apply_pool_data,
    handle_pool_files,
    parse_pool_request,
    pool_out,
    pool_status,
    replace_attachments,
    sync_tiers,
)
from ..services.realtime import get_hub, pool_channel, publish
from ..services.uploads import consume_uploads

from ..security import optional_user

router = APIRouter(tags=["Pools and Orders"])
_pool_locks_guard = threading.Lock()
_pool_locks: dict[int, threading.RLock] = {}


def _pool_lock(pool_id: int) -> threading.RLock:
    with _pool_locks_guard:
        return _pool_locks.setdefault(int(pool_id), threading.RLock())


@contextmanager
def locked_pool(db: Session, pool_id: int):
    """Serialize demand changes per pool (row lock on RDBMS, process lock on SQLite)."""
    with _pool_lock(pool_id):
        query = db.query(Pool).filter(Pool.id == pool_id)
        if db.get_bind().dialect.name != "sqlite":
            query = query.with_for_update()
        pool = query.first()
        if not pool:
            raise HTTPException(404, "Pool not found")
        yield pool


def _require_pool(db: Session, pool_id: int) -> Pool:
    pool = db.get(Pool, pool_id)
    if not pool:
        raise HTTPException(404, "Pool not found")
    return pool


def _pool_event(db: Session, pool: Pool, event_type: str, actor_id: int) -> None:
    db.flush()  # SessionLocal uses autoflush=False; ensure pending membership writes are visible.
    total = (
        db.query(func.coalesce(func.sum(Membership.quantity), 0))
        .filter(Membership.pool_id == pool.id)
        .scalar()
        or 0
    )
    members = db.query(func.count(Membership.id)).filter(Membership.pool_id == pool.id).scalar() or 0
    publish(
        db,
        pool_channel(pool.id),
        event_type,
        {
            "poolId": str(pool.id),
            "qty": total,
            "goal": pool.goal,
            "status": pool_status(pool, total),
            "members": members,
            "actorId": actor_id,
        },
        actor_id=actor_id,
    )


def _commit_or_cleanup(db: Session, pool_id: int, storage_names: list[str]) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        remove_stored(pool_id, storage_names)
        raise


def _visible(data: dict, viewer) -> dict:
    """Participant names are only shown to signed-in users."""
    if viewer is None:
        data["participants"] = [{**m, "name": "Member"} for m in data["participants"]]
    return data


@router.get("/pools")
def list_pools(
    search: str | None = None,
    city: str | None = None,
    limit: int = 500,
    offset: int = 0,
    db: Session = Depends(get_db),
    viewer=Depends(optional_user),
):
    query = db.query(Pool)
    if search:
        query = query.filter(Pool.name.ilike(f"%{search}%"))
    if city:
        query = query.filter(Pool.city.ilike(f"%{city}%"))
    rows = query.order_by(Pool.created_at.desc()).offset(max(offset, 0)).limit(min(max(limit, 1), 500)).all()
    return {"items": [_visible(pool_out(p, db), viewer) for p in rows]}


@router.post("/pools", status_code=200)
async def create_pool(
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    data, files = await parse_pool_request(request)
    pool = Pool(owner_id=user.id)
    apply_pool_data(pool, data)
    db.add(pool)
    db.flush()

    metadata, thumb = await handle_pool_files(pool.id, files)
    upload_meta, upload_thumb = consume_uploads(db, user, pool.id, data.uploadIds)
    metadata += upload_meta
    thumb = thumb or upload_thumb
    sync_tiers(db, pool, data.tiers)
    replace_attachments(db, pool, metadata)
    pool.thumb = thumb
    # Frontend passes the organizer's requested quantity; default 1 for legacy JSON clients.
    db.add(Membership(pool_id=pool.id, user_id=user.id, quantity=data.qty, note="", consent=True))
    get_or_create_pool_group(db, pool)
    _pool_event(db, pool, "pool_created", user.id)
    _commit_or_cleanup(db, pool.id, [m["storage_name"] for m in metadata])
    get_hub(request).broadcaster.wake()
    db.refresh(pool)
    return pool_out(pool, db)


@router.get("/pools/{pool_id}")
def get_pool(pool_id: int, db: Session = Depends(get_db), viewer=Depends(optional_user)):
    return _visible(pool_out(_require_pool(db, pool_id), db), viewer)


@router.patch("/pools/{pool_id}")
async def edit_pool(
    pool_id: int,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    pool = _require_pool(db, pool_id)
    if pool.owner_id != user.id:
        raise HTTPException(403, "Only the pool owner can edit it")

    data, files = await parse_pool_request(request)
    apply_pool_data(pool, data)
    sync_tiers(db, pool, data.tiers)
    mine = db.query(Membership).filter_by(pool_id=pool.id, user_id=user.id).first()
    if mine and "qty" in data.model_fields_set:
        mine.quantity = data.qty
        db.flush()
    metadata, upload_thumb = consume_uploads(db, user, pool.id, data.uploadIds)
    if files:
        direct_meta, direct_thumb = await handle_pool_files(pool.id, files)
        metadata += direct_meta
        upload_thumb = direct_thumb or upload_thumb
    if metadata:
        replace_attachments(db, pool, metadata)
        pool.thumb = upload_thumb
    _pool_event(db, pool, "pool_updated", user.id)
    _commit_or_cleanup(db, pool.id, [m["storage_name"] for m in metadata])
    get_hub(request).broadcaster.wake()
    db.refresh(pool)
    return pool_out(pool, db)


@router.get("/pools/{pool_id}/attachments/{attachment_id}")
def download_attachment(
    pool_id: int,
    attachment_id: int,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    pool = _require_pool(db, pool_id)
    is_member = (
        db.query(Membership)
        .filter_by(pool_id=pool_id, user_id=user.id)
        .first()
        is not None
    )
    if pool.owner_id != user.id and not is_member:
        raise HTTPException(403, "Only pool members can download its attachments")
    attachment = (
        db.query(PoolAttachment)
        .filter_by(id=attachment_id, pool_id=pool_id)
        .first()
    )
    if not attachment:
        raise HTTPException(404, "Attachment not found")
    path = stored_path(pool_id, attachment.storage_name)
    if not path.is_file():
        raise HTTPException(404, "Attachment file is missing")
    return FileResponse(
        path=path,
        media_type=attachment.content_type,
        filename=attachment.filename,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.post("/pools/{pool_id}/join")
def join_pool(
    pool_id: int,
    data: JoinIn,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    with locked_pool(db, pool_id) as pool:
        total = (
            db.query(func.coalesce(func.sum(Membership.quantity), 0))
            .filter(Membership.pool_id == pool_id)
            .scalar()
        )
        membership = db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first()
        closed = total >= pool.goal and (membership is None or data.quantity < membership.quantity)
        if closed or date.fromisoformat(pool.deadline_date) < date.today():
            raise HTTPException(409, "This pool is no longer accepting members")
        if membership:
            membership.quantity = data.quantity
            membership.note = data.note
            if data.consent is not None:
                membership.consent = data.consent
        else:
            db.add(
                Membership(
                    pool_id=pool_id,
                    user_id=user.id,
                    quantity=data.quantity,
                    note=data.note,
                    consent=bool(data.consent),
                )
            )
            if pool.owner_id != user.id:
                get_or_create_organizer_direct(db, pool, user)
        get_or_create_pool_group(db, pool)
        _pool_event(db, pool, "pool_updated", user.id)
        db.commit()
    get_hub(request).broadcaster.wake()
    return pool_out(pool, db)


@router.delete("/pools/{pool_id}/membership")
def leave_pool(
    pool_id: int,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    with locked_pool(db, pool_id) as pool:
        total = (
            db.query(func.coalesce(func.sum(Membership.quantity), 0))
            .filter(Membership.pool_id == pool_id)
            .scalar()
        )
        if total >= pool.goal:
            raise HTTPException(409, "You cannot leave after the pool reaches MOQ")
        membership = db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first()
        if not membership:
            raise HTTPException(404, "You are not a member of this pool")
        db.delete(membership)
        # Leaving a pool must also revoke access to its group chat.
        group = db.query(Conversation).filter_by(key=group_key(pool.id)).first()
        if group:
            db.query(ConversationMember).filter_by(
                conversation_id=group.id, user_id=user.id
            ).delete(synchronize_session=False)
        _pool_event(db, pool, "pool_updated", user.id)
        db.commit()
    get_hub(request).broadcaster.wake()
    return {"message": "You left the pool"}


@router.get("/orders")
def orders(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Membership)
        .filter_by(user_id=user.id)
        .order_by(Membership.joined_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "poolId": str(m.pool_id),
                "quantity": m.quantity,
                "ref": f"BP-{m.pool_id}-{m.id}",
                "note": m.note,
                "joinedAt": int(m.joined_at.timestamp() * 1000),
            }
            for m in rows
        ]
    }
