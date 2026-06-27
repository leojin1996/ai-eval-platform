from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func

from app.api.deps import get_session, require_admin
from app.auth.security import hash_password
from app.auth.service import user_out
from app.db.models import User

router = APIRouter()


class UserCreateIn(BaseModel):
    username: str
    password: str
    is_admin: bool = False
    is_active: bool = True


class UserUpdateIn(BaseModel):
    password: str | None = None
    is_admin: bool | None = None
    is_active: bool | None = None


def _active_admin_count(session) -> int:
    return int(
        session.query(func.count(User.id))
        .filter(User.is_admin.is_(True), User.is_active.is_(True))
        .scalar()
        or 0
    )


def _safe_user(user: User) -> dict:
    return {
        **user_out(user),
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


@router.get("/users")
def list_users(_admin: User = Depends(require_admin), session=Depends(get_session)):
    return [_safe_user(user) for user in session.query(User).order_by(User.id.asc()).all()]


@router.post("/users")
def create_user(body: UserCreateIn, _admin: User = Depends(require_admin), session=Depends(get_session)):
    username = body.username.strip()
    if not username:
        raise HTTPException(422, "username is required")
    if not body.password:
        raise HTTPException(422, "password is required")
    if session.query(User).filter(User.username == username).one_or_none() is not None:
        raise HTTPException(400, "username already exists")

    user = User(
        username=username,
        password_hash=hash_password(body.password),
        is_admin=body.is_admin,
        is_active=body.is_active,
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return _safe_user(user)


@router.patch("/users/{user_id}")
def update_user(user_id: int, body: UserUpdateIn, _admin: User = Depends(require_admin), session=Depends(get_session)):
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(404, "user not found")

    next_is_admin = user.is_admin if body.is_admin is None else body.is_admin
    next_is_active = user.is_active if body.is_active is None else body.is_active
    if user.is_admin and user.is_active and (not next_is_admin or not next_is_active):
        if _active_admin_count(session) <= 1:
            raise HTTPException(400, "cannot disable or demote the last active admin")

    if body.password is not None:
        if not body.password:
            raise HTTPException(422, "password cannot be empty")
        user.password_hash = hash_password(body.password)
    if body.is_admin is not None:
        user.is_admin = body.is_admin
    if body.is_active is not None:
        user.is_active = body.is_active

    session.commit()
    session.refresh(user)
    return _safe_user(user)
