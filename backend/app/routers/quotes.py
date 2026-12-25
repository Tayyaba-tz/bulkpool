"""Supplier quote routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Pool, Quote, QuoteTier
from ..schemas import QuoteIn
from ..security import current_user
from ..services.activity import write_audit
from ..services.quotes import active_quotes, is_expired, quote_out

router = APIRouter(tags=["Supplier Quotes"])


@router.post("/pools/{pool_id}/quotes")
def add_quote(
    pool_id: int,
    data: QuoteIn,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    pool = db.get(Pool, pool_id)
    if not pool:
        raise HTTPException(404, "Pool not found")
    if pool.owner_id != user.id:
        raise HTTPException(403, "Only the pool owner can add supplier quotes")
    quote = Quote(
        pool_id=pool_id,
        supplier_name=data.supplierName,
        moq=data.moq,
        shipping=data.shipping,
        tax_percent=data.taxPercent,
        expires_at=data.expiresAt,
        individual_unit_price=data.individualUnitPrice,
    )
    if is_expired(quote):
        raise HTTPException(422, "Quote expiry is in the past")
    db.add(quote)
    db.flush()
    write_audit(db, "quote.added", actor_id=user.id, entity_type="quote", entity_id=quote.id)
    for tier in data.tiers:
        db.add(QuoteTier(quote_id=quote.id, min_qty=tier.minQty, unit_price=tier.unitPrice))
    db.commit()
    db.refresh(quote)
    return quote_out(quote, db)


@router.get("/pools/{pool_id}/quotes")
def list_quotes(pool_id: int, db: Session = Depends(get_db)):
    if not db.get(Pool, pool_id):
        raise HTTPException(404, "Pool not found")
    return {"items": [quote_out(q, db) for q in active_quotes(db, pool_id)]}
