from app.config import get_settings
from app.db.models import AppSetting
from app.runtime_config import get_runtime_config, upsert_overrides


def test_falls_back_to_env_when_no_overrides(db_session):
    s = get_settings()
    cfg = get_runtime_config(db_session)
    assert cfg.judge_llm_model == s.judge_llm_model
    assert cfg.analyze_llm_model == s.analyze_llm_model
    assert cfg.pass_threshold == s.pass_threshold
    assert cfg.judge_api_key_env == s.judge_api_key_env
    assert cfg.llm_api_base == s.llm_api_base
    assert cfg.run_job_timeout == s.run_job_timeout
    assert cfg.analyze_job_timeout == s.analyze_job_timeout
    assert cfg.target_request_timeout == s.target_request_timeout
    assert cfg.analyze_concurrency == s.analyze_concurrency


def test_db_overrides_take_precedence(db_session):
    upsert_overrides(db_session, {
        "judge_llm_model": "deepseek/deepseek-chat",
        "pass_threshold": 4.2,
        "run_job_timeout": 7200,
        "llm_api_base": "https://api.example.com/v1",
    })
    cfg = get_runtime_config(db_session)
    assert cfg.judge_llm_model == "deepseek/deepseek-chat"
    assert cfg.pass_threshold == 4.2
    assert cfg.run_job_timeout == 7200
    assert cfg.llm_api_base == "https://api.example.com/v1"
    # Untouched fields keep the env defaults
    assert cfg.analyze_llm_model == get_settings().analyze_llm_model


def test_empty_string_clears_override(db_session):
    upsert_overrides(db_session, {"llm_api_base": "https://api.example.com/v1"})
    assert get_runtime_config(db_session).llm_api_base == "https://api.example.com/v1"

    upsert_overrides(db_session, {"llm_api_base": ""})
    assert get_runtime_config(db_session).llm_api_base == get_settings().llm_api_base
    # The row is actually gone (vs. stored as empty string)
    assert db_session.get(AppSetting, "llm_api_base") is None


def test_unknown_key_rejected(db_session):
    import pytest
    with pytest.raises(KeyError):
        upsert_overrides(db_session, {"DATABASE_URL": "sqlite:///pwned.db"})


def test_analyze_concurrency_override_and_floor(db_session):
    upsert_overrides(db_session, {"analyze_concurrency": 8})
    assert get_runtime_config(db_session).analyze_concurrency == 8

    # Even if a stale override is somehow 0/-1, the resolver clamps to 1 so the
    # ThreadPoolExecutor never sees an invalid max_workers.
    upsert_overrides(db_session, {"analyze_concurrency": 0})
    assert get_runtime_config(db_session).analyze_concurrency == 1
