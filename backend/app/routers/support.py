"""Support dispute reporting."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Pool, SupportDispute
from ..schemas import DisputeIn
from ..security import current_user
from ..services.activity import write_audit

router = APIRouter(tags=["Support"])


@router.post("/support/disputes", status_code=200)
def submit_dispute(
    data: DisputeIn,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    pool_id = None
    if data.poolId not in (None, ""):
        try:
            pool_id = int(data.poolId)
        except ValueError as exc:
            raise HTTPException(422, "Invalid pool ID.") from exc
        pool = db.get(Pool, pool_id)
        if not pool:
            raise HTTPException(404, "Pool not found")
    dispute = SupportDispute(
        user_id=user.id,
        pool_id=pool_id,
        pool_name=data.poolName or (db.get(Pool, pool_id).name if pool_id else None),
        type=data.type.strip(),
        description=data.description.strip(),
    )
    db.add(dispute)
    db.flush()
    write_audit(db, "dispute.submitted", actor_id=user.id, entity_type="dispute", entity_id=dispute.id)
    db.commit()
    db.refresh(dispute)
    return {"id": str(dispute.id), "status": dispute.status}


@router.get("/support/disputes")
def list_disputes(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(SupportDispute)
        .filter(SupportDispute.user_id == user.id)
        .order_by(SupportDispute.created_at.desc())
        .all()
    )
    return {
        "items": [
            {
                "id": str(r.id),
                "poolId": str(r.pool_id) if r.pool_id else None,
                "poolName": r.pool_name,
                "type": r.type,
                "description": r.description,
                "status": r.status,
                "createdAt": int(r.created_at.timestamp() * 1000),
            }
            for r in rows
        ]
    }
