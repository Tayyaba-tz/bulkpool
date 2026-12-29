"""Map logic: viewport and nearby pool search, demand areas, cached geocoding with a
global daily limit, provider fallback, usage counts and private location rules.

Public results only ever carry approximate coordinates (2 decimals, about 1 km).
Exact coordinates go only to the pool owner and members (see exact_location).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Membership, Pool
from ..models_map import FavouriteArea, MapCache, MapUsage
from . import providers

DEFAULT_DAILY_LIMIT = 1000
CACHE_DAYS_FOUND = int(os.getenv("MAP_CACHE_DAYS", "30"))
CACHE_DAYS_EMPTY = 1
HIGH_DEMAND_UNITS = int(os.getenv("MAP_HIGH_DEMAND_UNITS", "50"))
MAX_AREAS_PER_USER = 10


class MapUnavailable(Exception):
    """Every provider failed."""


class MapLimitReached(Exception):
    """The global daily request limit is used up."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _today() -> str:
    return date.today().isoformat()


def daily_limit() -> int:
    return int(os.getenv("MAP_DAILY_LIMIT", str(DEFAULT_DAILY_LIMIT)))


def calls_today(db: Session) -> int:
    return int(
        db.query(func.coalesce(func.sum(MapUsage.calls), 0))
        .filter(MapUsage.day == _today())
        .scalar()
    )


def usage_today(db: Session) -> dict:
    rows = db.query(MapUsage).filter(MapUsage.day == _today()).all()
    by_provider = {row.provider: row.calls for row in rows}
    return {"date": _today(), "total": sum(by_provider.values()),
            "limit": daily_limit(), "byProvider": by_provider}


def _record_call(db: Session, provider: str) -> None:
    row = db.query(MapUsage).filter_by(day=_today(), provider=provider).first()
    if row is None:
        row = MapUsage(day=_today(), provider=provider, calls=0)
        db.add(row)
    row.calls += 1
    db.commit()


def _call_with_fallback(db: Session, attempts: list[tuple[str, callable]]):
    """Try each provider in order. Every try counts toward the daily limit."""
    last_error = None
    for name, call in attempts:
        if calls_today(db) >= daily_limit():
            raise MapLimitReached()
        _record_call(db, name)
        try:
            return call()
        except providers.ProviderError as exc:
            last_error = exc  # try the next provider
    if last_error is None:
        raise MapUnavailable("No map provider is configured")
    raise MapUnavailable(str(last_error))


def _cache_get(db: Session, key: str):
    row = db.query(MapCache).filter_by(cache_key=key).first()
    if row is None or _as_utc(row.expires_at) < _now():
        return None
    return json.loads(row.result_json)


def _cache_put(db: Session, key: str, value, days: int) -> None:
    payload = json.dumps(value)
    expires = _now() + timedelta(days=days)
    row = db.query(MapCache).filter_by(cache_key=key).first()
    if row is None:
        db.add(MapCache(cache_key=key, result_json=payload, expires_at=expires))
    else:
        row.result_json = payload
        row.expires_at = expires
    db.commit()


def geocode(db: Session, query: str) -> dict:
    """Address to coordinates. Returns {"result": ..., "cached": bool}."""
    text = " ".join(query.split())
    key = "geocode:" + hashlib.sha256(text.lower().encode()).hexdigest()
    cached = _cache_get(db, key)
    if cached is not None:
        return {"result": cached["value"], "cached": True}
    attempts = [(name, (lambda n=name: providers.geocode(n, text))) for name in providers.provider_order()]
    value = _call_with_fallback(db, attempts)
    _cache_put(db, key, {"value": value}, CACHE_DAYS_FOUND if value else CACHE_DAYS_EMPTY)
    return {"result": value, "cached": False}


def reverse_geocode(db: Session, lat: float, lng: float) -> dict:
    """Coordinates to an address. Rounded to about 10 m so nearby taps share one cache entry."""
    key = f"reverse:{lat:.4f},{lng:.4f}"
    cached = _cache_get(db, key)
    if cached is not None:
        return {"result": cached["value"], "cached": True}
    attempts = [(name, (lambda n=name: providers.reverse(n, lat, lng))) for name in providers.provider_order()]
    value = _call_with_fallback(db, attempts)
    _cache_put(db, key, {"value": value}, CACHE_DAYS_FOUND if value else CACHE_DAYS_EMPTY)
    return {"result": value, "cached": False}


def approx(value: float) -> float:
    return round(value, 2)


def _open_pool_query(db: Session):
    return db.query(Pool).filter(
        Pool.hidden.is_(False), Pool.lat.isnot(None), Pool.lng.isnot(None), Pool.deadline_date >= _today()
    )


def _totals(db: Session, pool_ids: list[int]) -> dict[int, int]:
    if not pool_ids:
        return {}
    rows = (
        db.query(Membership.pool_id, func.coalesce(func.sum(Membership.quantity), 0))
        .filter(Membership.pool_id.in_(pool_ids))
        .group_by(Membership.pool_id)
        .all()
    )
    return {pool_id: int(total) for pool_id, total in rows}


def _public_item(pool: Pool, total: int, **extra) -> dict:
    percent = min(100, round(100 * total / pool.goal)) if pool.goal else 0
    return {
        "poolId": str(pool.id), "name": pool.name, "cat": pool.category, "city": pool.city,
        "approxLocation": {"lat": approx(pool.lat), "lng": approx(pool.lng)},
        "goal": pool.goal, "qty": total, "percent": percent,
        "deadlineDate": pool.deadline_date, **extra,
    }


def pools_in_view(db: Session, west: float, south: float, east: float, north: float,
                  limit: int = 200) -> list[dict]:
    pools = (
        _open_pool_query(db)
        .filter(Pool.hidden.is_(False), Pool.lat >= south, Pool.lat <= north, Pool.lng >= west, Pool.lng <= east)
        .order_by(Pool.created_at.desc())
        .limit(limit)
        .all()
    )
    totals = _totals(db, [p.id for p in pools])
    return [_public_item(p, totals.get(p.id, 0)) for p in pools]


def pools_nearby(db: Session, lat: float, lng: float, radius_km: float, limit: int = 50) -> list[dict]:
    """Pools within radius_km of the user. The user's location is not stored."""
    dlat = radius_km / 111.0
    dlng = radius_km / (111.0 * max(0.01, math.cos(math.radians(lat))))
    pools = (
        _open_pool_query(db)
        .filter(Pool.hidden.is_(False), Pool.lat >= lat - dlat, Pool.lat <= lat + dlat,
                Pool.lng >= lng - dlng, Pool.lng <= lng + dlng)
        .all()
    )
    totals = _totals(db, [p.id for p in pools])
    found = []
    for pool in pools:
        distance = distance_km(lat, lng, pool.lat, pool.lng)
        if distance <= radius_km:
            found.append((distance, pool))
    found.sort(key=lambda item: item[0])
    # Distance is shown to the nearest 0.5 km, so it does not pinpoint the exact spot.
    return [
        _public_item(pool, totals.get(pool.id, 0), distanceKm=round(distance * 2) / 2)
        for distance, pool in found[:limit]
    ]


def demand_areas(db: Session, cell_deg: float = 0.1, limit: int = 20) -> list[dict]:
    """Grid cells with the most requested units. Cells are aggregated, so no single pool is shown."""
    cell = min(1.0, max(0.1, cell_deg))  # never smaller than about 11 km
    pools = _open_pool_query(db).all()
    totals = _totals(db, [p.id for p in pools])
    cells: dict[tuple[int, int], dict] = {}
    for pool in pools:
        key = (math.floor(pool.lat / cell), math.floor(pool.lng / cell))
        entry = cells.setdefault(key, {"pools": 0, "units": 0})
        entry["pools"] += 1
        entry["units"] += totals.get(pool.id, 0)
    areas = [
        {"centerLat": round((k[0] + 0.5) * cell, 4), "centerLng": round((k[1] + 0.5) * cell, 4),
         "pools": v["pools"], "units": v["units"], "highDemand": v["units"] >= HIGH_DEMAND_UNITS}
        for k, v in cells.items()
    ]
    areas.sort(key=lambda a: (-a["units"], -a["pools"]))
    return areas[:limit]


def exact_location(db: Session, pool: Pool, user_id: int) -> dict | None:
    """Exact coordinates. Caller must check the user is the owner or a member first."""
    if pool.lat is None or pool.lng is None:
        return None
    return {"lat": pool.lat, "lng": pool.lng, "city": pool.city}


def is_member_or_owner(db: Session, pool: Pool, user_id: int) -> bool:
    if pool.owner_id == user_id:
        return True
    return db.query(Membership.id).filter_by(pool_id=pool.id, user_id=user_id).first() is not None


def area_new_pools(db: Session, area: FavouriteArea) -> list[dict]:
    """New open pools inside a saved area since the last check. Marks the area as checked."""
    since = _as_utc(area.last_checked_at or area.created_at)
    pools = [
        p for p in pools_in_view_rows(db, area.west, area.south, area.east, area.north)
        if _as_utc(p.created_at) >= since
    ]
    totals = _totals(db, [p.id for p in pools])
    area.last_checked_at = _now()
    db.commit()
    return [_public_item(p, totals.get(p.id, 0)) for p in pools]


def pools_in_view_rows(db: Session, west: float, south: float, east: float, north: float) -> list[Pool]:
    return (
        _open_pool_query(db)
        .filter(Pool.hidden.is_(False), Pool.lat >= south, Pool.lat <= north, Pool.lng >= west, Pool.lng <= east)
        .all()
    )


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometres."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = phi2 - phi1
    d_lambda = math.radians(lng2 - lng1)
    h = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))
