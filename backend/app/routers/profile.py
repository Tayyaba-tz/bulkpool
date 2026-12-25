from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..schemas import ProfilePatch
from ..security import current_user
from .auth import user_payload

router = APIRouter(tags=["Profile"])

@router.get("/me")
def get_me(user=Depends(current_user)):
    return user_payload(user)

@router.patch("/me")
def patch_me(data: ProfilePatch, user=Depends(current_user), db: Session = Depends(get_db)):
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(user, key, value)
    db.commit(); db.refresh(user)
    return user_payload(user)

@router.delete("/me")
def delete_me(user=Depends(current_user), db: Session = Depends(get_db)):
    user.active = False
    db.commit()
    return {"message": "Account deactivated"}

@router.put("/me/settings")
def settings(payload: dict, user=Depends(current_user)):
    return {"message": "Settings accepted", "settings": payload}

@router.post("/me/verification/phone")
def phone_start(payload: dict, user=Depends(current_user)):
    raise HTTPException(501, "Phone OTP provider is not configured yet")

@router.post("/me/verification/phone/confirm")
def phone_confirm(payload: dict, user=Depends(current_user)):
    raise HTTPException(501, "Phone OTP provider is not configured yet")
