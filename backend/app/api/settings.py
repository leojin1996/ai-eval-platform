from __future__ import annotations

import os
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_session
from app.api.schemas_api import AppSettingsIn, AppSettingsOut, SystemInfoOut
from app.config import get_settings
from app.runtime_config import ALLOWED_KEYS, get_runtime_config, upsert_overrides

router = APIRouter()


def _mask_url_password(url: str) -> str:
    """Return a display-safe URL with any userinfo password redacted."""
    parsed = urlsplit(url)
    if "@" not in parsed.netloc:
        return url

    userinfo, hostinfo = parsed.netloc.rsplit("@", 1)
    if ":" not in userinfo:
        return url

    username, _password = userinfo.split(":", 1)
    return urlunsplit((parsed.scheme, f"{username}:***@{hostinfo}", parsed.path, parsed.query, parsed.fragment))


def _build_response(session) -> AppSettingsOut:
    cfg = get_runtime_config(session)
    s = get_settings()
    sysinfo = SystemInfoOut(
        database_url=s.database_url,
        redis_url=_mask_url_password(s.redis_url),
        judge_api_key_configured=bool(os.environ.get(cfg.judge_api_key_env)),
    )
    return AppSettingsOut(
        judge_llm_model=cfg.judge_llm_model,
        analyze_llm_model=cfg.analyze_llm_model,
        pass_threshold=cfg.pass_threshold,
        judge_api_key_env=cfg.judge_api_key_env,
        llm_api_base=cfg.llm_api_base,
        run_job_timeout=cfg.run_job_timeout,
        analyze_job_timeout=cfg.analyze_job_timeout,
        target_request_timeout=cfg.target_request_timeout,
        analyze_concurrency=cfg.analyze_concurrency,
        system=sysinfo,
    )


@router.get("/settings", response_model=AppSettingsOut)
def get_app_settings(session=Depends(get_session)):
    return _build_response(session)


@router.put("/settings", response_model=AppSettingsOut)
def update_app_settings(body: AppSettingsIn, session=Depends(get_session)):
    # ``exclude_unset`` lets the client send a partial body — only fields the
    # user actually changed make it through, so untouched keys keep their value.
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        return _build_response(session)
    try:
        upsert_overrides(session, updates)
    except KeyError as exc:
        raise HTTPException(status_code=422, detail=f"unknown setting: {exc.args[0]}") from exc

    # Ensure every key the API claims to support is actually persistable.
    unknown = set(updates) - set(ALLOWED_KEYS)
    if unknown:  # defensive: should already be caught by upsert_overrides
        raise HTTPException(status_code=422, detail=f"unknown settings: {sorted(unknown)}")

    return _build_response(session)
