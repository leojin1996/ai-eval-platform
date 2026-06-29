from __future__ import annotations
from fastapi import HTTPException, Request
from app.config import get_settings
from app.db.session import make_engine, make_session_factory, create_all
from app.db.models import User

_engine = make_engine(get_settings().database_url)
SessionLocal = make_session_factory(_engine)


def init_db() -> None:
    create_all(_engine)
    from app.auth.service import bootstrap_admin
    from app.runner.cancel import reconcile_stale_runs

    session = SessionLocal()
    try:
        bootstrap_admin(session)
        reconcile_stale_runs(session)
    finally:
        session.close()


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def get_current_user(request: Request) -> User:
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(401, "Unauthorized")
    return user


def require_admin(request: Request) -> User:
    current = get_current_user(request)
    if not current.is_admin:
        raise HTTPException(403, "admin required")
    return current
