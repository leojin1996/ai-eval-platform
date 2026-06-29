from __future__ import annotations
from functools import lru_cache
from typing import Optional
from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

load_dotenv()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./ai_eval.db"
    pass_threshold: float = 3.5
    redis_url: str = "redis://localhost:6379/0"
    repos_cache_dir: str = "./repos_cache"
    analyze_llm_model: str = "gpt-5.5"
    judge_llm_model: str = "gpt-5.4-mini"
    # Name of the env var that holds the LLM API key. The actual secret is
    # resolved by name at run time so it never leaves the server environment.
    judge_api_key_env: str = "OPENAI_API_KEY"
    # Optional OpenAI-compatible base URL, used both for LLM calls and for
    # listing the models available to the configured API key.
    llm_api_base: Optional[str] = None
    # RQ job timeouts (seconds). RQ defaults to 180s which is far too short for
    # an eval run of a few hundred cases; surface them as settings so they can
    # be tuned per-deployment (and per-run from the UI).
    run_job_timeout: int = 3600
    analyze_job_timeout: int = 3600
    # Per-case HTTP timeout when calling the evaluation target (LLM backends can
    # be slow). Separate from run_job_timeout which caps the whole RQ job.
    target_request_timeout: int = 120
    # Number of failing cases the white-box analyzer diagnoses in parallel.
    # 1 = sequential (legacy behaviour). The cap (32) is mostly there to keep
    # rate-limited LLM providers happy; tune via Settings if your provider's
    # quota allows higher fan-out.
    analyze_concurrency: int = 4
    # Optional bootstrap admin. If the users table is empty and both are set,
    # startup creates the first administrator account.
    admin_username: Optional[str] = None
    admin_password: Optional[str] = None
    # Fail-closed by default: protected /api routes require a valid session even
    # when no accounts exist yet. Set this to True ONLY for local/dev use to run
    # the platform fully open (no login). Never enable in a shared deployment.
    app_allow_unauthenticated: bool = False
    # Server-side session cookie settings.
    app_session_secret: str = "local-dev-session-secret"
    app_session_cookie_name: str = "ai_eval_session"
    app_session_days: int = 7
    app_session_cookie_secure: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
