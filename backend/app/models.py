from datetime import datetime, timezone
from sqlalchemy import JSON, BigInteger, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base

def now_utc():
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    avatar: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    phone_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    storage_limit_mb: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = default
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    settings_milestones: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    settings_buyer_messages: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    settings_seller_messages: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    settings_public_posts: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

class Pool(Base):
    __tablename__ = "pools"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    subtitle: Mapped[str] = mapped_column(String(255), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(80), default="Other")
    goal: Mapped[int] = mapped_column(Integer)
    deadline_date: Mapped[str] = mapped_column(String(10))
    location_label: Mapped[str] = mapped_column(String(255), default="")
    city: Mapped[str] = mapped_column(String(100), default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    link: Mapped[str] = mapped_column(String(500), default="", server_default="")
    moq_range: Mapped[str] = mapped_column(String(20), default="ask", server_default="ask")
    tracking: Mapped[str] = mapped_column(
        String(80), default="Community updates", server_default="Community updates"
    )
    thumb: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str | None] = mapped_column(String(20), nullable=True, default="Gathering")
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    completed_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    owner = relationship("User")
    tiers = relationship("PoolTier", back_populates="pool", cascade="all, delete-orphan")
    attachments = relationship("PoolAttachment", back_populates="pool", cascade="all, delete-orphan")


class PoolTier(Base):
    __tablename__ = "pool_tiers"
    __table_args__ = (UniqueConstraint("pool_id", "min_qty", name="uq_pool_tier"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("pools.id"))
    min_qty: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[float] = mapped_column(Float)
    pool = relationship("Pool", back_populates="tiers")


class PoolAttachment(Base):
    __tablename__ = "pool_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("pools.id"))
    filename: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(100))
    storage_name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    pool = relationship("Pool", back_populates="attachments")

class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("pool_id", "user_id", name="uq_pool_member"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("pools.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    consent: Mapped[bool] = mapped_column(Boolean, default=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    user = relationship("User")
    pool = relationship("Pool")

class Quote(Base):
    __tablename__ = "quotes"
    id: Mapped[int] = mapped_column(primary_key=True)
    pool_id: Mapped[int] = mapped_column(ForeignKey("pools.id"))
    supplier_name: Mapped[str] = mapped_column(String(180))
    moq: Mapped[int] = mapped_column(Integer)
    shipping: Mapped[float] = mapped_column(Float, default=0)
    tax_percent: Mapped[float] = mapped_column(Float, default=0)
    expires_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    individual_unit_price: Mapped[float | None] = mapped_column(Float, nullable=True)

class QuoteTier(Base):
    __tablename__ = "quote_tiers"
    __table_args__ = (UniqueConstraint("quote_id", "min_qty", name="uq_quote_tier"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    quote_id: Mapped[int] = mapped_column(ForeignKey("quotes.id"))
    min_qty: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[float] = mapped_column(Float)

class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("key", name="uq_conversation_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20), default="private")
    pool_id: Mapped[int | None] = mapped_column(ForeignKey("pools.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(180), default="Conversation")
    # Logical key for frontend-compatible IDs: group:<pool>, org:<pool>:<user>, support:<user>
    key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    scope_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_conversations_scope_user"), nullable=True
    )

class ConversationMember(Base):
    __tablename__ = "conversation_members"
    __table_args__ = (UniqueConstraint("conversation_id", "user_id", name="uq_conversation_member"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    last_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class SupportDispute(Base):
    __tablename__ = "support_disputes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    pool_id: Mapped[int | None] = mapped_column(ForeignKey("pools.id"), nullable=True)
    pool_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    type: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Submitted", server_default="Submitted")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    user = relationship("User")


class Event(Base):
    """Product analytics. No foreign keys: history must outlive the rows it describes."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), index=True)
    user_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    pool_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    properties: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class AuditLog(Base):
    """Who did what. Append-only on PostgreSQL (see migration 0004)."""
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    action: Mapped[str] = mapped_column(String(80))
    actor_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    entity_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class Upload(Base):
    """A file being uploaded, or uploaded and not yet attached to a pool."""
    __tablename__ = "uploads"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    size: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(String(100))
    key: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(10))  # pending | ready
    expires_at: Mapped[int] = mapped_column(BigInteger)  # Unix seconds
