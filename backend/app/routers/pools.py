"""Pools, memberships, orders and reference attachments."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.storage import signed_path, storage
from ..core.upload import safe_filename
from ..database import get_db
from ..models import Conversation, ConversationMember, Membership, Pool, PoolAttachment
from ..schemas import JoinIn
from ..security import current_user, optional_user
from ..jobs.queue import enqueue
from ..services.activity import record_event, record_moq_if_reached, write_audit
from ..services.conversations import (
    get_or_create_organizer_direct,
    get_or_create_pool_group,
    group_key,
)
from ..services.pools import (
    apply_pool_data,
    parse_pool_request,
    pool_out,
    read_files,
<<<<<<< HEAD
=======
    pool_status,
>>>>>>> merge-backend
    sync_tiers,
)
from ..services.realtime import get_hub, pool_channel, publish

from ..services.uploads import attach_files, delete_objects, object_key, set_thumbnail, user_lock
from .uploads import public_url

from ..services.uploads import attach_files, delete_objects, object_key, set_thumbnail, user_lock
from .uploads import public_url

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


<<<<<<< HEAD
=======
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


>>>>>>> merge-backend
def _commit_files(db: Session, written: list[str], obsolete: list[str]) -> None:
    """New files are removed if the commit fails; replaced ones only after it succeeds."""
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_objects(written)
        raise
    delete_objects(obsolete)


async def _incoming(request: Request):
    data, files = await parse_pool_request(request)
    direct = await read_files(files, settings.max_upload_mb * 1024 * 1024, settings.max_upload_files)
    return data, direct


@router.get("/pools")
def list_pools(
    search: str | None = None,
    city: str | None = None,
    category: str | None = None,
    status: str | None = None,
    sort: str = "newest",
    viewer=Depends(optional_user),
    db: Session = Depends(get_db),
):
    query = db.query(Pool).filter(Pool.hidden.is_(False))
    if search:
        query = query.filter(Pool.name.ilike(f"%{search}%"))
    if city:
        query = query.filter(Pool.city.ilike(f"%{city}%"))
    if category:
        query = query.filter(Pool.category == category)
    items = [pool_out(p, db, viewer.id if viewer else None)
             for p in query.order_by(Pool.created_at.desc()).all()]
    if status:
        items = [i for i in items if i["status"] == status]
    if sort == "deadline":
        items.sort(key=lambda i: i["deadlineDate"])
    elif sort == "progress":
        items.sort(key=lambda i: i["qty"] / i["goal"], reverse=True)
    return {"items": items}


def _create(db: Session, user, data, direct) -> dict:
    with user_lock(db, user.id):
        pool = Pool(owner_id=user.id)
        apply_pool_data(pool, data)
        db.add(pool)
        db.flush()
        written, obsolete = attach_files(db, user, pool, data.uploadIds, direct)
        sync_tiers(db, pool, data.tiers)
        # Frontend passes the organizer's requested quantity; default 1 for legacy JSON clients.
        db.add(Membership(pool_id=pool.id, user_id=user.id, quantity=data.qty, note="", consent=True))
        get_or_create_pool_group(db, pool)
        record_event(db, "pool.created", user_id=user.id, pool_id=pool.id)
        write_audit(db, "pool.created", actor_id=user.id, entity_type="pool", entity_id=pool.id)
        record_moq_if_reached(db, pool)
        _pool_event(db, pool, "pool_created", user.id)
        enqueue(db, "match_alerts", {"pool_id": pool.id})
        enqueue(db, "update_statuses", {"pool_id": pool.id})
        _commit_files(db, written, obsolete)
    db.refresh(pool)
    return pool_out(pool, db, user.id)


<<<<<<< HEAD
def _create(db: Session, user, data, direct) -> dict:
    with user_lock(db, user.id):
        pool = Pool(owner_id=user.id)
        apply_pool_data(pool, data)
        db.add(pool)
        db.flush()
        written, obsolete = attach_files(db, user, pool, data.uploadIds, direct)
        sync_tiers(db, pool, data.tiers)
        # Frontend passes the organizer's requested quantity; default 1 for legacy JSON clients.
        db.add(Membership(pool_id=pool.id, user_id=user.id, quantity=data.qty, note="", consent=True))
        get_or_create_pool_group(db, pool)
        record_event(db, "pool.created", user_id=user.id, pool_id=pool.id)
        write_audit(db, "pool.created", actor_id=user.id, entity_type="pool", entity_id=pool.id)
        record_moq_if_reached(db, pool)
        _commit_files(db, written, obsolete)
    db.refresh(pool)
    return pool_out(pool, db)
=======
@router.post("/pools", status_code=200)
async def create_pool(request: Request, user=Depends(current_user), db: Session = Depends(get_db)):
    data, direct = await _incoming(request)
    result = await run_in_threadpool(_create, db, user, data, direct)
    get_hub(request).broadcaster.wake()
    return result
>>>>>>> merge-backend


@router.post("/pools", status_code=200)
async def create_pool(request: Request, user=Depends(current_user), db: Session = Depends(get_db)):
    data, direct = await _incoming(request)
    return await run_in_threadpool(_create, db, user, data, direct)


@router.get("/pools/{pool_id}")
def get_pool(pool_id: int, viewer=Depends(optional_user), db: Session = Depends(get_db)):
    pool = _require_pool(db, pool_id)
    if pool.hidden:
        raise HTTPException(404, "Pool not found")
    return pool_out(pool, db, viewer.id if viewer else None)


def _edit(db: Session, user, pool_id: int, data, direct) -> dict:
    with user_lock(db, user.id):
        pool = _require_pool(db, pool_id)
        apply_pool_data(pool, data)
        sync_tiers(db, pool, data.tiers)
        written, obsolete = attach_files(db, user, pool, data.uploadIds, direct)
        write_audit(db, "pool.edited", actor_id=user.id, entity_type="pool", entity_id=pool.id)
        record_moq_if_reached(db, pool)
        _pool_event(db, pool, "pool_updated", user.id)
        enqueue(db, "update_statuses", {"pool_id": pool.id})
        _commit_files(db, written, obsolete)
    db.refresh(pool)
    return pool_out(pool, db, user.id)


def _require_owner(db: Session, pool_id: int, user) -> Pool:
    pool = _require_pool(db, pool_id)
    if pool.owner_id != user.id:
        raise HTTPException(403, "Only the pool owner can edit it")
    return pool


<<<<<<< HEAD
def _edit(db: Session, user, pool_id: int, data, direct) -> dict:
    with user_lock(db, user.id):
        pool = _require_pool(db, pool_id)
        apply_pool_data(pool, data)
        sync_tiers(db, pool, data.tiers)
        written, obsolete = attach_files(db, user, pool, data.uploadIds, direct)
        write_audit(db, "pool.edited", actor_id=user.id, entity_type="pool", entity_id=pool.id)
        record_moq_if_reached(db, pool)
        _commit_files(db, written, obsolete)
    db.refresh(pool)
    return pool_out(pool, db)


def _require_owner(db: Session, pool_id: int, user) -> Pool:
    pool = _require_pool(db, pool_id)
    if pool.owner_id != user.id:
        raise HTTPException(403, "Only the pool owner can edit it")
    return pool


=======
>>>>>>> merge-backend
@router.patch("/pools/{pool_id}")
async def edit_pool(pool_id: int, request: Request, user=Depends(current_user),
                    db: Session = Depends(get_db)):
    _require_owner(db, pool_id, user)
    data, direct = await _incoming(request)
<<<<<<< HEAD
    return await run_in_threadpool(_edit, db, user, pool_id, data, direct)
=======
    result = await run_in_threadpool(_edit, db, user, pool_id, data, direct)
    get_hub(request).broadcaster.wake()
    return result
>>>>>>> merge-backend


def _member_attachment(db: Session, pool_id: int, attachment_id: int, user) -> PoolAttachment:
    pool = _require_pool(db, pool_id)
    is_member = db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first() is not None
    if pool.owner_id != user.id and not is_member:
        raise HTTPException(403, "Only pool members can download its attachments")
    attachment = db.query(PoolAttachment).filter_by(id=attachment_id, pool_id=pool_id).first()
    if not attachment:
        raise HTTPException(404, "Attachment not found")
    return attachment


@router.get("/pools/{pool_id}/attachments/{attachment_id}")
def download_attachment(pool_id: int, attachment_id: int, user=Depends(current_user),
                        db: Session = Depends(get_db)):
    attachment = _member_attachment(db, pool_id, attachment_id, user)
    data = storage.get(object_key(attachment))
    if data is None:
        raise HTTPException(404, "Attachment file is missing")
    name = quote(safe_filename(attachment.filename))
    return Response(data, media_type=attachment.content_type, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{name}",
        "X-Content-Type-Options": "nosniff"})


@router.get("/pools/{pool_id}/attachments/{attachment_id}/link")
def attachment_link(pool_id: int, attachment_id: int, request: Request,
                    user=Depends(current_user), db: Session = Depends(get_db)):
    """A short-lived link the browser can open without a bearer token."""
    attachment = _member_attachment(db, pool_id, attachment_id, user)
    if storage.is_s3:
        url = storage.presign_get(object_key(attachment), attachment.filename,
                                  attachment.content_type)
    else:
        url = public_url(request, signed_path("GET", f"/files/{attachment.id}"))
    return {"url": url, "expiresIn": settings.signed_url_seconds}


@router.delete("/pools/{pool_id}/attachments/{attachment_id}")
def delete_attachment(pool_id: int, attachment_id: int, user=Depends(current_user),
                      db: Session = Depends(get_db)):
    with user_lock(db, user.id):
        pool = _require_owner(db, pool_id, user)
        attachment = db.query(PoolAttachment).filter_by(id=attachment_id, pool_id=pool_id).first()
        if not attachment:
            raise HTTPException(404, "Attachment not found")
        key = object_key(attachment)
        db.delete(attachment)
        db.flush()
        set_thumbnail(pool, db.query(PoolAttachment).filter_by(pool_id=pool_id)
                      .order_by(PoolAttachment.id).all())
        write_audit(db, "file.removed", actor_id=user.id, entity_type="pool", entity_id=pool_id)
        db.commit()
    delete_objects([key])
<<<<<<< HEAD
    return pool_out(pool, db)


@router.post("/pools/{pool_id}/join")
def join_pool(pool_id: int, data: JoinIn, user=Depends(current_user), db: Session = Depends(get_db)):
=======
    return pool_out(pool, db, user.id)


@router.post("/pools/{pool_id}/join")
def join_pool(
    pool_id: int,
    data: JoinIn,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
>>>>>>> merge-backend
    with locked_pool(db, pool_id) as pool:
        total = (
            db.query(func.coalesce(func.sum(Membership.quantity), 0))
            .filter(Membership.pool_id == pool_id)
            .scalar()
        )
        if total >= pool.goal or date.fromisoformat(pool.deadline_date) < date.today():
            raise HTTPException(409, "This pool is no longer accepting members")
        membership = db.query(Membership).filter_by(pool_id=pool_id, user_id=user.id).first()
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
        record_event(db, "pool.joined", user_id=user.id, pool_id=pool.id, quantity=data.quantity)
        write_audit(db, "pool.joined", actor_id=user.id, entity_type="pool", entity_id=pool.id,
                    quantity=data.quantity)
        record_moq_if_reached(db, pool)
        _pool_event(db, pool, "pool_updated", user.id)
        enqueue(db, "update_statuses", {"pool_id": pool.id})
        db.commit()
    get_hub(request).broadcaster.wake()
    return pool_out(pool, db, user.id)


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
        record_event(db, "pool.left", user_id=user.id, pool_id=pool_id)
        write_audit(db, "pool.left", actor_id=user.id, entity_type="pool", entity_id=pool_id)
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
