"""Tests for multi-turn evaluation features."""
import json
import pytest
from unittest.mock import AsyncMock, patch
from app.schemas import EvalCase, Turn, TargetConfig, AuthConfig, JudgeConfig
from app.ingest.eval_set_parser import _row_to_case
from app.adapter.target_adapter import _resolve, build_request


# ---- parser tests ----

def test_single_turn_no_prior():
    case = _row_to_case({"question": "Hello"}, 1)
    assert len(case.turns) == 1
    assert case.turns[0].content == "Hello"


def test_multi_turn_prior_turns_json():
    row = {"question": "Final question", "prior_turns": '["Hi there", "How are you?"]'}
    case = _row_to_case(row, 1)
    assert len(case.turns) == 3
    assert case.turns[0].content == "Hi there"
    assert case.turns[1].content == "How are you?"
    assert case.turns[2].content == "Final question"


def test_multi_turn_invalid_json_ignored():
    row = {"question": "Q", "prior_turns": "not json"}
    case = _row_to_case(row, 1)
    assert len(case.turns) == 1  # malformed prior_turns silently ignored


def test_multi_turn_empty_prior():
    row = {"question": "Q", "prior_turns": "[]"}
    case = _row_to_case(row, 1)
    assert len(case.turns) == 1


# ---- adapter tests ----

def test_resolve_session_id():
    case = EvalCase(external_id="1", turns=[Turn(role="user", content="hi")])
    from app.adapter.target_adapter import _resolve
    assert _resolve("session_id", case, session_id="abc-123") == "abc-123"
    assert _resolve("session_id", case, session_id=None) == ""


def test_build_request_session_id_in_body():
    case = EvalCase(external_id="1", turns=[Turn(role="user", content="hi")])
    config = TargetConfig(
        name="t", base_url="http://x", endpoint_path="/chat",
        request_template={"session_id": "{{session_id}}", "message": "{{turns[-1].content}}"}
    )
    spec = build_request(case, config, session_id="sess-42")
    assert spec.json_body["session_id"] == "sess-42"
    assert spec.json_body["message"] == "hi"


# ---- orchestrator multi-turn test ----

@pytest.mark.asyncio
async def test_orchestrator_warmup_calls():
    """Warm-up turns should be called before the final judged turn."""
    from app.runner.orchestrator import _eval_one
    import asyncio

    case = EvalCase(
        external_id="c1",
        turns=[
            Turn(role="user", content="Warm up 1"),
            Turn(role="user", content="Final question"),
        ],
    )
    config = TargetConfig(
        name="t", base_url="http://localhost", endpoint_path="/chat",
        request_template={"session_id": "{{session_id}}", "message": "{{turns[-1].content}}"}
    )
    judge_cfg = JudgeConfig(provider_model="openai/gpt-4o-mini")

    call_log = []

    from app.schemas import HttpResult

    async def mock_call(spec):
        call_log.append(spec.json_body.get("message", ""))
        return HttpResult(status_code=200, raw={"answer": "test answer"}, latency_ms=100)

    def mock_judge(case, answer, judge, **kwargs):
        from app.schemas import JudgeResult
        return JudgeResult(overall_score=4.0, passed=True, rationale="ok")

    sem = asyncio.Semaphore(4)
    result = await _eval_one(case, config, judge_cfg, sem, 3.5, None, mock_call, mock_judge, run_id=42)

    assert len(call_log) == 2
    assert call_log[0] == "Warm up 1"   # warm-up call
    assert call_log[1] == "Final question"  # judged call
    assert result.judge is not None
    assert result.judge.passed is True
