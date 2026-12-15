import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
import jwt
from jwt import PyJWTError
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from . import models
from .database import get_db, DATABASE_URL

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    if DATABASE_URL.startswith("sqlite"):
        # Local SQLite (development/tests) only: a random key per process.
        # Never a fixed string in source — anyone can read that, so it
        # could be used to sign valid tokens. Sessions end on restart.
        SECRET_KEY = secrets.token_urlsafe(32)
    else:
        # Any non-SQLite DATABASE_URL means a real (likely production)
        # database is configured — refuse to start rather than silently
        # sign tokens with a secret an attacker could read from the
        # public source code.
        raise RuntimeError(
            "SECRET_KEY environment variable must be set when DATABASE_URL "
            "points at a real database. Refusing to start with no secret "
            "configured — set SECRET_KEY in your environment/.env."
        )
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24h — single internal team, no need for short sessions

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    # Every token this service issues is a staff token, and get_current_user
    # accepts nothing else — so a token from another service that happens to
    # share the signing key (e.g. a storefront customer token) is never a
    # staff session, whatever its "sub" says.
    to_encode.setdefault("type", "staff")
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


# Checked when there's no such user, so a miss takes as long as a wrong
# password — response time doesn't reveal which usernames exist.
_NO_ACCOUNT_HASH = pwd_context.hash("no-such-account")


def authenticate_user(db: Session, username: str, password: str) -> Optional[models.User]:
    user = db.query(models.User).filter(models.User.username == username).first()
    if user is None:
        verify_password(password, _NO_ACCOUNT_HASH)
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def get_current_user(request: Request, token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> models.User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="بيانات الدخول غير صحيحة أو الجلسة منتهية",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "staff":
            raise credentials_exception
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except PyJWTError:
        raise credentials_exception

    user = db.query(models.User).filter(models.User.username == username).first()
    if user is None:
        raise credentials_exception
    request.state.staff_user = user.username  # for the audit log (app/security_log.py)
    return user


STAFF_ROLES = ("admin", "orders")


def _require_roles(*roles: str):
    """A dependency that lets the request through only for staff whose role is
    one of `roles`. Every router uses one of the two below (a test checks that
    no route is left with sign-in alone)."""

    def check(user: models.User = Depends(get_current_user)) -> models.User:
        if user.role not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="حسابك مش مسموح له بالصفحة دي")
        return user

    return check


# Everything except website orders: products, stock, finance, reports, store settings.
require_admin = _require_roles("admin")
# Website orders, their status history and returns.
require_orders = _require_roles("admin", "orders")
