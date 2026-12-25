"""Profile, account settings and phone verification routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas import NotificationSettingsIn, ProfilePatch
from ..security import current_user
from ..services.accounts import apply_profile_patch, apply_settings
from ..services.activity import write_audit
from .auth import user_payload

router = APIRouter(tags=["Profile"])


@router.get("/me")
def get_me(user=Depends(current_user)):
    return user_payload(user)


@router.patch("/me")
def patch_me(data: ProfilePatch, user=Depends(current_user), db: Session = Depends(get_db)):
    # Field names only, never values. Saved by the commit inside apply_profile_patch.
    write_audit(db, "user.profile_updated", actor_id=user.id, entity_type="user",
                entity_id=user.id, fields=sorted(data.model_fields_set))
    updated = apply_profile_patch(db, user, data)
    return user_payload(updated)


@router.delete("/me")
def delete_me(user=Depends(current_user), db: Session = Depends(get_db)):
    """Soft deactivate; historical pools/orders remain intact for other members."""
    user.active = False
    write_audit(db, "user.deactivated", actor_id=user.id, entity_type="user", entity_id=user.id)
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
