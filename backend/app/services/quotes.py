"""Quote expiry checks and landed-price / tier / savings calculations."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Membership, Quote, QuoteTier


def is_expired(quote: Quote) -> bool:
    raw = (quote.expires_at or "").strip()
    if not raw:
        return False
    if len(raw) == 10:
        return date.fromisoformat(raw) < date.today()
    expires = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if expires.tzinfo is None:
        return expires < datetime.now(timezone.utc).replace(tzinfo=None)
    return expires < datetime.now(timezone.utc)


def active_quotes(db: Session, pool_id: int) -> list[Quote]:
    return [q for q in db.query(Quote).filter(Quote.pool_id == pool_id).all() if not is_expired(q)]


def quote_out(quote: Quote, db: Session) -> dict:
    qty = (
        db.query(func.coalesce(func.sum(Membership.quantity), 0))
        .filter(Membership.pool_id == quote.pool_id)
        .scalar()
        or 0
    )
    tiers = (
        db.query(QuoteTier)
        .filter(QuoteTier.quote_id == quote.id)
        .order_by(QuoteTier.min_qty)
        .all()
    )
    current = next((t for t in reversed(tiers) if qty >= t.min_qty), None)
    next_tier = next((t for t in tiers if qty < t.min_qty), None)
    landed = None
    savings = None
    if current is not None:
        landed = round(
            current.unit_price * (1 + quote.tax_percent / 100)
            + (quote.shipping / qty if qty else 0),
            2,
        )
        if quote.individual_unit_price is not None:
            savings = round(quote.individual_unit_price - landed, 2)
    return {
        "id": quote.id,
        "poolId": quote.pool_id,
        "supplierName": quote.supplier_name,
        "moq": quote.moq,
        "shipping": quote.shipping,
        "taxPercent": quote.tax_percent,
        "expiresAt": quote.expires_at,
        "quantity": qty,
        "tiers": [{"minQty": t.min_qty, "unitPrice": t.unit_price} for t in tiers],
        "currentTier": current.min_qty if current else None,
        "currentUnitPrice": landed,
        "unitsToNextTier": max(0, next_tier.min_qty - qty) if next_tier else 0,
        "moqMet": qty >= quote.moq,
        "unitsToMoq": max(0, quote.moq - qty),
        "individualUnitPrice": quote.individual_unit_price,
        "savingsPerUnit": savings,
        "expired": is_expired(quote),
    }
