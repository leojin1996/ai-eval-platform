from __future__ import annotations
from datetime import datetime, timezone
from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from app.db.snowflake import generate_run_id


class Base(DeclarativeBase):
    pass


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class EvalSet(Base):
    __tablename__ = "eval_sets"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    cases: Mapped[list["EvalCaseRow"]] = relationship(back_populates="eval_set")


class EvalCaseRow(Base):
    __tablename__ = "eval_cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    eval_set_id: Mapped[int] = mapped_column(ForeignKey("eval_sets.id"))
    external_id: Mapped[str] = mapped_column(String(255))
    turns: Mapped[list] = mapped_column(JSON, default=list)
    golden_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    dimensions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    case_metadata: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    eval_set: Mapped["EvalSet"] = relationship(back_populates="cases")


class TargetConfigRow(Base):
    __tablename__ = "target_configs"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    base_url: Mapped[str] = mapped_column(String(512))
    endpoint_path: Mapped[str] = mapped_column(String(512))
    method: Mapped[str] = mapped_column(String(8), default="POST")
    auth: Mapped[dict] = mapped_column(JSON, default=dict)
    request_template: Mapped[dict] = mapped_column(JSON, default=dict)
    response_extractor: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)


class RepoRow(Base):
    __tablename__ = "repos"
    id: Mapped[int] = mapped_column(primary_key=True)
    # "git" = clone from git_url; "local" = use an already-present local project
    # directory (git_url then holds the configured absolute path).
    source_type: Mapped[str] = mapped_column(String(16), default="git")
    git_url: Mapped[str] = mapped_column(String(512))
    ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    local_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    clone_status: Mapped[str] = mapped_column(String(32), default="pending")
    clone_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    log_source: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Run(Base):
    __tablename__ = "runs"
    # Snowflake-generated, time-ordered id (kept within JS safe-integer range).
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False,
                                    default=generate_run_id)
    eval_set_id: Mapped[int | None] = mapped_column(ForeignKey("eval_sets.id"), nullable=True)
    target_config_id: Mapped[int | None] = mapped_column(ForeignKey("target_configs.id"), nullable=True)
    repo_id: Mapped[int | None] = mapped_column(ForeignKey("repos.id"), nullable=True)
    judge_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    judge_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    judge_params: Mapped[dict] = mapped_column(JSON, default=dict)
    judge_prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    config_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    analysis_status: Mapped[str] = mapped_column(String(32), default="none")
    analysis_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    analyze_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    analysis_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    auto_analyze: Mapped[bool] = mapped_column(Boolean, default=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    rq_job_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    cases: Mapped[list["RunCase"]] = relationship(back_populates="run")


class AppSetting(Base):
    """Sparse key/value table for runtime-tunable settings.

    Env vars seed the defaults at startup; any value written here overrides the
    env default at read time. Secrets (API keys, DB URL) are intentionally NOT
    stored here — only user-facing knobs surfaced in the Settings UI.
    """
    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow)


class AppSession(Base):
    __tablename__ = "app_sessions"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow)
    user: Mapped["User"] = relationship()


class RunCase(Base):
    __tablename__ = "run_cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("runs.id"))
    eval_case_id: Mapped[int | None] = mapped_column(ForeignKey("eval_cases.id"), nullable=True)
    external_id: Mapped[str] = mapped_column(String(255))
    request_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    response_raw: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    scores: Mapped[list] = mapped_column(JSON, default=list)
    overall_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    judge_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    failure_record: Mapped[dict] = mapped_column(JSON, default=dict)
    diagnosis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    target_usage: Mapped[dict] = mapped_column(JSON, default=dict)
    run: Mapped["Run"] = relationship(back_populates="cases")
