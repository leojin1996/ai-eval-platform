import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.api.deps import get_session


@pytest.fixture
def client(db_session):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    return TestClient(app)


def test_create_and_list_target(client):
    body = {"name": "my-app", "base_url": "https://svc.test", "endpoint_path": "/api/v1/chat",
            "method": "POST", "auth": {"type": "bearer", "header_name": "Authorization", "token_env": "TARGET_BEARER_TOKEN"},
            "request_template": {"message": "{{turns[-1].content}}"},
            "response_extractor": {"answer": "$.answer"}}
    r = client.post("/api/targets", json=body)
    assert r.status_code == 200 and r.json()["id"] >= 1
    lst = client.get("/api/targets").json()
    assert lst[0]["name"] == "my-app"
    assert lst[0]["token_env"] == "TARGET_BEARER_TOKEN"
    assert lst[0]["auth_source"] == "env"


def test_create_target_with_direct_token_returns_only_masked_value(client, db_session):
    from app.db.models import TargetConfigRow

    direct_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.payload.signature"
    body = {"name": "my-app", "base_url": "https://svc.test", "endpoint_path": "/api/v1/chat",
            "method": "POST", "auth": {"type": "bearer", "header_name": "Authorization", "token": direct_token},
            "request_template": {"message": "{{turns[-1].content}}"},
            "response_extractor": {"answer": "$.answer"}}

    created = client.post("/api/targets", json=body)

    assert created.status_code == 200
    assert created.json()["auth_source"] == "direct"
    assert created.json()["token_masked"] == "eyJhbG...ture"
    assert direct_token not in str(created.json())
    row = db_session.get(TargetConfigRow, created.json()["id"])
    assert row.auth["token"] == direct_token


def test_list_targets_never_exposes_direct_token(client):
    direct_token = "secret-token-that-should-not-leak"
    body = {"name": "my-app", "base_url": "https://svc.test", "endpoint_path": "/api/v1/chat",
            "method": "POST", "auth": {"type": "bearer", "header_name": "Authorization", "token": direct_token},
            "request_template": {"message": "{{turns[-1].content}}"},
            "response_extractor": {"answer": "$.answer"}}
    client.post("/api/targets", json=body)

    listed = client.get("/api/targets").json()

    assert listed[0]["token_masked"] == "secret...leak"
    assert listed[0]["token_env"] is None
    assert direct_token not in str(listed)


def test_patch_target_updates_direct_token_without_returning_secret(client, db_session):
    from app.db.models import TargetConfigRow

    old_token = "old-token-value"
    new_token = "new-token-value"
    body = {"name": "my-app", "base_url": "https://svc.test", "endpoint_path": "/api/v1/chat",
            "method": "POST", "auth": {"type": "bearer", "header_name": "Authorization", "token": old_token},
            "request_template": {"message": "{{turns[-1].content}}"},
            "response_extractor": {"answer": "$.answer"}}
    target_id = client.post("/api/targets", json=body).json()["id"]

    updated = client.patch(f"/api/targets/{target_id}", json={
        "name": "my-app-updated",
        "auth": {"type": "bearer", "header_name": "Authorization", "token": new_token},
    })

    assert updated.status_code == 200
    assert updated.json()["name"] == "my-app-updated"
    assert updated.json()["token_masked"] == "new-to...alue"
    assert new_token not in str(updated.json())
    assert db_session.get(TargetConfigRow, target_id).auth["token"] == new_token


def test_patch_target_keeps_existing_direct_token_when_omitted(client, db_session):
    from app.db.models import TargetConfigRow

    token = "persisted-token-value"
    body = {"name": "my-app", "base_url": "https://svc.test", "endpoint_path": "/api/v1/chat",
            "method": "POST", "auth": {"type": "bearer", "header_name": "Authorization", "token": token},
            "request_template": {"message": "{{turns[-1].content}}"},
            "response_extractor": {"answer": "$.answer"}}
    target_id = client.post("/api/targets", json=body).json()["id"]

    updated = client.patch(f"/api/targets/{target_id}", json={
        "endpoint_path": "/api/v1/chat-v2",
        "auth": {"type": "bearer", "header_name": "Authorization"},
    })

    assert updated.status_code == 200
    assert updated.json()["endpoint_path"] == "/api/v1/chat-v2"
    assert updated.json()["token_masked"] == "persis...alue"
    assert db_session.get(TargetConfigRow, target_id).auth["token"] == token


def test_create_repo_stores_reference_without_cloning(client):
    r = client.post("/api/repos", json={"git_url": "https://github.com/x/my-app", "ref": "main"})
    assert r.status_code == 200
    assert r.json()["git_url"].endswith("my-app")


def test_delete_target(client, db_session):
    from app.db.models import TargetConfigRow
    body = {"name": "my-app", "base_url": "https://svc.test", "endpoint_path": "/api/v1/chat",
            "method": "POST", "auth": {"type": "bearer", "header_name": "Authorization", "token_env": "TARGET_BEARER_TOKEN"},
            "request_template": {"message": "{{turns[-1].content}}"},
            "response_extractor": {"answer": "$.answer"}}
    tid = client.post("/api/targets", json=body).json()["id"]
    assert client.delete(f"/api/targets/{tid}").status_code == 200
    assert db_session.get(TargetConfigRow, tid) is None


def test_delete_target_not_found(client):
    assert client.delete("/api/targets/999").status_code == 404


def test_get_target_returns_templates_without_token(client):
    body = {"name": "my-app", "base_url": "https://svc.test", "endpoint_path": "/chat/complete",
            "method": "POST", "auth": {"type": "bearer", "header_name": "Authorization", "token": "secret-token"},
            "request_template": {"device_id": "eval-engine", "messages": [{"role": "user", "content": "{{turns[-1].content}}"}]},
            "response_extractor": {"answer": "$.text"}}
    target_id = client.post("/api/targets", json=body).json()["id"]

    detail = client.get(f"/api/targets/{target_id}")

    assert detail.status_code == 200
    payload = detail.json()
    assert payload["endpoint_path"] == "/chat/complete"
    assert payload["request_template"]["device_id"] == "eval-engine"
    assert payload["response_extractor"]["answer"] == "$.text"
    assert payload["token_masked"] == "secret...oken"
    assert "secret-token" not in str(payload)


def test_get_target_not_found(client):
    assert client.get("/api/targets/999").status_code == 404


def test_delete_target_blocked_when_used_by_run(client, db_session):
    from app.db.models import Run, TargetConfigRow
    row = TargetConfigRow(name="my-app", base_url="https://svc.test", endpoint_path="/api/v1/chat")
    db_session.add(row)
    db_session.commit()
    db_session.add(Run(target_config_id=row.id))
    db_session.commit()
    resp = client.delete(f"/api/targets/{row.id}")
    assert resp.status_code == 400
    assert "runs" in resp.json()["detail"].lower()
