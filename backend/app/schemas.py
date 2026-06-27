from __future__ import annotations
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, field_validator


class Turn(BaseModel):
    role: Literal["user", "assistant"] = "user"
    content: str


class EvalCase(BaseModel):
    external_id: str
    turns: list[Turn] = Field(min_length=1)
    golden_answer: Optional[str] = None
    dimensions: Optional[list[str]] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def last_user_message(self) -> str:
        return self.turns[-1].content


class AuthConfig(BaseModel):
    type: Literal["bearer", "header", "none"] = "none"
    header_name: str = "Authorization"
    token_env: Optional[str] = None
    token: Optional[str] = None

    @field_validator("token_env", "token")
    @classmethod
    def _normalize_optional_secret(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class TargetConfig(BaseModel):
    name: str
    base_url: str
    endpoint_path: str
    method: Literal["POST", "GET"] = "POST"
    auth: AuthConfig = Field(default_factory=AuthConfig)
    request_template: dict[str, Any] = Field(default_factory=dict)
    response_extractor: dict[str, Any] = Field(default_factory=dict)


class JudgeConfig(BaseModel):
    provider_model: str
    temperature: float = 0.0
    api_key_env: Optional[str] = None
    api_base: Optional[str] = None
    prompt_version: str = "v1"
    # Optional free-form user guidance injected into the judge's system prompt.
    instructions: Optional[str] = Field(default=None, max_length=4000)

    @field_validator("instructions")
    @classmethod
    def _normalize_instructions(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        value = value.strip()
        return value or None


class RequestSpec(BaseModel):
    url: str
    method: str
    headers: dict[str, str] = Field(default_factory=dict)
    json_body: dict[str, Any] = Field(default_factory=dict)


class HttpResult(BaseModel):
    status_code: Optional[int] = None
    raw: Optional[dict[str, Any]] = None
    latency_ms: int = 0
    error: Optional[str] = None


class DimensionScore(BaseModel):
    dimension: str
    score: int
    rationale: str


class JudgeResult(BaseModel):
    scores: list[DimensionScore] = Field(default_factory=list)
    overall_score: float = 0.0
    passed: bool = False
    rationale: str = ""
    failure_record: dict[str, Any] = Field(default_factory=dict)


class CaseResult(BaseModel):
    external_id: str
    request_payload: dict[str, Any] = Field(default_factory=dict)
    response_raw: Optional[dict[str, Any]] = None
    answer: Optional[str] = None
    latency_ms: Optional[int] = None
    error: Optional[str] = None
    target_usage: dict[str, int] = Field(default_factory=dict)
    judge: Optional[JudgeResult] = None


class RunReport(BaseModel):
    run_id: Optional[int] = None
    target_name: str
    judge_provider_model: str
    judge_prompt_version: str
    total: int
    summary: dict[str, Any] = Field(default_factory=dict)
    cases: list[CaseResult] = Field(default_factory=list)


class LogSource(BaseModel):
    type: Literal["local_dir", "http", "none"] = "none"
    path: Optional[str] = None
    url: Optional[str] = None
    headers: dict[str, str] = Field(default_factory=dict)


class Evidence(BaseModel):
    kind: Literal["code", "log"]
    ref: str
    note: str = ""


class Diagnosis(BaseModel):
    root_cause: str
    evidence: list[Evidence] = Field(default_factory=list)
    suggested_fix: str = ""
    confidence: float = 0.0


class AnalysisSummary(BaseModel):
    summary: str = ""
    fixes: list[dict[str, Any]] = Field(default_factory=list)
    analyzed: int = 0


class CaseEvidence(BaseModel):
    external_id: str
    question: str
    golden_answer: Optional[str] = None
    answer: Optional[str] = None
    response_raw: Optional[dict[str, Any]] = None
    scores: list[DimensionScore] = Field(default_factory=list)
    judge_rationale: str = ""
    error: Optional[str] = None
