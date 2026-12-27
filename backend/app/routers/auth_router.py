from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from .. import auth, login_throttle, schemas, security_log
from ..database import get_db

router = APIRouter(prefix="/auth", tags=["Auth"])
limiter = Limiter(key_func=get_remote_address)


@router.post("/login", response_model=schemas.Token)
@limiter.limit("5/minute")
def login(request: Request, form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    # Failures are also counted per username across IPs (app/login_throttle.py);
    # the same answer whether or not the username exists.
    identifier = form_data.username.strip().lower()
    ip = security_log.client_ip(request.scope)
    try:
        login_throttle.ensure_not_blocked(db, "staff", identifier)
    except HTTPException:
        security_log.event("login.blocked", warning=True, actor="staff", subject=security_log.fingerprint(identifier), ip=ip)
        raise
    user = auth.authenticate_user(db, form_data.username, form_data.password)
    if not user:
        login_throttle.record_failure(db, "staff", identifier)
        security_log.event("login.failed", warning=True, actor="staff", subject=security_log.fingerprint(identifier), ip=ip)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="اسم المستخدم أو كلمة المرور غير صحيحة",
        )
    login_throttle.record_success(db, "staff", identifier)
    security_log.event("login.succeeded", actor="staff", user=user.username, role=user.role, ip=ip)
    access_token = auth.create_access_token(data={"sub": user.username})
    return {"access_token": access_token, "token_type": "bearer", "role": user.role, "permissions": user.permission_list}


@router.get("/me", response_model=schemas.StaffMe)
def me(user=Depends(auth.get_current_user)):
    """Who is signed in and what they may open (the UI re-reads this on load,
    so a role change takes effect without signing in again)."""
    return user
