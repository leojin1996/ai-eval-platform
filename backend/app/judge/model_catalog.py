from __future__ import annotations
import os
import time
import httpx
from app.runtime_config import get_runtime_config

# Short in-process cache so opening the Start Evaluation page repeatedly does not
# hammer the provider's /models endpoint.
_CACHE_TTL_SECONDS = 300
_cache: dict[str, tuple[float, list[str]]] = {}


def _base_url() -> str:
    cfg = get_runtime_config()
    base = cfg.llm_api_base or os.environ.get("OPENAI_API_BASE") or "https://api.openai.com/v1"
    return base.rstrip("/")


def list_models() -> list[str]:
    """Return the model ids available to the configured API key.

    Resolves the key from the env var named by ``judge_api_key_env`` and queries
    the provider's OpenAI-compatible ``/models`` endpoint. Returns an empty list
    on any failure (missing key, network error, unexpected payload) so callers
    can fall back to the configured defaults.
    """
    cfg = get_runtime_config()
    api_key = os.environ.get(cfg.judge_api_key_env)
    if not api_key:
        return []

    base = _base_url()
    cache_key = f"{base}::{api_key[:8]}"
    cached = _cache.get(cache_key)
    now = time.time()
    if cached and now - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]

    try:
        resp = httpx.get(
            f"{base}/models",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10.0,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception:  # noqa: BLE001 — provider-agnostic; any failure -> fall back
        return []

    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, list):
        return []
    models = sorted({m["id"] for m in data if isinstance(m, dict) and m.get("id")})
    _cache[cache_key] = (now, models)
    return models
