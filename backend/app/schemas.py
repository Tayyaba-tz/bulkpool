"""Request schemas with server-side validation matching the frontend form rules."""
from __future__ import annotations

from datetime import date
from typing import Literal, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator, model_validator

CATEGORIES = ("Electronics", "Home & Living", "Office", "Packaging", "Other")
MOQ_RANGES = ("ask", "1-9", "10-49", "50-99", "100-249", "250-499", "500+")
TRACKING = (
    "Community updates",
    "Supplier-provided updates",
    "Organizer updates",
    "Not decided yet",
)


class SignupIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str
    password: str


class ProfilePatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    phone: Optional[str] = Field(default=None, max_length=40)
    location: Optional[str] = Field(default=None, max_length=255)
    bio: Optional[str] = Field(default=None, max_length=2000)


class PoolTierIn(BaseModel):
    minQty: int = Field(ge=1, le=100000)
    unitPrice: float = Field(gt=0, le=1_000_000)


class PoolDataIn(BaseModel):
    """Pool fields sent either as JSON or as the `data` field of a multipart request."""

    name: str = Field(min_length=3, max_length=100)
    description: str = Field(min_length=10, max_length=1000)
    subtitle: str = Field(default="", max_length=90)
    link: str = Field(default="", max_length=500)
    cat: Literal[*CATEGORIES] = "Other"
    qty: int = Field(default=1, ge=1, le=100000)
    moqRange: Literal[*MOQ_RANGES] = "ask"
    goal: int = Field(ge=1, le=100000)
    tiers: list[PoolTierIn] = Field(default_factory=list, max_length=6)
    locationLabel: str = Field(min_length=2, max_length=255)
    city: str = Field(default="", max_length=100)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lng: Optional[float] = Field(default=None, ge=-180, le=180)
    deadlineDate: date
    tracking: Literal[*TRACKING] = "Community updates"

    @field_validator("link")
    @classmethod
    def check_link(cls, value: str) -> str:
        value = value.strip()
        if value:
            parsed = urlparse(value)
            if parsed.scheme not in ("http", "https") or not parsed.netloc:
                raise ValueError("Enter a full link starting with http:// or https://")
        return value

    @model_validator(mode="after")
    def derive_and_check(self) -> "PoolDataIn":
        self.name = self.name.strip()
        self.description = self.description.strip()
        self.locationLabel = self.locationLabel.strip()
        if not self.subtitle:
            first_sentence = self.description.split(".", 1)[0].strip()
            self.subtitle = (first_sentence[:90] or self.name[:90])
        if not self.city:
            self.city = self.locationLabel.split(",")[0].strip()[:100]
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Latitude and longitude must be provided together.")
        ordered = sorted(self.tiers, key=lambda t: t.minQty)
        for i, tier in enumerate(ordered):
            if i and ordered[i - 1].minQty == tier.minQty:
                raise ValueError("Each price break needs a different quantity.")
            if i and tier.unitPrice > ordered[i - 1].unitPrice:
                raise ValueError("Unit price should not rise as quantity grows.")
        self.tiers = ordered
        return self


class JoinIn(BaseModel):
    quantity: int = Field(gt=0, le=100000)
    note: str = Field(default="", max_length=500)
    consent: bool = True


class TierIn(BaseModel):
    minQty: int = Field(gt=0)
    unitPrice: float = Field(gt=0)


class QuoteIn(BaseModel):
    supplierName: str
    moq: int = Field(gt=0)
    shipping: float = Field(default=0, ge=0)
    taxPercent: float = Field(default=0, ge=0, le=100)
    expiresAt: Optional[str] = None
    individualUnitPrice: Optional[float] = Field(default=None, gt=0)
    tiers: list[TierIn] = Field(min_length=1)


class ConversationIn(BaseModel):
    kind: str = "private"
    poolId: Optional[int] = None
    title: str = "Conversation"
    participantIds: list[int] = []


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
