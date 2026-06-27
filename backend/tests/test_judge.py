import json
import pytest
from app.schemas import EvalCase, Turn, JudgeConfig
from app.judge.judge import judge_case
from app.judge.dimensions import DEFAULT_DIMENSIONS

CASE = EvalCase(external_id="1", turns=[Turn(content="Do you ship to NZ?")], golden_answer="Yes, we ship to NZ.")
CFG = JudgeConfig(provider_model="openai/gpt-4o")


def _canned(payload):
    def _fn(config, system, user, json_mode=True):
        return json.dumps(payload)
    return _fn


def test_judge_parses_scores_and_computes_overall():
    payload = {"scores": [{"dimension": d, "score": 4, "rationale": "ok"} for d in DEFAULT_DIMENSIONS],
               "overall_rationale": "good"}
    res = judge_case(CASE, "Yes we do.", CFG, complete_fn=_canned(payload), pass_threshold=3.5)
    assert res.overall_score == 4.0
    assert res.passed is True
    assert len(res.scores) == len(DEFAULT_DIMENSIONS)
    assert res.failure_record["failed_dimensions"] == []


def test_judge_marks_failed_dimensions_and_not_passed():
    scores = [{"dimension": "correctness", "score": 2, "rationale": "wrong"},
              {"dimension": "relevance", "score": 3, "rationale": "meh"}]
    payload = {"scores": scores, "overall_rationale": "bad"}
    res = judge_case(CASE, "No idea.", CFG, complete_fn=_canned(payload), pass_threshold=3.5)
    assert res.passed is False
    assert "correctness" in res.failure_record["failed_dimensions"]


def test_judge_injects_user_instructions_into_system_prompt():
    captured = {}

    def _fn(config, system, user, json_mode=True):
        captured["system"] = system
        payload = {"scores": [{"dimension": d, "score": 4, "rationale": "ok"} for d in DEFAULT_DIMENSIONS],
                   "overall_rationale": "good"}
        return json.dumps(payload)

    cfg = JudgeConfig(provider_model="openai/gpt-4o", instructions="Penalize invented policies.")
    judge_case(CASE, "Yes we do.", cfg, complete_fn=_fn)
    assert "Penalize invented policies." in captured["system"]
    assert "Additional evaluation instructions" in captured["system"]


def test_judge_omits_instructions_when_absent():
    captured = {}

    def _fn(config, system, user, json_mode=True):
        captured["system"] = system
        payload = {"scores": [{"dimension": d, "score": 4, "rationale": "ok"} for d in DEFAULT_DIMENSIONS],
                   "overall_rationale": "good"}
        return json.dumps(payload)

    judge_case(CASE, "Yes we do.", CFG, complete_fn=_fn)
    assert "Additional evaluation instructions" not in captured["system"]


def test_judge_config_blank_instructions_normalized_to_none():
    cfg = JudgeConfig(provider_model="openai/gpt-4o", instructions="   ")
    assert cfg.instructions is None


def test_judge_retries_once_on_malformed_json_then_raises():
    calls = {"n": 0}

    def _bad(config, system, user, json_mode=True):
        calls["n"] += 1
        return "not json at all"

    with pytest.raises(ValueError):
        judge_case(CASE, "x", CFG, complete_fn=_bad)
    assert calls["n"] == 2
