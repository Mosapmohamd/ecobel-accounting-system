"""Settings → Staff: admins add, change and remove the accounts that sign in
to this dashboard. Admin only (a test checks every router has exactly one role
check). Accounts are the `users` table; nothing here changes the schema.

Roles: "admin" (everything), "orders" (website orders + returns, can edit
them) and "viewer" (READ-ONLY on the pages ticked for the account —
auth.SECTION_READS). Only an admin edits data; managing accounts stays
admin-only and can't be delegated.

Rules that keep the system from locking itself out:
  * the last admin can't be demoted or deleted;
  * an admin can't delete their own account or change their own role (ask
    another admin) — a password reset for yourself is fine.
A deleted account stops working at once (sessions are looked up on every call).
A password reset does NOT end sessions already signed in with the old password
(they expire in 24 h); delete and re-create the account to force that.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from .. import auth, models, schemas
from ..database import get_db

router = APIRouter(prefix="/staff", tags=["Staff accounts"], dependencies=[Depends(auth.require_admin)])


def _get(db: Session, user_id: str) -> models.User:
    user = db.get(models.User, user_id)
    if not user:
        raise HTTPException(404, "الحساب غير موجود")
    return user


def _admin_count(db: Session) -> int:
    return db.query(models.User).filter(models.User.role == "admin").count()


@router.get("/", response_model=List[schemas.StaffAccountOut])
def list_accounts(db: Session = Depends(get_db)):
    return db.query(models.User).order_by(models.User.created_at, models.User.username).all()


@router.post("/", response_model=schemas.StaffAccountOut, status_code=201)
def create_account(payload: schemas.StaffAccountCreate, db: Session = Depends(get_db)):
    taken = db.query(models.User).filter(func.lower(models.User.username) == payload.username.lower()).first()
    if taken:
        raise HTTPException(400, "اسم المستخدم ده مستخدم بالفعل")
    user = models.User(
        username=payload.username,
        hashed_password=auth.hash_password(payload.password),
        full_name=payload.full_name,
        role=payload.role,
        permissions=",".join(payload.permissions),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.patch("/{user_id}", response_model=schemas.StaffAccountOut)
def update_account(
    user_id: str,
    payload: schemas.StaffAccountUpdate,
    me: models.User = Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    user = _get(db, user_id)
    changes = payload.model_dump(exclude_unset=True)
    new_role = changes.get("role")
    if new_role is not None and new_role != user.role:
        if user.id == me.id:
            raise HTTPException(400, "مينفعش تغيّر صلاحية حسابك — اطلب من إداري تاني")
        if user.role == "admin" and _admin_count(db) <= 1:
            raise HTTPException(400, "ده آخر حساب إدارة — لازم يفضل حساب إدارة واحد على الأقل")
    role = changes.get("role", user.role)
    pages = changes.get("permissions", user.permission_list) if role == "viewer" else []
    if role == "viewer" and not pages:
        raise HTTPException(400, "اختار صفحة واحدة على الأقل للحساب ده")
    if "full_name" in changes:
        user.full_name = changes["full_name"]
    user.role = role
    user.permissions = ",".join(pages)
    db.commit()
    db.refresh(user)
    return user


@router.post("/{user_id}/password", status_code=204)
def reset_password(user_id: str, payload: schemas.StaffPasswordReset, db: Session = Depends(get_db)):
    user = _get(db, user_id)
    user.hashed_password = auth.hash_password(payload.password)
    db.commit()


@router.delete("/{user_id}", status_code=204)
def delete_account(user_id: str, me: models.User = Depends(auth.get_current_user), db: Session = Depends(get_db)):
    user = _get(db, user_id)
    if user.id == me.id:
        raise HTTPException(400, "مينفعش تمسح حسابك")
    if user.role == "admin" and _admin_count(db) <= 1:
        raise HTTPException(400, "ده آخر حساب إدارة — لازم يفضل حساب إدارة واحد على الأقل")
    db.delete(user)
    db.commit()
