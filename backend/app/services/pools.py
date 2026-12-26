"""Pool business logic, serialization and request parsing."""
from __future__ import annotations

import json
from datetime import date

from fastapi import HTTPException, Request
from starlette.datastructures import UploadFile
from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy import event
from sqlalchemy.orm import Session

from ..core.upload import remove_stored, validate_and_store
from ..models import Membership, Pool, PoolAttachment, PoolTier
from ..schemas import PoolDataIn


def pool_status(pool: Pool, total: int) -> str:
    if date.fromisoformat(pool.deadline_date) < date.today() and total < pool.goal:
        return "Expired"
    if total >= pool.goal:
        return "MOQ Reached"
    if total >= pool.goal * 0.8:
        return "Almost There"
    return "Gathering"


def pool_out(pool: Pool, db: Session) -> dict:
    total = (
        db.query(func.coalesce(func.sum(Membership.quantity), 0))
        .filter(Membership.pool_id == pool.id)
        .scalar()
    )
    members = db.query(Membership).filter(Membership.pool_id == pool.id).all()
    tiers = db.query(PoolTier).filter(PoolTier.pool_id == pool.id).order_by(PoolTier.min_qty).all()
    attachments = (
        db.query(PoolAttachment).filter(PoolAttachment.pool_id == pool.id).order_by(PoolAttachment.id).all()
    )
    return {
        "id": str(pool.id),
        "name": pool.name,
        "subtitle": pool.subtitle,
        "description": pool.description,
        "cat": pool.category,
        "qty": total,
        "goal": pool.goal,
        "tiers": [{"minQty": t.min_qty, "unitPrice": t.unit_price} for t in tiers],
        "locationLabel": pool.location_label,
        "city": pool.city,
        "lat": pool.lat,
        "lng": pool.lng,
        "deadlineDate": pool.deadline_date,
        "createdAt": int(pool.created_at.timestamp() * 1000),
        "owner": pool.owner.name if pool.owner else "",
        "ownerId": str(pool.owner_id),
        "members": len(members),
        "participants": [
            {"name": m.user.name if m.user else "Member", "qty": m.quantity} for m in members
        ],
        "link": pool.link,
        "moqRange": pool.moq_range,
        "tracking": pool.tracking,
        "attachments": [
            {"id": a.id, "name": a.filename, "size": a.size, "type": a.content_type}
            for a in attachments
        ],
        "thumb": pool.thumb,
        "status": pool_status(pool, total),
    }


def sync_tiers(db: Session, pool: Pool, tiers: list) -> None:
    db.query(PoolTier).filter(PoolTier.pool_id == pool.id).delete(synchronize_session=False)
    for tier in tiers:
        db.add(PoolTier(pool_id=pool.id, min_qty=tier.minQty, unit_price=tier.unitPrice))


def replace_attachments(db: Session, pool: Pool, metadata: list[dict]) -> None:
    existing = db.query(PoolAttachment).filter(PoolAttachment.pool_id == pool.id).all()
    old_names = [row.storage_name for row in existing]
    for row in existing:
        db.delete(row)
    db.flush()
    pool_id = pool.id
    # Delete old files only once the new records are safely committed.
    event.listen(db, "after_commit", lambda _s: remove_stored(pool_id, old_names), once=True)
    for item in metadata:
        db.add(
            PoolAttachment(
                pool_id=pool.id,
                filename=item["filename"],
                size=item["size"],
                content_type=item["content_type"],
                storage_name=item["storage_name"],
            )
        )


def apply_pool_data(pool: Pool, data: PoolDataIn) -> None:
    pool.name = data.name
    pool.subtitle = data.subtitle
    pool.description = data.description
    pool.category = data.cat
    pool.goal = data.goal
    pool.deadline_date = data.deadlineDate.isoformat()
    pool.location_label = data.locationLabel
    pool.city = data.city
    pool.lat = data.lat
    pool.lng = data.lng
    pool.link = data.link
    pool.moq_range = data.moqRange
    pool.tracking = data.tracking


async def parse_pool_request(request: Request) -> tuple[PoolDataIn, list[UploadFile]]:
    """Accept the frontend's multipart `data`+`files` format and plain JSON."""
    content_type = (request.headers.get("content-type") or "").lower()
    if content_type.startswith("multipart/form-data"):
        try:
            form = await request.form()
        except Exception as exc:
            raise HTTPException(422, "Invalid multipart request.") from exc
        raw_data = form.get("data")
        if not isinstance(raw_data, str):
            raise HTTPException(422, "Missing 'data' JSON field in multipart request.")
        try:
            parsed = PoolDataIn.model_validate_json(raw_data)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors()[0]["msg"]) from exc
        files = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
        if len(files) != len([f for f in form.getlist("files")]):
            raise HTTPException(422, "'files' must contain uploaded files.")
        return parsed, files

    if content_type.startswith("application/json"):
        try:
            raw = await request.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise HTTPException(422, "Invalid JSON body.") from exc
        try:
            return PoolDataIn.model_validate(raw), []
        except ValidationError as exc:
            raise HTTPException(422, exc.errors()[0]["msg"]) from exc

    raise HTTPException(415, "Expected multipart/form-data or application/json.")


async def handle_pool_files(pool_id: int, files: list[UploadFile]) -> tuple[list[dict], str | None]:
    return await validate_and_store(pool_id, files)
