"""Runtime configuration layer.

`Settings` (pydantic-settings) is loaded once from env at process start and
holds the deployment defaults. `RuntimeConfig` is a *narrow* view of those
defaults that may be overridden at runtime from the ``app_settings`` table.

Callers must use ``get_runtime_config()`` for any field that should be tunable
from the Settings UI. Anything that needs to be set at deploy time (DB URL,
Redis URL, secrets) must keep reading from ``get_settings()`` directly.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from app.config import get_settings


# Keys allowed in the app_settings table; anything else is ignored on read and
# rejected on write. Keeping this list in one place avoids the "what's the set
# of valid keys?" question creeping across modules.
ALLOWED_KEYS: tuple[str, ...] = (
    "judge_llm_model",
    "analyze_llm_model",
    "pass_threshold",
    "judge_api_key_env",
    "llm_api_base",
    "run_job_timeout",
    "analyze_job_timeout",
    "target_request_timeout",
    "analyze_concurrency",
)


@dataclass(frozen=True)
class RuntimeConfig:
    judge_llm_model: str
    analyze_llm_model: str
    pass_threshold: float
    judge_api_key_env: str
    llm_api_base: str | None
    run_job_timeout: int
    analyze_job_timeout: int
    target_request_timeout: int
    analyze_concurrency: int


def _row_value(raw: str | None) -> Any:
    """Decode the JSON-encoded ``value`` column; missing rows return None."""
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


def _load_overrides(session) -> dict[str, Any]:
    from sqlalchemy.exc import OperationalError, ProgrammingError
    from app.db.models import AppSetting

    try:
        rows = session.query(AppSetting).all()
    except (OperationalError, ProgrammingError):
        # Worker can start before the API has run ``init_db``; treat a missing
        # ``app_settings`` table as "no overrides yet" rather than crashing the
        # job. The next API startup will create the table.
        return {}

    out: dict[str, Any] = {}
    for row in rows:
        if row.key not in ALLOWED_KEYS:
            continue
        decoded = _row_value(row.value)
        if decoded is None:
            continue  # treat null / blank as "clear override"
        if isinstance(decoded, str) and not decoded.strip():
            continue  # empty string => fall back to env default
        out[row.key] = decoded
    return out


def get_runtime_config(session=None) -> RuntimeConfig:
    """Resolve runtime config: env defaults + DB overrides.

    Opens a short-lived session if one isn't passed, so the helper can be used
    from background workers (RQ) and one-off scripts. Reads are cheap (SQLite
    WAL, ≤ 7 rows) and not cached — UI writes must take effect immediately for
    both the API process and the worker process.
    """
    settings = get_settings()
    defaults: dict[str, Any] = {
        "judge_llm_model": settings.judge_llm_model,
        "analyze_llm_model": settings.analyze_llm_model,
        "pass_threshold": settings.pass_threshold,
        "judge_api_key_env": settings.judge_api_key_env,
        "llm_api_base": settings.llm_api_base,
        "run_job_timeout": settings.run_job_timeout,
        "analyze_job_timeout": settings.analyze_job_timeout,
        "target_request_timeout": settings.target_request_timeout,
        "analyze_concurrency": settings.analyze_concurrency,
    }

    overrides: dict[str, Any] = {}
    if session is not None:
        overrides = _load_overrides(session)
    else:
        from app.api.deps import SessionLocal
        s = SessionLocal()
        try:
            overrides = _load_overrides(s)
        finally:
            s.close()

    merged = {**defaults, **overrides}
    return RuntimeConfig(
        judge_llm_model=str(merged["judge_llm_model"]),
        analyze_llm_model=str(merged["analyze_llm_model"]),
        pass_threshold=float(merged["pass_threshold"]),
        judge_api_key_env=str(merged["judge_api_key_env"]),
        llm_api_base=(merged["llm_api_base"] or None) if merged.get("llm_api_base") is not None else None,
        run_job_timeout=int(merged["run_job_timeout"]),
        analyze_job_timeout=int(merged["analyze_job_timeout"]),
        target_request_timeout=int(merged["target_request_timeout"]),
        analyze_concurrency=max(1, int(merged["analyze_concurrency"])),
    )


def upsert_overrides(session, values: dict[str, Any]) -> None:
    """Insert-or-update overrides for the given keys.

    A value of ``None`` or empty string clears the override (falls back to env).
    Unknown keys raise ``KeyError`` so the API layer can return 422 rather than
    silently dropping data.
    """
    from app.db.models import AppSetting
    for key in values.keys():
        if key not in ALLOWED_KEYS:
            raise KeyError(key)

    for key, value in values.items():
        existing = session.get(AppSetting, key)
        if value is None or (isinstance(value, str) and not value.strip()):
            if existing is not None:
                session.delete(existing)
            continue
        encoded = json.dumps(value)
        if existing is None:
            session.add(AppSetting(key=key, value=encoded))
        else:
            existing.value = encoded
    session.commit()
