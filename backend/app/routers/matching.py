"""Matching endpoints: similar requests while posting, merge suggestions, saved-search alerts."""
from __future__ import annotations

import hmac
import os
from datetime import date
from typing import Optional, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from ..database import get_db
from ..matching import service
from ..matching.scoring import MatchInput
from ..models import Pool
from ..models_matching import MatchNotification, SavedSearch
from ..schemas import CATEGORIES
from ..security import current_user

router = APIRouter(tags=["Matching"])


class SavedSearchIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    keywords: str = Field(default="", max_length=255)
    category: Optional[Literal[*CATEGORIES]] = None
    city: Optional[str] = Field(default=None, max_length=100)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    minScore: int = Field(default=50, ge=1, le=100)

    @model_validator(mode="after")
    def check_search(self) -> "SavedSearchIn":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Latitude and longitude must be provided together.")
        self.keywords = self.keywords.strip()
        self.city = (self.city or "").strip() or None
        if not (self.keywords or self.category or self.city or self.lat is not None):
            raise ValueError("Add keywords, a category, a city or a map location to save this search.")
        return self


def _check_pair(lat: float | None, lng: float | None) -> None:
    if (lat is None) != (lng is None):
        raise HTTPException(422, "Latitude and longitude must be provided together.")


def _search_out(search: SavedSearch) -> dict:
    return {
        "id": search.id,
        "name": search.name,
        "keywords": search.keywords,
        "category": search.category,
        "city": search.city,
        "location": None if search.lat is None else {"lat": search.lat, "lng": search.lng},
        "minScore": search.min_score,
        "active": search.active,
    }


@router.get("/matching/similar")
def similar_requests(
    text: str = Query("", max_length=500),
    category: str | None = Query(None, max_length=80),
    city: str | None = Query(None, max_length=100),
    lat: float | None = Query(None, ge=-90, le=90),
    lng: float | None = Query(None, ge=-180, le=180),
    deadline: date | None = None,
    exclude_pool_id: int | None = None,
    limit: int = Query(5, ge=1, le=20),
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    """Score open pools against a request that is still being written."""
    _check_pair(lat, lng)
    if category and category not in CATEGORIES:
        raise HTTPException(422, "Unknown category.")
    query = MatchInput(
        text=text.strip(),
        category=category or None,
        city=(city or "").strip() or None,
        lat=lat,
        lng=lng,
        deadline=deadline,
    )
    if not (query.text or query.category or query.has_location or query.deadline):
        return {"items": []}
    items = service.find_matches(
        db, query, viewer_id=user.id, exclude_pool_id=exclude_pool_id, limit=limit
    )
    return {"items": items}


@router.get("/matching/duplicates/{pool_id}")
def merge_suggestions(pool_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if not pool:
        raise HTTPException(404, "Pool not found")
    if pool.owner_id != user.id:
        raise HTTPException(403, "Only the pool owner can see merge suggestions")
    return {"items": service.find_duplicates(db, pool, viewer_id=user.id)}


@router.post("/saved-searches")
def create_saved_search(data: SavedSearchIn, user=Depends(current_user), db: Session = Depends(get_db)):
    search = SavedSearch(
        user_id=user.id,
        name=data.name.strip(),
        keywords=data.keywords,
        category=data.category,
        city=data.city,
        lat=data.lat,
        lng=data.lng,
        min_score=data.minScore,
    )
    db.add(search)
    db.commit()
    db.refresh(search)
    return _search_out(search)


@router.get("/saved-searches")
def list_saved_searches(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(SavedSearch)
        .filter_by(user_id=user.id)
        .order_by(SavedSearch.created_at.desc())
        .all()
    )
    return {"items": [_search_out(row) for row in rows]}


@router.delete("/saved-searches/{search_id}")
def delete_saved_search(search_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    search = db.query(SavedSearch).filter_by(id=search_id, user_id=user.id).first()
    if not search:
        raise HTTPException(404, "Saved search not found")
    db.delete(search)
    db.commit()
    return {"message": "Saved search deleted"}


@router.get("/matching/notifications")
def list_match_notifications(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(MatchNotification)
        .filter_by(user_id=user.id)
        .order_by(MatchNotification.created_at.desc())
        .limit(50)
        .all()
    )
    unread = db.query(MatchNotification).filter_by(user_id=user.id, read=False).count()
    return {
        "unread": unread,
        "items": [
            {
                "id": row.id,
                "poolId": str(row.pool_id),
                "score": row.score,
                "title": row.title,
                "read": row.read,
                "createdAt": int(service.as_utc(row.created_at).timestamp() * 1000),
            }
            for row in rows
        ],
    }


@router.post("/matching/notifications/read")
def mark_notifications_read(user=Depends(current_user), db: Session = Depends(get_db)):
    db.query(MatchNotification).filter_by(user_id=user.id, read=False).update(
        {"read": True}, synchronize_session=False
    )
    db.commit()
    return {"message": "Notifications marked as read"}


@router.post("/matching/run-alerts")
def run_saved_alerts(x_job_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    """Called by the scheduled GitHub Action. Protected by the MATCHING_JOB_TOKEN secret."""
    expected = os.getenv("MATCHING_JOB_TOKEN", "").strip()
    if len(expected) < 32:
        raise HTTPException(503, "MATCHING_JOB_TOKEN is not configured (use 32+ characters).")
    if not x_job_token or not hmac.compare_digest(x_job_token, expected):
        raise HTTPException(403, "Invalid job token.")
    return service.run_alerts(db)
