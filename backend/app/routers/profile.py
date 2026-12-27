"""Profile, account settings, password change and phone verification routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..core import config
from ..core.sms import get_sms_provider
from ..database import get_db
from ..schemas import (
    NotificationSettingsIn,
    PasswordChangeIn,
    PhoneConfirmIn,
    PhoneStartIn,
    ProfilePatch,
)
from ..security import active_session, current_user
from ..services import auth as auth_service
from ..services import rate_limit
from ..services.accounts import apply_profile_patch, apply_settings
from ..services.activity import write_audit
from .auth import user_payload

router = APIRouter(tags=["Profile"])

SMS_NOT_CONFIGURED = (
    "Phone verification is not configured. Set SMS_PROVIDER=twilio and "
    "TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER to enable it."
)


@router.get("/me")
def get_me(user=Depends(current_user)):
    return user_payload(user)


@router.patch("/me")
def patch_me(
    data: ProfilePatch,
    request: Request,
    user=Depends(current_user),
    session=Depends(active_session),
    db: Session = Depends(get_db),
):
    old_email, old_phone = user.email, user.phone
    # Field names only, never values. Saved by the commit inside apply_profile_patch.
    write_audit(db, "user.profile_updated", actor_id=user.id, entity_type="user",
                entity_id=user.id, fields=sorted(data.model_fields_set))
    updated = apply_profile_patch(db, user, data)
    fields = data.model_dump(exclude_unset=True)
    email_changed = "email" in fields and str(fields["email"]).lower() != old_email
    phone_changed = "phone" in fields and fields["phone"] != old_phone
    if email_changed or phone_changed:
        auth_service.revoke_all_sessions(db, user.id, except_session_id=session.id)
    return user_payload(updated)


@router.post("/me/password")
def change_password(
    data: PasswordChangeIn,
    user=Depends(current_user),
    session=Depends(active_session),
    db: Session = Depends(get_db),
):
    auth_service.change_password(db, user, data.currentPassword, data.newPassword, session.id)
    write_audit(db, "user.password_changed", actor_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    return {"message": "Password changed. Other sessions were revoked."}


@router.delete("/me")
def delete_me(user=Depends(current_user), db: Session = Depends(get_db)):
    """Soft deactivate; revoke all sessions while keeping historical group data intact."""
    user.active = False
    write_audit(db, "user.deactivated", actor_id=user.id, entity_type="user", entity_id=user.id)
    db.commit()
    auth_service.revoke_all_sessions(db, user.id)
    return {"message": "Account deactivated"}


@router.put("/me/settings")
def settings(data: NotificationSettingsIn, user=Depends(current_user), db: Session = Depends(get_db)):
    saved = apply_settings(db, user, data)
    return {"message": "Settings saved", "settings": saved}


@router.post("/me/verification/phone")
def phone_start(
    data: PhoneStartIn,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    s = config.settings
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("phone_req_ip", auth_service.client_ip(request)), 10, 900
    )
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("phone_req_user", str(user.id)), 5, 3600
    )
    provider = get_sms_provider()
    if provider is None:
        raise HTTPException(501, SMS_NOT_CONFIGURED)
    phone = data.phone.strip()
    user.phone = phone  # stored unverified; phone_verified only changes on successful confirmation
    user.phone_verified = False
    db.commit()
    try:
        auth_service.request_phone_otp(db, user, phone, provider)
    except Exception as exc:
        raise HTTPException(503, "SMS delivery failed. Please try again later.") from exc
    return {"message": "If the number is valid, a verification code has been sent."}


@router.post("/me/verification/phone/confirm")
def phone_confirm(
    data: PhoneConfirmIn,
    request: Request,
    user=Depends(current_user),
    db: Session = Depends(get_db),
):
    rate_limit.check_rate_limit(
        db, rate_limit.scope_key("phone_verify_user", str(user.id)), 8, 900
    )
    if get_sms_provider() is None:
        raise HTTPException(501, SMS_NOT_CONFIGURED)
    if user.phone is None:
        raise HTTPException(400, "Request a code for your phone number first.")
    updated = auth_service.confirm_phone_otp(db, user, user.phone, data.code)
    return {"message": "Phone number verified", "phone": updated.phone}
