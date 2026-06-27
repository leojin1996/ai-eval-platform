import json
import app.judge.llm_client as mod
from app.schemas import JudgeConfig

def test_complete_with_tools_parses_tool_calls(monkeypatch):
    captured = {}
    def fake(**kw):
        captured.update(kw)
        tc = type("TC", (), {"id": "c1", "function": type("F", (), {"name": "read_file", "arguments": '{"rel":"a.py"}'})()})
        msg = type("M", (), {"content": None, "tool_calls": [tc]})
        return type("R", (), {"choices": [type("C", (), {"message": msg})()]})()
    monkeypatch.setattr(mod.litellm, "completion", fake)
    cfg = JudgeConfig(provider_model="openai/gpt-5.5")
    out = mod.complete_with_tools(cfg, [{"role": "user", "content": "x"}], [{"type": "function"}])
    assert out["tool_calls"][0]["name"] == "read_file"
    assert json.loads(out["tool_calls"][0]["arguments"])["rel"] == "a.py"
    assert captured["tools"] == [{"type": "function"}]


def test_completion_retries_without_temperature_on_value_rejection(monkeypatch):
    """Models that only allow the default temperature (e.g. GPT-5.x) must not hard-fail:
    the call retries once with temperature dropped."""
    attempts = []

    def fake(**kw):
        attempts.append(dict(kw))
        if "temperature" in kw:
            raise Exception("OpenAIException - Unsupported value: 'temperature' does not support 0")
        msg = type("M", (), {"content": "ok", "tool_calls": []})
        return type("R", (), {"choices": [type("C", (), {"message": msg})()]})()

    monkeypatch.setattr(mod.litellm, "completion", fake)
    cfg = JudgeConfig(provider_model="openai/gpt-5.5", temperature=0)
    out = mod.complete(cfg, "sys", "user", json_mode=False)
    assert out == "ok"
    assert len(attempts) == 2  # first with temperature, retry without
    assert "temperature" in attempts[0] and "temperature" not in attempts[1]
