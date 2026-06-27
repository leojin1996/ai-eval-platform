import pytest
from pydantic import ValidationError
from app.schemas import Turn, EvalCase, JudgeConfig


def test_eval_case_requires_at_least_one_turn():
    with pytest.raises(ValidationError):
        EvalCase(external_id="1", turns=[])


def test_eval_case_last_user_message():
    case = EvalCase(external_id="1", turns=[Turn(content="hello")])
    assert case.last_user_message == "hello"


def test_judge_config_defaults_to_temperature_zero():
    cfg = JudgeConfig(provider_model="openai/gpt-4o")
    assert cfg.temperature == 0.0
    assert cfg.prompt_version == "v1"
