import httpx
import pytest
import respx
from app.schemas import RequestSpec
from app.runner.target_client import call_target

SPEC = RequestSpec(url="https://svc.example.com/api/v1/chat", method="POST",
                   headers={"Authorization": "Bearer t"}, json_body={"message": "hi"})


@respx.mock
@pytest.mark.asyncio
async def test_call_target_success():
    respx.post("https://svc.example.com/api/v1/chat").mock(
        return_value=httpx.Response(200, json={"answer": "hello"})
    )
    res = await call_target(SPEC, timeout=5.0)
    assert res.error is None
    assert res.status_code == 200
    assert res.raw == {"answer": "hello"}
    assert res.latency_ms >= 0


@respx.mock
@pytest.mark.asyncio
async def test_call_target_http_500_sets_error():
    respx.post("https://svc.example.com/api/v1/chat").mock(
        return_value=httpx.Response(500, text="boom")
    )
    res = await call_target(SPEC, timeout=5.0)
    assert res.status_code == 500
    assert res.error is not None


@respx.mock
@pytest.mark.asyncio
async def test_call_target_timeout_sets_error_not_raise():
    respx.post("https://svc.example.com/api/v1/chat").mock(
        side_effect=httpx.ConnectTimeout("timeout")
    )
    res = await call_target(SPEC, timeout=0.5)
    assert res.error is not None
    assert res.raw is None
