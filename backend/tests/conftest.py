import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from app.config import get_settings
from app.db.session import make_session_factory, create_all


@pytest.fixture(autouse=True)
def _open_auth_env(monkeypatch):
    """Run the feature suite in the explicit dev 'open' auth mode.

    These tests predate session auth and call API routes without logging in.
    Auth is fail-closed by default (see auth.service.auth_enabled), so opt out
    here and neutralise any developer-local .env bootstrap admin to keep the
    tests hermetic. Auth-specific tests override these per case.
    """
    monkeypatch.setenv("APP_ALLOW_UNAUTHENTICATED", "true")
    monkeypatch.setenv("ADMIN_USERNAME", "")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def db_session():
    # StaticPool: all threads share one in-memory connection, required when
    # FastAPI runs sync endpoints in a worker thread (anyio threadpool).
    engine = create_engine(
        "sqlite://",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    create_all(engine)
    Session = make_session_factory(engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
