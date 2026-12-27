"""Account profile and persistent notification settings helpers."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import User
from ..schemas import NotificationSettingsIn, ProfilePatch


def settings_payload(user: User) -> dict:
    return {
        "milestones": user.settings_milestones,
        "buyerMessages": user.settings_buyer_messages,
        "sellerMessages": user.settings_seller_messages,
        "publicPosts": user.settings_public_posts,
        "emailSummaries": user.settings_email_summaries,
    }


def apply_settings(db: Session, user: User, data: NotificationSettingsIn) -> dict:
    user.settings_milestones = data.milestones
    user.settings_buyer_messages = data.buyerMessages
    user.settings_seller_messages = data.sellerMessages
    user.settings_public_posts = data.publicPosts
    if data.emailSummaries is not None:  # older clients do not send it
        user.settings_email_summaries = data.emailSummaries
    db.commit()
    db.refresh(user)
    return settings_payload(user)


def apply_profile_patch(db: Session, user: User, data: ProfilePatch) -> User:
    """Apply supported profile fields with server-enforced verification rules."""
    fields = data.model_dump(exclude_unset=True)
    email = fields.pop("email", None)
    email_verified = fields.pop("emailVerified", None)
    phone_verified = fields.pop("phoneVerified", None)
    phone = fields.get("phone")

    if email is not None and email.lower() != user.email:
        existing = db.query(User).filter(User.email == email.lower(), User.id != user.id).first()
        if existing:
            raise HTTPException(409, "An account with this email already exists")
        user.email = email.lower()
        user.email_verified = False  # email changes always require re-verification

    if "phone" in fields and phone != user.phone:
        user.phone_verified = False

    # Clients may only reset verification to False; they can never grant it.
    if email_verified is False:
        user.email_verified = False
    if phone_verified is False:
        user.phone_verified = False

    for key, value in fields.items():
        setattr(user, key, value)

    db.commit()
    db.refresh(user)
    return user
