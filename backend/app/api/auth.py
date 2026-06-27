from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from app.api.deps import get_session
from app.auth.service import (
    auth_enabled,
    authenticate_user,
    create_session,
    delete_session_token,
    get_user_for_session_token,
    user_out,
)
from app.config import get_settings

router = APIRouter()


class LoginIn(BaseModel):
    username: str
    password: str


def _auth_status(user) -> dict:
    return {"auth_enabled": True, "user": user_out(user) if user else None}


@router.post("/auth/login")
def login(body: LoginIn, response: Response, session=Depends(get_session)):
    user = authenticate_user(session, body.username, body.password)
    if user is None:
        raise HTTPException(401, "invalid username or password")

    token, _expires_at = create_session(session, user)
    settings = get_settings()
    response.set_cookie(
        settings.app_session_cookie_name,
        token,
        max_age=settings.app_session_days * 24 * 60 * 60,
        httponly=True,
        secure=settings.app_session_cookie_secure,
        samesite="lax",
        path="/",
    )
    return _auth_status(user)


@router.post("/auth/logout")
def logout(request: Request, response: Response, session=Depends(get_session)):
    settings = get_settings()
    token = request.cookies.get(settings.app_session_cookie_name)
    if token:
        delete_session_token(session, token)
    response.delete_cookie(settings.app_session_cookie_name, path="/")
    return {"ok": True}


@router.get("/auth/me")
def me(request: Request, session=Depends(get_session)):
    if not auth_enabled(session):
        return {"auth_enabled": False, "user": None}
    user = getattr(request.state, "user", None)
    if user is None:
        token = request.cookies.get(get_settings().app_session_cookie_name)
        user = get_user_for_session_token(session, token)
    return _auth_status(user)
