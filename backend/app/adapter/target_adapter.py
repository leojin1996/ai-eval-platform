from __future__ import annotations
import re
from typing import Any
from jsonpath_ng import parse as jsonpath_parse
from app.schemas import EvalCase, TargetConfig, RequestSpec

_PLACEHOLDER = re.compile(r"\{\{\s*([^}]+?)\s*\}\}")


def _resolve(token: str, case: EvalCase, session_id: str | None = None) -> str:
    token = token.strip()
    if token == "session_id":
        return session_id or ""
    if token in ("turns[-1].content", "turns[-1]"):
        return case.last_user_message
    if token == "golden_answer":
        return case.golden_answer or ""
    if token.startswith("metadata."):
        return str(case.metadata.get(token[len("metadata."):], ""))
    return ""


def _render(value: Any, case: EvalCase, session_id: str | None = None) -> Any:
    if isinstance(value, str):
        return _PLACEHOLDER.sub(lambda m: _resolve(m.group(1), case, session_id), value)
    if isinstance(value, dict):
        return {k: _render(v, case, session_id) for k, v in value.items()}
    if isinstance(value, list):
        return [_render(v, case, session_id) for v in value]
    return value


def build_request(case: EvalCase, config: TargetConfig, token: str | None = None, session_id: str | None = None) -> RequestSpec:
    url = config.base_url.rstrip("/") + "/" + config.endpoint_path.lstrip("/")
    body = _render(config.request_template, case, session_id)
    headers: dict[str, str] = {}
    if config.auth.type != "none" and token:
        value = f"Bearer {token}" if config.auth.type == "bearer" else token
        headers[config.auth.header_name] = value
    return RequestSpec(url=url, method=config.method, headers=headers, json_body=body)


def _first(path: str, data: dict) -> Any:
    matches = jsonpath_parse(path).find(data)
    return matches[0].value if matches else None


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _usage(response_json: dict, ext: dict) -> dict[str, int]:
    paths = ext.get("usage") or {}
    prompt_path = paths.get("prompt_tokens", "$.usage.prompt_tokens")
    completion_path = paths.get("completion_tokens", "$.usage.completion_tokens")
    total_path = paths.get("total_tokens", "$.usage.total_tokens")
    calls_path = paths.get("llm_calls", "$.usage.llm_calls")
    prompt = _int_or_none(_first(prompt_path, response_json))
    completion = _int_or_none(_first(completion_path, response_json))
    total = _int_or_none(_first(total_path, response_json))
    calls = _int_or_none(_first(calls_path, response_json))
    if total is None and prompt is not None and completion is not None:
        total = prompt + completion
    out: dict[str, int] = {}
    if prompt is not None:
        out["prompt_tokens"] = prompt
    if completion is not None:
        out["completion_tokens"] = completion
    if total is not None:
        out["total_tokens"] = total
    if calls is not None:
        out["llm_calls"] = calls
    return out


def extract(response_json: dict, config: TargetConfig) -> dict:
    ext = config.response_extractor or {}
    answer_path = ext.get("answer", "$.answer")
    out: dict[str, Any] = {"answer": _first(answer_path, response_json), "extra": {}, "usage": _usage(response_json, ext)}
    for name, path in (ext.get("extra") or {}).items():
        out["extra"][name] = _first(path, response_json)
    return out
