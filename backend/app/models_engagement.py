"""Tables for Part 7: in-app notifications, delivery channels, sharing, referrals,
recurring orders and background job state."""
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base
from .models import now_utc


class Notification(Base):
    __tablename__ = "notifications"
    # The same alert is stored once per user, even if the job runs again.
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key", name="uq_notification_dedupe"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(180))
    body: Mapped[str] = mapped_column(Text, default="", server_default="")
    pool_id: Mapped[int | None] = mapped_column(ForeignKey("pools.id"), nullable=True)
    dedupe_key: Mapped[str] = mapped_column(String(120))
    read: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    emailed: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class NotificationChannel(Base):
    """One row per user and channel: in_app, email, telegram or push."""
    __tablename__ = "notification_channels"
    __table_args__ = (UniqueConstraint("user_id", "channel", name="uq_notification_channel"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    channel: Mapped[str] = mapped_column(String(20))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    target: Mapped[str | None] = mapped_column(String(255), nullable=True)  # e.g. Telegram chat ID


class PushSubscription(Base):
    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    endpoint: Mapped[str] = mapped_column(String(500), unique=True)
    keys_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class PoolShare(Base):
    """A shareable link to a pool, created by a member. `clicks` counts how often it was opened."""
    __tablename__ = "pool_shares"

    id: Mapped[int] = mapped_column(primary_key=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("pools.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token: Mapped[str] = mapped_column(String(32), unique=True)
    clicks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ReferralCode(Base):
    __tablename__ = "referral_codes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    code: Mapped[str] = mapped_column(String(16), unique=True)


class Referral(Base):
    """Who brought a user in (first touch only). pool_id is set when a pool share link was used."""
    __tablename__ = "referrals"

    id: Mapped[int] = mapped_column(primary_key=True)
    referrer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    referred_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    pool_id: Mapped[int | None] = mapped_column(ForeignKey("pools.id"), nullable=True)
    source: Mapped[str] = mapped_column(String(20))  # "invite" or "pool_share"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class RecurringOrder(Base):
    """Repeats a pool request every `interval_days`. next_run_date is YYYY-MM-DD."""
    __tablename__ = "recurring_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    source_pool_id: Mapped[int] = mapped_column(ForeignKey("pools.id"))
    interval_days: Mapped[int] = mapped_column(Integer)
    next_run_date: Mapped[str] = mapped_column(String(10))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class JobState(Base):
    """Small key-value store for background jobs, such as the last quote already checked."""
    __tablename__ = "job_state"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(255))
