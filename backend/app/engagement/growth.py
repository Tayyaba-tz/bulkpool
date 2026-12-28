"""Shareable pool links, referral invites, join tracking and the savings summary."""
from __future__ import annotations

import os
import secrets
import string

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Membership, Pool, User
from ..models_engagement import PoolShare, Referral, ReferralCode
from ..services.quotes import active_quotes, quote_out

CODE_ALPHABET = string.ascii_uppercase + string.digits


def frontend_url() -> str:
    return os.getenv("FRONTEND_URL", "https://bulkpool.vercel.app").rstrip("/")


def share_url(share: PoolShare) -> str:
    return f"{frontend_url()}/#order?id={share.pool_id}&ref={share.token}"


def pool_total(db: Session, pool_id: int) -> int:
    return int(
        db.query(func.coalesce(func.sum(Membership.quantity), 0))
        .filter(Membership.pool_id == pool_id)
        .scalar()
    )


def get_or_create_share(db: Session, pool: Pool, user_id: int) -> PoolShare:
    share = db.query(PoolShare).filter_by(pool_id=pool.id, user_id=user_id).first()
    if share is None:
        share = PoolShare(pool_id=pool.id, user_id=user_id, token=secrets.token_urlsafe(9))
        db.add(share)
        db.commit()
        db.refresh(share)
    return share


def get_or_create_code(db: Session, user: User) -> ReferralCode:
    row = db.query(ReferralCode).filter_by(user_id=user.id).first()
    if row is not None:
        return row
    for _ in range(5):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        if not db.query(ReferralCode.id).filter_by(code=code).first():
            row = ReferralCode(user_id=user.id, code=code)
            db.add(row)
            db.commit()
            db.refresh(row)
            return row
    raise RuntimeError("Could not create a referral code")


def claim_referral(db: Session, user: User, *, code: str | None, share_token: str | None) -> str:
    """Record who brought this user in. Only the first claim counts."""
    if db.query(Referral.id).filter_by(referred_user_id=user.id).first():
        return "already_recorded"
    if share_token:
        share = db.query(PoolShare).filter_by(token=share_token).first()
        if share is None:
            return "unknown_link"
        referrer_id, pool_id, source = share.user_id, share.pool_id, "pool_share"
    elif code:
        row = db.query(ReferralCode).filter_by(code=code.strip().upper()).first()
        if row is None:
            return "unknown_code"
        referrer_id, pool_id, source = row.user_id, None, "invite"
    else:
        return "nothing_to_claim"
    if referrer_id == user.id:
        return "own_link"
    db.add(Referral(referrer_id=referrer_id, referred_user_id=user.id, pool_id=pool_id, source=source))
    db.commit()
    return "recorded"


def referral_stats(db: Session, user_id: int) -> dict:
    items = []
    for ref in db.query(Referral).filter_by(referrer_id=user_id).order_by(Referral.created_at.desc()).all():
        referred = db.get(User, ref.referred_user_id)
        joined_query = db.query(Membership.id).filter(Membership.user_id == ref.referred_user_id)
        if ref.pool_id is not None:
            joined_query = joined_query.filter(Membership.pool_id == ref.pool_id)
        first_name = (referred.name.split()[0] if referred and referred.name else "Member")
        items.append({"name": first_name, "source": ref.source,
                      "joined": joined_query.first() is not None})
    shares = [
        {"poolId": str(s.pool_id), "clicks": s.clicks, "url": share_url(s)}
        for s in db.query(PoolShare).filter_by(user_id=user_id).all()
    ]
    return {
        "invited": len(items),
        "joined": sum(1 for item in items if item["joined"]),
        "items": items,
        "shares": shares,
    }


def savings_summary(db: Session, user_id: int) -> dict:
    """Estimated savings from the best quote on each pool the user joined.

    `realized` is for pools that reached MOQ. `potential` is for pools still gathering demand.
    """
    realized = potential = 0.0
    details = []
    for membership in db.query(Membership).filter_by(user_id=user_id).all():
        pool = db.get(Pool, membership.pool_id)
        if pool is None:
            continue
        best = None
        for quote in active_quotes(db, pool.id):
            data = quote_out(quote, db)
            per_unit = data.get("savingsPerUnit")
            if per_unit is not None and per_unit > 0 and (best is None or per_unit > best["perUnit"]):
                best = {"perUnit": per_unit, "moqMet": data["moqMet"], "supplier": data["supplierName"]}
        if best is None:
            continue
        amount = round(best["perUnit"] * membership.quantity, 2)
        if best["moqMet"]:
            realized += amount
        else:
            potential += amount
        details.append({"poolId": str(pool.id), "name": pool.name, "supplier": best["supplier"],
                        "amount": amount, "realized": best["moqMet"]})
    return {
        "realized": round(realized, 2),
        "potential": round(potential, 2),
        "pools": len(details),
        "items": details,
    }
