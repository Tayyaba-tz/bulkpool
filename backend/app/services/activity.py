"""Record product events and audit entries in the caller's transaction."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AuditLog, Event


def record_event(db: Session, name: str, *, user_id=None, pool_id=None, **properties) -> None:
    db.add(Event(name=name, user_id=user_id, pool_id=pool_id, properties=properties))


def write_audit(db: Session, action: str, *, actor_id=None, entity_type=None,
                entity_id=None, **details) -> None:
    db.add(AuditLog(action=action, actor_id=actor_id, entity_type=entity_type,
                    entity_id=entity_id, details=details))
