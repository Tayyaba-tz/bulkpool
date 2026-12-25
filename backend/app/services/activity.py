"""Record events and audit entries in the caller's transaction (the caller commits).

Never put passwords, tokens or message text in properties or details.
"""
from datetime import timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import AuditLog, Event, Membership, Pool, now_utc


def record_event(db: Session, name: str, *, user_id=None, pool_id=None, **properties) -> None:
    db.add(Event(name=name, user_id=user_id, pool_id=pool_id, properties=properties))


def write_audit(db: Session, action: str, *, actor_id=None, entity_type=None,
                entity_id=None, **details) -> None:
    db.add(AuditLog(action=action, actor_id=actor_id, entity_type=entity_type,
                    entity_id=entity_id, details=details))


def record_moq_if_reached(db: Session, pool: Pool) -> None:
    """Record, once per pool, how long it took to reach MOQ."""
    db.flush()
    total = db.query(func.coalesce(func.sum(Membership.quantity), 0)).filter(
        Membership.pool_id == pool.id).scalar()
    if total < pool.goal or db.query(Event).filter_by(name="pool.moq_reached", pool_id=pool.id).first():
        return
    created = pool.created_at
    if created.tzinfo is None:  # SQLite drops the timezone
        created = created.replace(tzinfo=timezone.utc)
    record_event(db, "pool.moq_reached", pool_id=pool.id,
                 seconds_to_moq=int((now_utc() - created).total_seconds()))
