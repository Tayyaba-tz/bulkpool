from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..schemas import SignupIn, LoginIn
from ..security import hash_password, verify_password, create_token, current_user

router = APIRouter(prefix="/auth", tags=["Authentication"])

def user_payload(user):
    return {"id": user.id, "name": user.name, "email": user.email, "phone": user.phone,
            "location": user.location, "bio": user.bio, "avatar": None,
            "emailVerified": user.email_verified, "phoneVerified": False,
            "memberSince": user.created_at.isoformat(), "settings": {
                "milestones": True, "buyerMessages": True, "sellerMessages": True, "publicPosts": True}}

@router.post("/signup")
def signup(data: SignupIn, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists")
    user = User(name=data.name.strip(), email=email, password_hash=hash_password(data.password))
    db.add(user); db.commit(); db.refresh(user)
    return {"token": create_token(user.id), "user": user_payload(user)}

@router.post("/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == data.email.strip().lower()).first()
    if not user or not user.active or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    return {"token": create_token(user.id), "user": user_payload(user)}

@router.post("/logout")
def logout(user=Depends(current_user)):
    return {"message": "Logged out. Discard the bearer token on the client."}

@router.post("/otp/request")
def otp_request():
    raise HTTPException(501, "Email OTP is not configured yet")

@router.post("/otp/verify")
def otp_verify():
    raise HTTPException(501, "Email OTP is not configured yet")

@router.post("/password/reset")
def password_reset():
    raise HTTPException(501, "Password reset email is not configured yet")
