from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from ..database import get_db
from ..models import Pool, Membership
from ..schemas import PoolIn, JoinIn
from ..security import current_user

router = APIRouter(tags=["Pools and Orders"])

def pool_status(pool, total):
    if date.fromisoformat(pool.deadline_date) < date.today() and total < pool.goal: return "Expired"
    if total >= pool.goal: return "MOQ Reached"
    if total >= pool.goal * .8: return "Almost There"
    return "Gathering"

def pool_out(pool, db):
    total = db.query(func.coalesce(func.sum(Membership.quantity), 0)).filter(Membership.pool_id == pool.id).scalar()
    members = db.query(Membership).filter(Membership.pool_id == pool.id).all()
    return {"id": str(pool.id), "name": pool.name, "subtitle": pool.subtitle, "description": pool.description,
            "cat": pool.category, "qty": total, "goal": pool.goal, "tiers": [],
            "locationLabel": pool.location_label, "city": pool.city, "lat": pool.lat, "lng": pool.lng,
            "deadlineDate": pool.deadline_date, "createdAt": int(pool.created_at.timestamp()*1000),
            "owner": pool.owner.name if pool.owner else "", "ownerId": str(pool.owner_id),
            "members": len(members), "participants": [{"name": m.user.name if m.user else "Member", "qty": m.quantity} for m in members],
            "link": "", "tracking": [], "attachments": [], "thumb": None, "status": pool_status(pool,total)}

@router.get("/pools")
def list_pools(search: str | None = None, city: str | None = None, db: Session = Depends(get_db)):
    q = db.query(Pool)
    if search: q = q.filter(Pool.name.ilike(f"%{search}%"))
    if city: q = q.filter(Pool.city.ilike(f"%{city}%"))
    return {"items": [pool_out(p, db) for p in q.order_by(Pool.created_at.desc()).all()]}

@router.post("/pools")
def create_pool(data: PoolIn, user=Depends(current_user), db: Session = Depends(get_db)):
    pool = Pool(name=data.name, subtitle=data.subtitle, description=data.description, category=data.cat,
                goal=data.goal, deadline_date=data.deadlineDate, location_label=data.locationLabel,
                city=data.city, lat=data.lat, lng=data.lng, owner_id=user.id)
    db.add(pool); db.commit(); db.refresh(pool)
    db.add(Membership(pool_id=pool.id, user_id=user.id, quantity=1, note="", consent=True))
    db.commit(); db.refresh(pool)
    return pool_out(pool, db)

@router.get("/pools/{pool_id}")
def get_pool(pool_id: int, db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if not pool: raise HTTPException(404, "Pool not found")
    return pool_out(pool, db)

@router.patch("/pools/{pool_id}")
def edit_pool(pool_id: int, data: PoolIn, user=Depends(current_user), db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if not pool: raise HTTPException(404, "Pool not found")
    if pool.owner_id != user.id: raise HTTPException(403, "Only the pool owner can edit it")
    for key, value in {"name":data.name,"subtitle":data.subtitle,"description":data.description,"category":data.cat,
                       "goal":data.goal,"deadline_date":data.deadlineDate,"location_label":data.locationLabel,
                       "city":data.city,"lat":data.lat,"lng":data.lng}.items(): setattr(pool,key,value)
    db.commit(); return pool_out(pool,db)

@router.post("/pools/{pool_id}/join")
def join_pool(pool_id: int, data: JoinIn, user=Depends(current_user), db: Session = Depends(get_db)):
    pool = db.get(Pool,pool_id)
    if not pool: raise HTTPException(404,"Pool not found")
    total = db.query(func.coalesce(func.sum(Membership.quantity),0)).filter(Membership.pool_id==pool_id).scalar()
    if total >= pool.goal or date.fromisoformat(pool.deadline_date) < date.today(): raise HTTPException(409,"This pool is no longer accepting members")
    membership = db.query(Membership).filter_by(pool_id=pool_id,user_id=user.id).first()
    if membership: membership.quantity=data.quantity; membership.note=data.note; membership.consent=data.consent
    else: db.add(Membership(pool_id=pool_id,user_id=user.id,quantity=data.quantity,note=data.note,consent=data.consent))
    db.commit(); return pool_out(pool,db)

@router.delete("/pools/{pool_id}/membership")
def leave_pool(pool_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    pool=db.get(Pool,pool_id)
    if not pool: raise HTTPException(404,"Pool not found")
    total=db.query(func.coalesce(func.sum(Membership.quantity),0)).filter(Membership.pool_id==pool_id).scalar()
    if total >= pool.goal: raise HTTPException(409,"You cannot leave after the pool reaches MOQ")
    membership=db.query(Membership).filter_by(pool_id=pool_id,user_id=user.id).first()
    if not membership: raise HTTPException(404,"You are not a member of this pool")
    db.delete(membership); db.commit(); return {"message":"You left the pool"}

@router.get("/orders")
def orders(user=Depends(current_user), db: Session = Depends(get_db)):
    rows=db.query(Membership).filter_by(user_id=user.id).order_by(Membership.joined_at.desc()).all()
    return {"items":[{"poolId":str(m.pool_id),"quantity":m.quantity,"ref":f"BP-{m.pool_id}-{m.id}","note":m.note,"joinedAt":int(m.joined_at.timestamp()*1000)} for m in rows]}
