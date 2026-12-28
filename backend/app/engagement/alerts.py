"""Background checks: MOQ milestones, deadline reminders, new supplier quotes
and recurring pool orders.

Every function only adds rows. The caller commits, so one job run is one transaction.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Membership, Pool, PoolTier, Quote
from ..models_engagement import JobState, Notification, RecurringOrder
from ..services.conversations import get_or_create_pool_group
from .notify import create_notification

MOQ_MILESTONES = (80, 95)
DEADLINE_HOURS = (48, 24, 2)
# Deadlines are dates only. Treat each one as the end of that day in Pakistan time (UTC+5).
DEADLINE_UTC_OFFSET_HOURS = 5
QUOTE_WATERMARK = "quote_watermark"


def deadline_end(pool: Pool) -> datetime:
    day = date.fromisoformat(pool.deadline_date)
    local = timezone(timedelta(hours=DEADLINE_UTC_OFFSET_HOURS))
    return datetime(day.year, day.month, day.day, 23, 59, 59, tzinfo=local)


def _member_ids(db: Session, pool_id: int, exclude: int | None = None) -> list[int]:
    ids = [uid for (uid,) in db.query(Membership.user_id).filter_by(pool_id=pool_id).all()]
    return [uid for uid in ids if uid != exclude]


def _pool_totals(db: Session, pool_ids: list[int]) -> dict[int, int]:
    if not pool_ids:
        return {}
    rows = (
        db.query(Membership.pool_id, func.coalesce(func.sum(Membership.quantity), 0))
        .filter(Membership.pool_id.in_(pool_ids))
        .group_by(Membership.pool_id)
        .all()
    )
    return {pool_id: int(total) for pool_id, total in rows}


def _notify_many(db: Session, user_ids: list[int], *, kind: str, pool: Pool,
                 title: str, body: str, dedupe_key: str) -> list[Notification]:
    created = []
    for user_id in user_ids:
        note = create_notification(db, user_id, kind=kind, title=title, body=body,
                                   pool_id=pool.id, dedupe_key=dedupe_key)
        if note is not None:
            created.append(note)
    return created


def run_pool_alerts(db: Session, now: datetime | None = None) -> list[Notification]:
    """MOQ at 80% and 95%, and deadline reminders at 48, 24 and 2 hours before the end."""
    now = now or datetime.now(timezone.utc)
    pools = (
        db.query(Pool)
        .filter(Pool.deadline_date >= (now.date() - timedelta(days=1)).isoformat())
        .all()
    )
    totals = _pool_totals(db, [pool.id for pool in pools])
    created: list[Notification] = []
    for pool in pools:
        ends_at = deadline_end(pool)
        if ends_at <= now:
            continue  # closed pools get no more alerts
        members = _member_ids(db, pool.id)
        total = totals.get(pool.id, 0)
        percent = 100 * total / pool.goal if pool.goal else 0

        for milestone in MOQ_MILESTONES:
            if percent >= milestone:
                created += _notify_many(
                    db, members, kind=f"moq_{milestone}", pool=pool,
                    title=f"{pool.name} is {milestone}% to MOQ",
                    body=f"{total} of {pool.goal} units requested so far.",
                    dedupe_key=f"moq_{milestone}:{pool.id}",
                )

        hours_left = (ends_at - now).total_seconds() / 3600
        for hours in DEADLINE_HOURS:
            if hours_left <= hours:
                created += _notify_many(
                    db, members, kind=f"deadline_{hours}h", pool=pool,
                    title=f"{pool.name}: deadline in {hours} hours",
                    body=f"{max(0, pool.goal - total)} units still needed.",
                    dedupe_key=f"deadline_{hours}h:{pool.id}",
                )
    return created


def run_quote_alerts(db: Session) -> list[Notification]:
    """Tell members when the owner adds a new supplier quote. The first run only sets a starting point."""
    newest = db.query(func.max(Quote.id)).scalar() or 0
    state = db.get(JobState, QUOTE_WATERMARK)
    if state is None:
        # First run: do not alert about quotes that already existed.
        db.add(JobState(key=QUOTE_WATERMARK, value=str(newest)))
        return []

    quotes = db.query(Quote).filter(Quote.id > int(state.value)).order_by(Quote.id).all()
    created: list[Notification] = []
    for quote in quotes:
        pool = db.get(Pool, quote.pool_id)
        if pool is None:
            continue
        created += _notify_many(
            db, _member_ids(db, pool.id, exclude=pool.owner_id), kind="new_quote", pool=pool,
            title=f"New supplier quote for {pool.name}",
            body=f"{quote.supplier_name} quoted a minimum order of {quote.moq} units.",
            dedupe_key=f"quote:{quote.id}",
        )
    if quotes:
        state.value = str(quotes[-1].id)
    return created


def copy_pool(db: Session, source: Pool, *, owner_id: int, deadline: date, quantity: int) -> Pool:
    """Create a new pool with the same details, tiers and the owner's quantity. Attachments are not copied."""
    pool = Pool(
        name=source.name, subtitle=source.subtitle, description=source.description,
        category=source.category, goal=source.goal, deadline_date=deadline.isoformat(),
        location_label=source.location_label, city=source.city, lat=source.lat, lng=source.lng,
        link=source.link, moq_range=source.moq_range, tracking=source.tracking, owner_id=owner_id,
    )
    db.add(pool)
    db.flush()
    for tier in db.query(PoolTier).filter_by(pool_id=source.id).all():
        db.add(PoolTier(pool_id=pool.id, min_qty=tier.min_qty, unit_price=tier.unit_price))
    db.add(Membership(pool_id=pool.id, user_id=owner_id, quantity=quantity, note="", consent=True))
    get_or_create_pool_group(db, pool)
    return pool


def run_recurring_orders(db: Session, today: date | None = None) -> int:
    """Create the next copy of each recurring order that is due. Returns how many were created."""
    today = today or date.today()
    due = (
        db.query(RecurringOrder)
        .filter(RecurringOrder.active.is_(True), RecurringOrder.next_run_date <= today.isoformat())
        .all()
    )
    created = 0
    for order in due:
        source = db.get(Pool, order.source_pool_id)
        if source is None:
            order.active = False
            continue
        membership = db.query(Membership).filter_by(pool_id=source.id, user_id=order.user_id).first()
        quantity = membership.quantity if membership else 1
        deadline = today + timedelta(days=order.interval_days)
        copy_pool(db, source, owner_id=order.user_id, deadline=deadline, quantity=quantity)
        order.next_run_date = deadline.isoformat()
        created += 1
    return created
