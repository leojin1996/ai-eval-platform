import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.api.deps import get_session
from app.config import get_settings


@pytest.fixture
def client(db_session):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    return TestClient(app)


def test_get_settings_returns_env_defaults_initially(client, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    body = client.get("/api/settings").json()

    s = get_settings()
    assert body["judge_llm_model"] == s.judge_llm_model
    assert body["analyze_llm_model"] == s.analyze_llm_model
    assert body["pass_threshold"] == s.pass_threshold
    assert body["judge_api_key_env"] == s.judge_api_key_env
    assert body["llm_api_base"] == s.llm_api_base
    assert body["run_job_timeout"] == s.run_job_timeout
    assert body["analyze_job_timeout"] == s.analyze_job_timeout
    assert body["target_request_timeout"] == s.target_request_timeout

    sysinfo = body["system"]
    assert sysinfo["database_url"] == s.database_url
    assert sysinfo["redis_url"] == s.redis_url
    assert sysinfo["judge_api_key_configured"] is False


def test_put_settings_persists_partial_updates(client):
    r = client.put("/api/settings", json={
        "judge_llm_model": "deepseek/deepseek-chat",
        "run_job_timeout": 1800,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["judge_llm_model"] == "deepseek/deepseek-chat"
    assert body["run_job_timeout"] == 1800
    # Unchanged fields keep their env defaults
    assert body["analyze_llm_model"] == get_settings().analyze_llm_model


def test_put_settings_empty_string_clears_override(client):
    client.put("/api/settings", json={"llm_api_base": "https://api.example.com/v1"})
    assert client.get("/api/settings").json()["llm_api_base"] == "https://api.example.com/v1"

    client.put("/api/settings", json={"llm_api_base": ""})
    assert client.get("/api/settings").json()["llm_api_base"] == get_settings().llm_api_base


def test_system_info_reflects_api_key_presence(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert client.get("/api/settings").json()["system"]["judge_api_key_configured"] is True

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert client.get("/api/settings").json()["system"]["judge_api_key_configured"] is False


def test_system_info_tracks_judge_api_key_env_override(client, monkeypatch):
    """If the user points at a different env var, system status follows it."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("CUSTOM_KEY", "x")
    client.put("/api/settings", json={"judge_api_key_env": "CUSTOM_KEY"})
    body = client.get("/api/settings").json()
    assert body["judge_api_key_env"] == "CUSTOM_KEY"
    assert body["system"]["judge_api_key_configured"] is True


def test_put_settings_rejects_out_of_range_threshold(client):
    r = client.put("/api/settings", json={"pass_threshold": 9.0})
    assert r.status_code == 422


def test_put_settings_rejects_short_timeout(client):
    r = client.put("/api/settings", json={"run_job_timeout": 5})
    assert r.status_code == 422


def test_put_settings_rejects_invalid_env_name(client):
    r = client.put("/api/settings", json={"judge_api_key_env": "not a valid name"})
    assert r.status_code == 422


def test_put_settings_rejects_non_http_base_url(client):
    r = client.put("/api/settings", json={"llm_api_base": "ftp://example.com"})
    assert r.status_code == 422


def test_put_settings_persists_analyze_concurrency(client):
    r = client.put("/api/settings", json={"analyze_concurrency": 8})
    assert r.status_code == 200
    assert r.json()["analyze_concurrency"] == 8


def test_put_settings_rejects_out_of_range_concurrency(client):
    assert client.put("/api/settings", json={"analyze_concurrency": 0}).status_code == 422
    assert client.put("/api/settings", json={"analyze_concurrency": 999}).status_code == 422


def test_settings_response_does_not_leak_secrets(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-super-secret")
    body = client.get("/api/settings").json()
    # The actual key value must never appear in the response anywhere.
    assert "sk-super-secret" not in str(body)


def test_settings_response_masks_redis_url_password(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("REDIS_URL", "redis://:redis-secret@host.docker.internal:6388/0")
    get_settings.cache_clear()
    try:
        body = client.get("/api/settings").json()
    finally:
        get_settings.cache_clear()

    assert body["system"]["redis_url"] == "redis://:***@host.docker.internal:6388/0"
    assert "redis-secret" not in str(body)


def test_enqueue_run_uses_runtime_timeout(monkeypatch):
    """The queue should pass the configured job_timeout to RQ, not the default 180s."""
    import app.runner.queue as queue_mod
    from app.runtime_config import RuntimeConfig
    sample = RuntimeConfig(
        judge_llm_model="x", analyze_llm_model="y", pass_threshold=3.5,
        judge_api_key_env="OPENAI_API_KEY", llm_api_base=None,
        run_job_timeout=7200, analyze_job_timeout=900, target_request_timeout=120,
        analyze_concurrency=4,
    )
    monkeypatch.setattr(queue_mod, "get_runtime_config", lambda *a, **k: sample)

    captured: dict = {}

    class _StubJob:
        id = "job-1"

    class _StubQueue:
        def enqueue(self, fn, *args, **kwargs):
            captured["fn"] = fn
            captured["args"] = args
            captured["kwargs"] = kwargs
            return _StubJob()

    monkeypatch.setattr(queue_mod, "get_queue", lambda: _StubQueue())

    queue_mod.enqueue_run(123)
    assert captured["args"] == (123,)
    assert captured["kwargs"]["job_timeout"] == 7200

    captured.clear()
    queue_mod.enqueue_analyze(456)
    assert captured["args"] == (456, None)
    assert captured["kwargs"]["job_timeout"] == 900
