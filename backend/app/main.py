from __future__ import annotations
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.api import auth as auth_api, eval_sets, monitoring, settings as settings_api, targets, repos, runs, models, users
from app.api.deps import SessionLocal, get_session, init_db
from app.auth.service import auth_enabled, get_user_for_session_token
from app.config import get_settings


@asynccontextmanager
async def _lifespan(app):
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="AI Eval Platform", version="0.1.0", lifespan=_lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def require_app_session(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/") or path in {"/api/health", "/api/auth/login", "/api/auth/me"}:
            return await call_next(request)

        override = app.dependency_overrides.get(get_session)
        session = override() if override else SessionLocal()
        should_close = override is None
        try:
            if not auth_enabled(session):
                return await call_next(request)

            token = request.cookies.get(get_settings().app_session_cookie_name)
            user = get_user_for_session_token(session, token)
            if user is None:
                return JSONResponse({"detail": "Unauthorized"}, status_code=401)
            request.state.user = user
            return await call_next(request)
        finally:
            if should_close:
                session.close()

    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    app.include_router(eval_sets.router, prefix="/api")
    app.include_router(targets.router, prefix="/api")
    app.include_router(repos.router, prefix="/api")
    app.include_router(runs.router, prefix="/api")
    app.include_router(models.router, prefix="/api")
    app.include_router(monitoring.router, prefix="/api")
    app.include_router(settings_api.router, prefix="/api")
    app.include_router(auth_api.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    return app


app = create_app()
