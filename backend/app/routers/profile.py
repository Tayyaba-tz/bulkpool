"""Profile, account settings and phone verification routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NotificationSettingsIn, ProfilePatch
from ..security import current_user
from ..services.accounts import apply_profile_patch, apply_settings
from .auth import user_payload

router = APIRouter(tags=["Profile"])


@router.get("/me")
def get_me(user=Depends(current_user)):
    return user_payload(user)


@router.patch("/me")
def patch_me(data: ProfilePatch, user=Depends(current_user), db: Session = Depends(get_db)):
    updated = apply_profile_patch(db, user, data)
    return user_payload(updated)


@router.delete("/me")
def delete_me(user=Depends(current_user), db: Session = Depends(get_db)):
    """Soft deactivate; historical pools/orders remain intact for other members."""
    user.active = False
    db.commit()
    return {"message": "Account deactivated"}


@router.put("/me/settings")
def settings(data: NotificationSettingsIn, user=Depends(current_user), db: Session = Depends(get_db)):
    saved = apply_settings(db, user, data)
    return {"message": "Settings saved", "settings": saved}


@router.post("/me/verification/phone")
def phone_start(payload: dict, user=Depends(current_user)):
    raise HTTPException(501, "Phone OTP provider is not configured yet")


@router.post("/me/verification/phone/confirm")
def phone_confirm(payload: dict, user=Depends(current_user)):
    raise HTTPException(501, "Phone OTP provider is not configured yet")
