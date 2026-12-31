"""Request schemas with server-side validation matching the frontend form rules."""
from __future__ import annotations

import base64
import binascii
import re
from datetime import date, datetime
from typing import Literal, Optional
from urllib.parse import urlparse

from pydantic import ConfigDict, BaseModel, EmailStr, Field, field_validator, model_validator

from .core.cities import city_from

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
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class OtpRequestIn(BaseModel):
    email: EmailStr


class OtpVerifyIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=8, pattern=r"^\d{4,8}$")


class PasswordResetIn(BaseModel):
    email: EmailStr


class PasswordResetConfirmIn(BaseModel):
    token: str = Field(min_length=16, max_length=200)
    newPassword: str = Field(min_length=8, max_length=128)


class PasswordChangeIn(BaseModel):
    currentPassword: str = Field(min_length=1, max_length=128)
    newPassword: str = Field(min_length=8, max_length=128)


class PhoneStartIn(BaseModel):
    phone: str = Field(min_length=7, max_length=40, pattern=r"^\+?[0-9\s\-()]{7,40}$")


class PhoneConfirmIn(BaseModel):
    code: str = Field(min_length=4, max_length=8, pattern=r"^\d{4,8}$")


class ProfilePatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=40)
    location: Optional[str] = Field(default=None, max_length=255)
    bio: Optional[str] = Field(default=None, max_length=2000)
    emailVerified: Optional[bool] = None
    phoneVerified: Optional[bool] = None
    avatar: Optional[str] = Field(default=None, max_length=700_000)

    @field_validator("avatar")
    @classmethod
    def check_avatar(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if value == "":
            return ""
        if not re.match(r"^data:image/(jpeg|png|webp);base64,", value):
            raise ValueError("Avatar must be a JPEG, PNG or WebP image.")
        encoded = value.split(",", 1)[1]
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ValueError("Avatar image data is invalid.") from exc
        if len(raw) > 512 * 1024:
            raise ValueError("Avatar image is too large.")
        if not (raw.startswith(b"\xff\xd8\xff") or raw.startswith(b"\x89PNG\r\n\x1a\n") or raw.startswith(b"RIFF")):
            raise ValueError("Avatar content does not match its image type.")
        return value


class NotificationSettingsIn(BaseModel):
    milestones: bool = True
    buyerMessages: bool = True
    sellerMessages: bool = True
    publicPosts: bool = True


class DisputeIn(BaseModel):
    poolId: Optional[str] = None
    poolName: Optional[str] = Field(default=None, max_length=180)
    type: str = Field(min_length=3, max_length=100)
    description: str = Field(min_length=20, max_length=1500)


class PoolTierIn(BaseModel):
    minQty: int = Field(ge=1, le=100000)
    unitPrice: float = Field(gt=0, le=1_000_000)


class UploadIn(BaseModel):
    filename: str = Field(min_length=1, max_length=500)
    size: int


class PoolDataIn(BaseModel):
    """Pool fields sent either as JSON or as the `data` field of a multipart request."""

    model_config = ConfigDict(str_strip_whitespace=True)  # spaces alone are not a value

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
    uploadIds: list[str] = Field(default_factory=list, max_length=8)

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
        self.city = city_from(self.locationLabel) or self.city or self.locationLabel.split(",")[0].strip()[:100]
        if not any(ch.isalnum() for ch in self.name):
            raise ValueError("Product name must contain letters or numbers.")
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Latitude and longitude must be provided together.")
        if len(set(self.uploadIds)) != len(self.uploadIds):
            raise ValueError("The same upload is listed twice.")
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
    # The frontend collects consent but does not currently send it; None means
    # "not transmitted", which must never be recorded as an explicit consent.
    consent: Optional[bool] = None


class TierIn(BaseModel):
    minQty: int = Field(gt=0, le=1_000_000)
    unitPrice: float = Field(gt=0, le=1_000_000)


class QuoteIn(BaseModel):
    supplierName: str = Field(min_length=2, max_length=180)
    moq: int = Field(gt=0, le=1_000_000)
    shipping: float = Field(default=0, ge=0, le=100_000_000)
    taxPercent: float = Field(default=0, ge=0, le=100)
    expiresAt: Optional[str] = None
    individualUnitPrice: Optional[float] = Field(default=None, gt=0, le=1_000_000)
    tiers: list[TierIn] = Field(min_length=1, max_length=10)

    @field_validator("expiresAt")
    @classmethod
    def check_expiry_format(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None
        try:
            if len(value) == 10:
                date.fromisoformat(value)
            else:
                datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Quote expiry must be an ISO date or datetime.") from exc
        return value

    @model_validator(mode="after")
    def check_tiers(self) -> "QuoteIn":
        self.supplierName = self.supplierName.strip()
        ordered = sorted(self.tiers, key=lambda t: t.minQty)
        for i, tier in enumerate(ordered):
            if i and ordered[i - 1].minQty == tier.minQty:
                raise ValueError("Each price tier needs a different quantity.")
            if i and tier.unitPrice > ordered[i - 1].unitPrice:
                raise ValueError("Unit price should not rise as quantity grows.")
        self.tiers = ordered
        return self


class ConversationIn(BaseModel):
    kind: str = "private"
    poolId: Optional[int] = None
    title: str = "Conversation"
    participantIds: list[int] = []


class MessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
