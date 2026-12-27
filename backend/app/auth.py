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


# Roles create_admin.py can set. "viewer" needs a page list, so it is created
# from Settings → Staff accounts only.
STAFF_ROLES = ("admin", "orders")
ALL_ROLES = STAFF_ROLES + ("viewer",)

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# What a "viewer" may READ, per page the admin ticks (the key is stored in
# users.permissions). The values are router names (app/routers/<name>.py): a
# page also reads from the routers it fills its lists from (a product picker,
# categories…), so those are listed with it. Writes are never allowed to a
# viewer — only an admin changes data. Settings → Integrations and Staff
# accounts are admin-only and not listed here.
SECTION_READS = {
    "dashboard": ("reports", "products"),
    "products": ("products", "categories", "inventory"),
    "categories": ("categories",),
    "b2b": ("b2b", "products"),
    "free_distribution": ("free_distribution", "products"),
    "finance": ("finance",),
    "reports": ("reports", "report_exports"),
    "online_orders": ("online_orders", "order_returns"),
    "merchandising": ("merchandising", "products", "routines"),
    "offers": ("offers", "promotions", "products", "categories", "shipping_rates"),
    "routines": ("routines", "products"),
    "coupons": ("coupons",),
    "shipping_rates": ("shipping_rates",),
    "reviews": ("reviews",),
    "sales_analytics": ("web_analytics",),
}
SECTIONS = tuple(SECTION_READS)


def _forbidden(detail: str = "حسابك مش مسموح له بالصفحة دي"):
    return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=detail)


def _viewer_can_read(user: models.User, request: Request, router: str) -> bool:
    return (
        user.role == "viewer"
        and request.method in SAFE_METHODS
        and any(router in SECTION_READS.get(section, ()) for section in user.permission_list)
    )


def require_admin(user: models.User = Depends(get_current_user)) -> models.User:
    """Admin only (staff accounts, integrations). A test checks that every
    router uses this or one of the checks below, never sign-in alone."""
    if user.role != "admin":
        raise _forbidden()
    return user


def require_read(router: str):
    """A router's dependency: an admin does everything; a "viewer" may only
    READ it, and only if one of their pages includes it. `router` is the
    module name, which the tests compare with the router's file."""

    def check(request: Request, user: models.User = Depends(get_current_user)) -> models.User:
        if user.role == "admin" or _viewer_can_read(user, request, router):
            return user
        if user.role == "viewer" and request.method not in SAFE_METHODS:
            raise _forbidden("حسابك للعرض فقط — مينفعش تعدّل")
        raise _forbidden()

    check.router = router
    return check


def require_orders(request: Request, user: models.User = Depends(get_current_user)) -> models.User:
    """Website orders and their returns: an admin or an "orders" account does
    everything; a "viewer" with the orders page may only read."""
    if user.role in ("admin", "orders") or _viewer_can_read(user, request, "online_orders"):
        return user
    if user.role == "viewer" and request.method not in SAFE_METHODS and "online_orders" in user.permission_list:
        raise _forbidden("حسابك للعرض فقط — مينفعش تعدّل")
    raise _forbidden()
