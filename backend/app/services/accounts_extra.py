"""Verification records, data export and permanent account deletion."""
from __future__ import annotations

import secrets

from sqlalchemy.orm import Session

from .. import models as m
from .. import models_engagement as me
from ..models_map import FavouriteArea
from ..models_matching import MatchNotification, SavedSearch
from .activity import record_event
from .uploads import delete_objects, object_key


def record_verification(db: Session, user: m.User, method: str, target: str) -> None:
    """Keeps a masked target only. The first verification activates the account."""
    if not db.query(m.VerificationRecord.id).filter_by(user_id=user.id).first():
        record_event(db, "user.activated", user_id=user.id, method=method)
    db.add(m.VerificationRecord(user_id=user.id, method=method, target=f"***{target[-4:]}"))


def _rows(db: Session, model, **where) -> list[dict]:
    hidden = {"password_hash", "token_hash", "secret_hash", "keys_json", "storage_name", "thumb"}
    return [{c.name: (v if isinstance(v := getattr(row, c.key), (int, float, bool, str, type(None), dict, list))
                      else v.isoformat())
             for c in model.__table__.columns if c.name not in hidden}
            for row in db.query(model).filter_by(**where).all()]


def export_data(db: Session, user: m.User) -> dict:
    return {
        "profile": _rows(db, m.User, id=user.id)[0],
        "pools": _rows(db, m.Pool, owner_id=user.id),
        "memberships": _rows(db, m.Membership, user_id=user.id),
        "messagesSent": _rows(db, m.Message, sender_id=user.id),
        "disputes": _rows(db, m.SupportDispute, user_id=user.id),
        "notifications": _rows(db, me.Notification, user_id=user.id),
        "savedSearches": _rows(db, SavedSearch, user_id=user.id),
        "favouriteAreas": _rows(db, FavouriteArea, user_id=user.id),
        "recurringOrders": _rows(db, me.RecurringOrder, user_id=user.id),
        "verifications": _rows(db, m.VerificationRecord, user_id=user.id),
    }


def delete_account(db: Session, user: m.User) -> None:
    """Erase personal data. Rows other members depend on stay, under an anonymous name."""
    keys = [u.key for u in db.query(m.Upload).filter_by(user_id=user.id)]
    reached = lambda pool: sum(x.quantity for x in db.query(m.Membership).filter_by(pool_id=pool.id)) >= pool.goal
    for row in db.query(m.Membership).filter_by(user_id=user.id).all():
        pool = db.get(m.Pool, row.pool_id)
        if pool.owner_id != user.id and not reached(pool):
            db.delete(row)
    for pool in db.query(m.Pool).filter_by(owner_id=user.id).all():
        others = db.query(m.Membership).filter(m.Membership.pool_id == pool.id,
                                               m.Membership.user_id != user.id).count()
        attachments = db.query(m.PoolAttachment).filter_by(pool_id=pool.id).all()
        keys += [object_key(a) for a in attachments]
        for attachment in attachments:
            db.delete(attachment)
        pool.thumb, pool.link, pool.lat, pool.lng = None, "", None, None
        pool.location_label = pool.city
        if not others:  # nobody else depends on it
            pool.hidden = True
    for model in (m.Upload, m.Session, m.AuthCredential, m.VerificationRecord, me.Notification,
                  me.NotificationChannel, me.PushSubscription, me.ReferralCode, me.RecurringOrder,
                  MatchNotification, SavedSearch, FavouriteArea, m.SupportDispute):
        db.query(model).filter_by(user_id=user.id).delete(synchronize_session=False)
    user.name, user.email = "Deleted user", f"deleted-{user.id}-{secrets.token_hex(4)}@deleted.invalid"
    user.password_hash = secrets.token_hex(32)
    for field in ("phone", "location", "bio", "avatar"):
        if hasattr(user, field):
            setattr(user, field, None if user.__table__.c[field].nullable else "")
    user.email_verified = user.phone_verified = user.active = False
    db.commit()
    delete_objects(keys)
