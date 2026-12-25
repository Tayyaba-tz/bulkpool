from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Pool, Membership, Quote, QuoteTier
from ..schemas import QuoteIn
from ..security import current_user

router=APIRouter(tags=["Supplier Quotes"])

@router.post("/pools/{pool_id}/quotes")
def add_quote(pool_id:int,data:QuoteIn,user=Depends(current_user),db:Session=Depends(get_db)):
    pool=db.get(Pool,pool_id)
    if not pool: raise HTTPException(404,"Pool not found")
    if pool.owner_id != user.id: raise HTTPException(403,"Only the pool owner can add supplier quotes")
    quote=Quote(pool_id=pool_id,supplier_name=data.supplierName,moq=data.moq,shipping=data.shipping,
                tax_percent=data.taxPercent,expires_at=data.expiresAt,individual_unit_price=data.individualUnitPrice)
    db.add(quote); db.flush()
    for tier in data.tiers: db.add(QuoteTier(quote_id=quote.id,min_qty=tier.minQty,unit_price=tier.unitPrice))
    db.commit(); return quote_out(quote,db)

def quote_out(q,db):
    total=db.query(Membership).filter_by(pool_id=q.pool_id).all()
    qty=sum(m.quantity for m in total)
    tiers=db.query(QuoteTier).filter_by(quote_id=q.id).order_by(QuoteTier.min_qty).all()
    eligible=[t for t in tiers if qty>=t.min_qty]
    current=eligible[-1] if eligible else None
    next_tier=next((t for t in tiers if qty<t.min_qty),None)
    unit=current.unit_price if current else tiers[0].unit_price
    landed=unit*(1+q.tax_percent/100)+(q.shipping/qty if qty else q.shipping)
    return {"id":q.id,"poolId":q.pool_id,"supplierName":q.supplier_name,"moq":q.moq,
            "shipping":q.shipping,"taxPercent":q.tax_percent,"expiresAt":q.expires_at,
            "quantity":qty,"tiers":[{"minQty":t.min_qty,"unitPrice":t.unit_price} for t in tiers],
            "currentUnitPrice":round(landed,2),"unitsToNextTier":max(0,next_tier.min_qty-qty) if next_tier else 0,
            "individualUnitPrice":q.individual_unit_price,
            "savingsPerUnit":round(q.individual_unit_price-landed,2) if q.individual_unit_price else None}

@router.get("/pools/{pool_id}/quotes")
def list_quotes(pool_id:int,db:Session=Depends(get_db)):
    if not db.get(Pool,pool_id): raise HTTPException(404,"Pool not found")
    return {"items":[quote_out(q,db) for q in db.query(Quote).filter_by(pool_id=pool_id).all()]}
