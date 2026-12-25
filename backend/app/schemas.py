from pydantic import BaseModel, EmailStr, Field
from typing import Optional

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

class PoolIn(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    subtitle: str = ""
    description: str = ""
    cat: str = "Other"
    goal: int = Field(gt=0)
    deadlineDate: str
    locationLabel: str = ""
    city: str = ""
    lat: Optional[float] = None
    lng: Optional[float] = None

class JoinIn(BaseModel):
    quantity: int = Field(gt=0)
    note: str = ""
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
