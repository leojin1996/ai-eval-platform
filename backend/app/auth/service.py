from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.security import hash_password, hash_session_token, new_session_token, verify_password
from app.config import get_settings
from app.db.models import AppSession, User


def _now() -> datetime:
    return datetime.now(timezone.utc)


def user_out(user: User) -> dict:
    return {"id": user.id, "username": user.username, "is_admin": user.is_admin}


def bootstrap_admin(session: Session) -> None:
    if session.query(func.count(User.id)).scalar() != 0:
        return

    settings = get_settings()
    username = (settings.admin_username or "").strip()
    password = settings.admin_password or ""
    if not username or not password:
        return

    session.add(User(username=username, password_hash=hash_password(password), is_admin=True, is_active=True))
    session.commit()


def auth_enabled(session: Session) -> bool:
    """Whether session auth is enforced for protected routes.

    Fail-closed: auth is enforced whenever accounts exist, and also when the
    users table is empty — so a misconfigured deployment locks itself down
    instead of running wide open. The only way to run without auth is the
    explicit ``allow_unauthenticated`` opt-out, intended for local dev.
    """
    bootstrap_admin(session)
    if session.query(func.count(User.id)).scalar():
        return True
    return not get_settings().app_allow_unauthenticated


def authenticate_user(session: Session, username: str, password: str) -> User | None:
    bootstrap_admin(session)
    user = session.query(User).filter(User.username == username.strip()).one_or_none()
    if user is None or not user.is_active:
        return None
    return user if verify_password(password, user.password_hash) else None


def create_session(session: Session, user: User) -> tuple[str, datetime]:
    settings = get_settings()
    token = new_session_token()
    expires_at = _now() + timedelta(days=settings.app_session_days)
    row = AppSession(
        user_id=user.id,
        token_hash=hash_session_token(token, settings.app_session_secret),
        expires_at=expires_at,
    )
    session.add(row)
    session.commit()
    return token, expires_at


def delete_session_token(session: Session, token: str) -> None:
    token_hash = hash_session_token(token, get_settings().app_session_secret)
    row = session.query(AppSession).filter(AppSession.token_hash == token_hash).one_or_none()
    if row is not None:
        session.delete(row)
        session.commit()


def get_user_for_session_token(session: Session, token: str | None) -> User | None:
    if not token:
        return None

    token_hash = hash_session_token(token, get_settings().app_session_secret)
    row = session.query(AppSession).filter(AppSession.token_hash == token_hash).one_or_none()
    if row is None:
        return None

    expires_at = row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= _now():
        session.delete(row)
        session.commit()
        return None

    return row.user if row.user and row.user.is_active else None
