from __future__ import annotations
import re
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator
from app.schemas import AuthConfig, JudgeConfig

# Valid Python/POSIX-style identifier used as the API-key env var name.
_ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class EvalSetOut(BaseModel):
    id: int
    name: str
    case_count: int
    description: Optional[str] = None
    created_at: Optional[str] = None


class CaseOut(BaseModel):
    external_id: str
    question: str
    golden_answer: Optional[str] = None
    dimensions: Optional[list[str]] = None
    metadata: dict[str, Any] = {}


class ManualEvalSetEntryIn(BaseModel):
    input_prompt: str
    expected_output: Optional[str] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("input_prompt")
    @classmethod
    def prompt_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("input_prompt is required")
        return value

    @field_validator("expected_output")
    @classmethod
    def normalize_expected_output(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class ManualEvalSetIn(BaseModel):
    name: str
    entries: list[ManualEvalSetEntryIn] = Field(min_length=1)

    @field_validator("name")
    @classmethod
    def name_must_not_be_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("name is required")
        return value


class TargetOut(BaseModel):
    id: int
    name: str
    base_url: str
    endpoint_path: str
    auth_type: Literal["bearer", "header", "none"] = "none"
    auth_source: Literal["direct", "env", "none"] = "none"
    token_env: Optional[str] = None
    token_masked: Optional[str] = None


class TargetDetailOut(TargetOut):
    method: Literal["POST", "GET"] = "POST"
    request_template: dict[str, Any] = Field(default_factory=dict)
    response_extractor: dict[str, Any] = Field(default_factory=dict)


class TargetUpdate(BaseModel):
    name: Optional[str] = None
    base_url: Optional[str] = None
    endpoint_path: Optional[str] = None
    method: Optional[Literal["POST", "GET"]] = None
    auth: Optional[AuthConfig] = None
    request_template: Optional[dict[str, Any]] = None
    response_extractor: Optional[dict[str, Any]] = None


class RepoIn(BaseModel):
    name: Optional[str] = None
    # "git" clones git_url; "local" registers an already-present project directory.
    source_type: Literal["git", "local"] = "git"
    git_url: Optional[str] = None
    branch: str = "main"
    local_path: Optional[str] = None
    log_source: Optional[dict] = None


class RepoOut(BaseModel):
    id: int
    name: Optional[str] = None
    source_type: str = "git"
    git_url: str
    branch: Optional[str] = None
    local_path: Optional[str] = None
    clone_status: str
    commit_sha: Optional[str] = None
    clone_error: Optional[str] = None
    log_source: Optional[dict] = None


class RunIn(BaseModel):
    eval_set_id: int
    target_config_id: int
    judge: JudgeConfig
    repo_id: Optional[int] = None
    concurrency: int = 4
    pass_threshold: float = 3.5
    auto_analyze: bool = True
    analysis_model: Optional[str] = None
    analysis_prompt: Optional[str] = Field(default=None, max_length=4000)
    analysis_locale: Optional[Literal["en", "zh"]] = None

    @field_validator("analysis_prompt")
    @classmethod
    def normalize_analysis_prompt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class RunOut(BaseModel):
    run_id: int
    status: str


class AnalyzeRunIn(BaseModel):
    repo_id: Optional[int] = None
    analysis_model: Optional[str] = None
    analysis_prompt: Optional[str] = Field(default=None, max_length=4000)
    analysis_locale: Optional[Literal["en", "zh"]] = None
    force: bool = False

    @field_validator("analysis_model", "analysis_prompt")
    @classmethod
    def normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class RunStatusOut(BaseModel):
    id: int
    status: str
    cancel_requested: bool = False
    judge_provider: Optional[str] = None
    judge_model: Optional[str] = None
    judge_prompt_version: Optional[str] = None
    target_name: Optional[str] = None
    eval_set_name: Optional[str] = None
    repo_id: Optional[int] = None
    repo_name: Optional[str] = None
    repo_branch: Optional[str] = None
    summary: dict[str, Any] = {}
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    analysis_status: str = "none"
    analysis_summary: dict[str, Any] = {}


class SystemInfoOut(BaseModel):
    """Non-editable, env-sourced runtime info (no secrets).

    Surfaces enough for the user to verify the API key is wired up correctly
    without ever returning the key itself.
    """
    database_url: str
    redis_url: str
    judge_api_key_configured: bool


class AppSettingsOut(BaseModel):
    judge_llm_model: str
    analyze_llm_model: str
    pass_threshold: float
    judge_api_key_env: str
    llm_api_base: Optional[str] = None
    run_job_timeout: int
    analyze_job_timeout: int
    target_request_timeout: int
    analyze_concurrency: int
    system: SystemInfoOut


class AppSettingsIn(BaseModel):
    """Partial update: only fields the user actually edited are sent.

    A field of ``""`` or ``None`` clears the override and falls back to the env
    default. Validators enforce sane ranges so the worker can never be wedged
    by a "0-second timeout" or sub-zero threshold.
    """
    judge_llm_model: Optional[str] = None
    analyze_llm_model: Optional[str] = None
    pass_threshold: Optional[float] = None
    judge_api_key_env: Optional[str] = None
    llm_api_base: Optional[str] = None
    run_job_timeout: Optional[int] = None
    analyze_job_timeout: Optional[int] = None
    target_request_timeout: Optional[int] = None
    analyze_concurrency: Optional[int] = None

    @field_validator("pass_threshold")
    @classmethod
    def _threshold_range(cls, value: Optional[float]) -> Optional[float]:
        if value is None:
            return None
        if not (0.0 <= value <= 5.0):
            raise ValueError("pass_threshold must be between 0 and 5")
        return value

    @field_validator("run_job_timeout", "analyze_job_timeout", "target_request_timeout")
    @classmethod
    def _timeout_range(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        if not (30 <= value <= 86400):
            raise ValueError("timeout must be between 30 and 86400 seconds")
        return value

    @field_validator("analyze_concurrency")
    @classmethod
    def _concurrency_range(cls, value: Optional[int]) -> Optional[int]:
        if value is None:
            return None
        # Cap at 32 — beyond that LLM rate limits dominate and the worker is just
        # waiting for HTTP, not getting more parallelism. 1 keeps legacy behaviour.
        if not (1 <= value <= 32):
            raise ValueError("analyze_concurrency must be between 1 and 32")
        return value

    @field_validator("judge_api_key_env")
    @classmethod
    def _env_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        v = value.strip()
        if not v:
            return ""  # explicit clear
        if not _ENV_NAME_RE.match(v):
            raise ValueError("judge_api_key_env must be a valid env var name")
        return v

    @field_validator("llm_api_base")
    @classmethod
    def _base_url(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        v = value.strip()
        if not v:
            return ""  # explicit clear
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("llm_api_base must start with http:// or https://")
        return v

    @field_validator("judge_llm_model", "analyze_llm_model")
    @classmethod
    def _model_str(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return value.strip()
