"""Part 5 endpoints: map search, geocoding, demand areas, favourite areas and usage report."""
from __future__ import annotations

import hmac
import os
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from ..database import get_db
from ..map import service
from ..models import Pool
from ..models_map import FavouriteArea
from ..security import current_user

router = APIRouter(tags=["Map"])

MAX_SPAN_DEGREES = 10.0  # the largest viewport the server will search


class AreaIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    west: float = Field(ge=-180, le=180)
    south: float = Field(ge=-90, le=90)
    east: float = Field(ge=-180, le=180)
    north: float = Field(ge=-90, le=90)

    @model_validator(mode="after")
    def check_box(self) -> "AreaIn":
        if self.west >= self.east or self.south >= self.north:
            raise ValueError("The area must have west < east and south < north.")
        if self.east - self.west > MAX_SPAN_DEGREES or self.north - self.south > MAX_SPAN_DEGREES:
            raise ValueError("The area is too large. Zoom in and try again.")
        return self


def _check_view(west: float, south: float, east: float, north: float) -> None:
    if west >= east or south >= north:
        raise HTTPException(422, "The map area must have west < east and south < north.")
    if east - west > MAX_SPAN_DEGREES or north - south > MAX_SPAN_DEGREES:
        raise HTTPException(422, "The map area is too large. Zoom in and try again.")


def _area_out(area: FavouriteArea) -> dict:
    return {"id": area.id, "name": area.name, "west": area.west, "south": area.south,
            "east": area.east, "north": area.north}


def _require_admin(token: str | None) -> None:
    expected = os.getenv("MAP_ADMIN_TOKEN", "").strip()
    if len(expected) < 32:
        raise HTTPException(503, "MAP_ADMIN_TOKEN is not configured (use 32+ characters).")
    if not token or not hmac.compare_digest(token, expected):
        raise HTTPException(403, "Invalid admin token.")


def _map_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, service.MapLimitReached):
        return HTTPException(429, "Map search is busy today. Please try again tomorrow.")
    return HTTPException(503, "Map service is unavailable right now. Please try again later.")


# ---- Public pool search (approximate locations only) ------------------------------

@router.get("/map/pools/view")
def pools_in_view(
    west: float = Query(..., ge=-180, le=180),
    south: float = Query(..., ge=-90, le=90),
    east: float = Query(..., ge=-180, le=180),
    north: float = Query(..., ge=-90, le=90),
    db: Session = Depends(get_db),
):
    """Pools inside the visible map. Locations are rounded so exact spots are not public."""
    _check_view(west, south, east, north)
    return {"items": service.pools_in_view(db, west, south, east, north)}


@router.get("/map/pools/nearby")
def pools_nearby(
    lat: float = Query(..., ge=-90, le=90),
    lng: float = Query(..., ge=-180, le=180),
    radiusKm: float = Query(10, ge=1, le=50),
    db: Session = Depends(get_db),
):
    return {"items": service.pools_nearby(db, lat, lng, radiusKm)}


@router.get("/map/demand")
def demand(cellDeg: float = Query(0.1, ge=0.1, le=1.0), db: Session = Depends(get_db)):
    """Areas with the most open demand, grouped into grid cells."""
    return {"items": service.demand_areas(db, cellDeg)}


# ---- Geocoding (logged in, so the daily budget is not abused) ---------------------

@router.get("/map/geocode")
def geocode_address(q: str = Query(..., min_length=2, max_length=200),
                    user=Depends(current_user), db: Session = Depends(get_db)):
    try:
        return service.geocode(db, q)
    except (service.MapLimitReached, service.MapUnavailable) as exc:
        raise _map_errors(exc)


@router.get("/map/reverse")
def reverse_geocode(lat: float = Query(..., ge=-90, le=90), lng: float = Query(..., ge=-180, le=180),
                    user=Depends(current_user), db: Session = Depends(get_db)):
    try:
        return service.reverse_geocode(db, lat, lng)
    except (service.MapLimitReached, service.MapUnavailable) as exc:
        raise _map_errors(exc)


# ---- Exact location (members only) -------------------------------------------------

@router.get("/map/pools/{pool_id}/exact")
def pool_exact_location(pool_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    pool = db.get(Pool, pool_id)
    if pool is None:
        raise HTTPException(404, "Pool not found")
    if not service.is_member_or_owner(db, pool, user.id):
        raise HTTPException(403, "Exact location is shown only to group members")
    location = service.exact_location(db, pool, user.id)
    if location is None:
        raise HTTPException(404, "This pool has no map location")
    return location


# ---- Favourite areas and alerts ----------------------------------------------------

@router.post("/me/areas")
def save_area(data: AreaIn, user=Depends(current_user), db: Session = Depends(get_db)):
    count = db.query(FavouriteArea).filter_by(user_id=user.id).count()
    if count >= service.MAX_AREAS_PER_USER:
        raise HTTPException(422, f"You can save up to {service.MAX_AREAS_PER_USER} areas.")
    area = FavouriteArea(user_id=user.id, name=data.name.strip(), west=data.west,
                         south=data.south, east=data.east, north=data.north)
    db.add(area)
    db.commit()
    db.refresh(area)
    return _area_out(area)


@router.get("/me/areas")
def my_areas(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(FavouriteArea).filter_by(user_id=user.id).order_by(FavouriteArea.created_at).all()
    return {"items": [_area_out(row) for row in rows]}


@router.delete("/me/areas/{area_id}")
def delete_area(area_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    area = db.query(FavouriteArea).filter_by(id=area_id, user_id=user.id).first()
    if area is None:
        raise HTTPException(404, "Area not found")
    db.delete(area)
    db.commit()
    return {"message": "Area deleted"}


@router.get("/me/areas/{area_id}/new-pools")
def area_alert(area_id: int, user=Depends(current_user), db: Session = Depends(get_db)):
    """New pools in this area since the last check. Calling it again returns only newer pools."""
    area = db.query(FavouriteArea).filter_by(id=area_id, user_id=user.id).first()
    if area is None:
        raise HTTPException(404, "Area not found")
    return {"items": service.area_new_pools(db, area)}


# ---- Usage report (admin token) -----------------------------------------------------

@router.get("/map/usage/today")
def usage_today(x_admin_token: str | None = Header(default=None), db: Session = Depends(get_db)):
    _require_admin(x_admin_token)
    return service.usage_today(db)
