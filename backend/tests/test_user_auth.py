from app.auth.security import hash_password, verify_password, hash_session_token
from fastapi.testclient import TestClient

from app.api.deps import get_session
from app.config import get_settings
from app.db.models import User
from app.main import create_app


def test_password_hash_verifies_and_does_not_store_plaintext():
    encoded = hash_password("correct horse battery staple")

    assert encoded.startswith("pbkdf2_sha256$")
    assert "correct horse" not in encoded
    assert verify_password("correct horse battery staple", encoded) is True
    assert verify_password("wrong", encoded) is False


def test_session_token_hash_uses_secret():
    assert hash_session_token("token", "secret-a") == hash_session_token("token", "secret-a")
    assert hash_session_token("token", "secret-a") != hash_session_token("token", "secret-b")


def _client_with_session(monkeypatch, db_session) -> TestClient:
    monkeypatch.setenv("ADMIN_USERNAME", "admin")
    monkeypatch.setenv("ADMIN_PASSWORD", "secret-password")
    monkeypatch.setenv("APP_SESSION_SECRET", "test-session-secret")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    return TestClient(app)


def test_bootstrap_admin_login_sets_httponly_cookie(monkeypatch, db_session):
    client = _client_with_session(monkeypatch, db_session)
    try:
        response = client.post("/api/auth/login", json={"username": "admin", "password": "secret-password"})
    finally:
        get_settings.cache_clear()

    assert response.status_code == 200
    assert response.json()["auth_enabled"] is True
    assert response.json()["user"]["username"] == "admin"
    assert response.json()["user"]["is_admin"] is True
    assert "password" not in str(response.json()).lower()
    assert "httponly" in response.headers["set-cookie"].lower()
    assert db_session.query(User).filter_by(username="admin").one().is_admin is True


def test_protected_api_requires_session_when_users_exist(monkeypatch, db_session):
    client = _client_with_session(monkeypatch, db_session)
    try:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/settings").status_code == 401
        login = client.post("/api/auth/login", json={"username": "admin", "password": "secret-password"})
        assert login.status_code == 200
        assert client.get("/api/settings").status_code == 200
    finally:
        get_settings.cache_clear()


def test_auth_is_enforced_when_no_users_and_no_opt_out(monkeypatch, db_session):
    # Fail-closed: with no accounts and no explicit opt-out, the platform must
    # NOT run open. Protected routes return 401 and /auth/me reports enabled.
    # Empty admin vars override any local .env so no bootstrap user is created.
    monkeypatch.setenv("ADMIN_USERNAME", "")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    monkeypatch.delenv("APP_ALLOW_UNAUTHENTICATED", raising=False)
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    client = TestClient(app)
    try:
        me = client.get("/api/auth/me")
        protected = client.get("/api/settings")
    finally:
        get_settings.cache_clear()

    assert me.status_code == 200
    assert me.json() == {"auth_enabled": True, "user": None}
    assert protected.status_code == 401


def test_auth_disabled_only_with_explicit_opt_out(monkeypatch, db_session):
    # The single supported way to run without auth: explicit dev opt-out.
    # Empty admin vars override any local .env so no bootstrap user is created.
    monkeypatch.setenv("ADMIN_USERNAME", "")
    monkeypatch.setenv("ADMIN_PASSWORD", "")
    monkeypatch.setenv("APP_ALLOW_UNAUTHENTICATED", "true")
    get_settings.cache_clear()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    client = TestClient(app)
    try:
        me = client.get("/api/auth/me")
        protected = client.get("/api/settings")
    finally:
        get_settings.cache_clear()

    assert me.status_code == 200
    assert me.json() == {"auth_enabled": False, "user": None}
    assert protected.status_code == 200


def test_auth_me_reports_enabled_without_user_when_not_logged_in(monkeypatch, db_session):
    client = _client_with_session(monkeypatch, db_session)
    try:
        response = client.get("/api/auth/me")
    finally:
        get_settings.cache_clear()

    assert response.status_code == 200
    assert response.json() == {"auth_enabled": True, "user": None}


def _login_admin(client: TestClient) -> None:
    response = client.post("/api/auth/login", json={"username": "admin", "password": "secret-password"})
    assert response.status_code == 200


def test_admin_can_create_and_list_users_without_password_hashes(monkeypatch, db_session):
    client = _client_with_session(monkeypatch, db_session)
    try:
        _login_admin(client)
        created = client.post(
            "/api/users",
            json={"username": "analyst", "password": "analyst-password", "is_admin": False, "is_active": True},
        )
        listed = client.get("/api/users")
    finally:
        get_settings.cache_clear()

    assert created.status_code == 200
    assert created.json()["username"] == "analyst"
    assert "password" not in str(created.json()).lower()
    assert listed.status_code == 200
    usernames = {row["username"] for row in listed.json()}
    assert {"admin", "analyst"} <= usernames
    assert "password_hash" not in str(listed.json())


def test_non_admin_cannot_manage_users(monkeypatch, db_session):
    client = _client_with_session(monkeypatch, db_session)
    try:
        _login_admin(client)
        assert client.post(
            "/api/users",
            json={"username": "analyst", "password": "analyst-password", "is_admin": False, "is_active": True},
        ).status_code == 200
        client.post("/api/auth/logout")
        assert client.post("/api/auth/login", json={"username": "analyst", "password": "analyst-password"}).status_code == 200
        response = client.post(
            "/api/users",
            json={"username": "other", "password": "other-password", "is_admin": False, "is_active": True},
        )
    finally:
        get_settings.cache_clear()

    assert response.status_code == 403


def test_cannot_disable_last_active_admin(monkeypatch, db_session):
    client = _client_with_session(monkeypatch, db_session)
    try:
        _login_admin(client)
        admin_id = client.get("/api/users").json()[0]["id"]
        response = client.patch(f"/api/users/{admin_id}", json={"is_active": False})
    finally:
        get_settings.cache_clear()

    assert response.status_code == 400
