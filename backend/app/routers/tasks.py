"""Notifications, saved alerts and the scheduler trigger."""
from __future__ import annotations

import hmac
import os

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy.orm import Session

from ..database import get_db
from ..jobs.runner import drain, schedule_due
from ..models import Notification, SavedAlert
from ..security import current_user

router = APIRouter(tags=["Background Tasks"])
MAX_ALERTS = 10


class AlertIn(BaseModel):
    keyword: str = Field(default="", max_length=80)
    category: str = Field(default="", max_length=80)
    city: str = Field(default="", max_length=100)

    @field_validator("keyword", "category", "city")
    @classmethod
    def trim(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def something_to_match(self):
        if not (self.keyword or self.category or self.city):
            raise ValueError("Enter a keyword, category or city.")
        return self


class ReadIn(BaseModel):
    ids: list[int] = Field(max_length=200)


def _alert_out(row: SavedAlert) -> dict:
    return {"id": row.id, "keyword": row.keyword, "category": row.category, "city": row.city}


@router.get("/me/alerts")
def list_alerts(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(SavedAlert).filter_by(user_id=user.id).order_by(SavedAlert.id).all()
    return {"items": [_alert_out(row) for row in rows]}


@router.post("/me/alerts", status_code=201)
def add_alert(data: AlertIn, user=Depends(current_user), db: Session = Depends(get_db)):
    if db.query(SavedAlert).filter_by(user_id=user.id).count() >= MAX_ALERTS:
        raise HTTPException(409, f"You can save up to {MAX_ALERTS} alerts.")
    row = SavedAlert(user_id=user.id, **data.model_dump())
    db.add(row)
    db.commit()
    return _alert_out(row)


@router.delete("/me/alerts/{alert_id}", status_code=204)
def delete_alert(alert_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    if not db.query(SavedAlert).filter_by(id=alert_id, user_id=user.id).delete():
        raise HTTPException(404, "Alert not found")
    db.commit()


@router.get("/me/notifications")
def list_notifications(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (db.query(Notification).filter_by(user_id=user.id)
            .order_by(Notification.id.desc()).limit(50).all())
    return {"items": [{"id": r.id, "kind": r.kind, "title": r.title, "detail": r.detail,
                       "poolId": str(r.pool_id) if r.pool_id else None, "read": r.read}
                      for r in rows]}


@router.post("/me/notifications/read", status_code=204)
def mark_read(data: ReadIn, user=Depends(current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter(Notification.user_id == user.id, Notification.id.in_(data.ids)
                                  ).update({"read": True}, synchronize_session=False)
    db.commit()


@router.post("/internal/jobs/run", include_in_schema=False)
def run_jobs(x_cron_secret: str = Header(default="")):
    secret = os.getenv("CRON_SECRET", "")
    if len(secret) < 24:
        raise HTTPException(404, "Not found")  # off unless a long secret is configured
    if not hmac.compare_digest(x_cron_secret.encode(), secret.encode()):
        raise HTTPException(403, "Not allowed")
    scheduled = schedule_due()
    return {"scheduled": scheduled, **drain()}
