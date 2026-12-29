"""Matching service: similar requests, merge suggestions and saved-search alerts."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..matching.scoring import MatchInput, _tokens, score_pair
from ..models import Membership, Pool
from ..models_matching import MatchNotification, SavedSearch
from ..services.pools import pool_status

DEFAULT_MIN_SCORE = 35
DUPLICATE_MIN_SCORE = 80
CANDIDATE_LIMIT = 300


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; treat them as UTC, as services/activity.py does."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def pool_as_input(pool: Pool) -> MatchInput:
    return MatchInput(
        text=" ".join(part for part in (pool.name, pool.subtitle, pool.description) if part),
        category=pool.category,
        city=pool.city,
        lat=pool.lat,
        lng=pool.lng,
        deadline=date.fromisoformat(pool.deadline_date),
    )


def search_as_input(search: SavedSearch) -> MatchInput:
    return MatchInput(
        text=search.keywords or "",
        category=search.category,
        city=search.city,
        lat=search.lat,
        lng=search.lng,
    )


def _open_pools(db: Session, exclude_pool_id: int | None = None) -> list[Pool]:
    query = db.query(Pool).filter(Pool.hidden.is_(False), Pool.deadline_date >= date.today().isoformat())
    if exclude_pool_id is not None:
        query = query.filter(Pool.id != exclude_pool_id)
    return query.order_by(Pool.created_at.desc()).limit(CANDIDATE_LIMIT).all()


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


def _result(pool: Pool, total: int, score: int, breakdown: dict[str, int], viewer_id: int | None) -> dict:
    approx = None
    if pool.lat is not None and pool.lng is not None:
        # Two decimals is about 1 km. Exact coordinates stay private to group members.
        approx = {"lat": round(pool.lat, 2), "lng": round(pool.lng, 2)}
    return {
        "poolId": str(pool.id),
        "name": pool.name,
        "cat": pool.category,
        "city": pool.city,
        "approxLocation": approx,
        "goal": pool.goal,
        "qty": total,
        "remaining": max(0, pool.goal - total),
        "deadlineDate": pool.deadline_date,
        "status": pool_status(pool, total),
        "mine": viewer_id is not None and pool.owner_id == viewer_id,
        "score": score,
        "breakdown": breakdown,
    }


def find_matches(
    db: Session,
    query: MatchInput,
    *,
    viewer_id: int | None = None,
    exclude_pool_id: int | None = None,
    limit: int = 5,
    min_score: int = DEFAULT_MIN_SCORE,
) -> list[dict]:
    pools = _open_pools(db, exclude_pool_id)
    totals = _totals(db, [pool.id for pool in pools])
    results = []
    for pool in pools:
        score, breakdown = score_pair(query, pool_as_input(pool))
        if score >= min_score:
            results.append(_result(pool, totals.get(pool.id, 0), score, breakdown, viewer_id))
    results.sort(key=lambda item: (-item["score"], item["deadlineDate"]))
    return results[:limit]


def find_duplicates(db: Session, pool: Pool, viewer_id: int) -> list[dict]:
    """Very similar pools in the same category, offered to the owner as a merge option."""
    matches = find_matches(
        db,
        pool_as_input(pool),
        viewer_id=viewer_id,
        exclude_pool_id=pool.id,
        limit=5,
        min_score=DUPLICATE_MIN_SCORE,
    )
    return [item for item in matches if item["breakdown"].get("category") == 100]


def run_alerts(db: Session) -> dict[str, int]:
    """Create one notification per (user, pool) for new open pools that match a saved search.

    Called by the scheduled GitHub Action. Safe to repeat: the unique constraint and
    last_checked_at stop duplicate notifications.
    """
    now = datetime.now(timezone.utc)
    open_pools = _open_pools(db)
    searches = db.query(SavedSearch).filter(SavedSearch.active.is_(True)).all()
    created = 0
    for search in searches:
        since = as_utc(search.last_checked_at) or as_utc(search.created_at)
        query = search_as_input(search)
        for pool in open_pools:
            if as_utc(pool.created_at) < since or pool.owner_id == search.user_id:
                continue
            score, _ = score_pair(query, pool_as_input(pool))
            # All the keywords present (and the chosen category and city) is a match on its own:
            # a short keyword scores low against a long description.
            words = _tokens(search.keywords or "")
            keyword_hit = (
                bool(words)
                and words <= _tokens(pool_as_input(pool).text)
                and (not search.category or search.category == pool.category)
                and (not search.city or search.city.strip().lower() == (pool.city or "").strip().lower())
            )
            if score < search.min_score and not keyword_hit:
                continue
            already = (
                db.query(MatchNotification.id)
                .filter_by(user_id=search.user_id, pool_id=pool.id)
                .first()
            )
            if already:
                continue
            db.add(
                MatchNotification(
                    user_id=search.user_id,
                    pool_id=pool.id,
                    saved_search_id=search.id,
                    score=score,
                    title=f"New match: {pool.name}",
                )
            )
            created += 1
        search.last_checked_at = now
    db.commit()
    return {"searches": len(searches), "notifications": created}
