from __future__ import annotations
import time
import httpx
from app.schemas import RequestSpec, HttpResult


async def call_target(spec: RequestSpec, timeout: float = 120.0,
                      client: httpx.AsyncClient | None = None) -> HttpResult:
    own = client is None
    client = client or httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=10.0))
    start = time.monotonic()
    try:
        resp = await client.request(spec.method, spec.url, json=spec.json_body, headers=spec.headers)
        latency = int((time.monotonic() - start) * 1000)
        try:
            raw = resp.json()
        except Exception:
            raw = {"_text": resp.text}
        error = None if resp.status_code < 400 else f"HTTP {resp.status_code}: {resp.text[:200]}"
        return HttpResult(status_code=resp.status_code, raw=raw, latency_ms=latency, error=error)
    except Exception as e:  # transport error / timeout — isolate, never raise
        latency = int((time.monotonic() - start) * 1000)
        return HttpResult(status_code=None, raw=None, latency_ms=latency, error=f"{type(e).__name__}: {e}")
    finally:
        if own:
            await client.aclose()
