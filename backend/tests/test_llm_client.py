import app.judge.llm_client as mod
from app.schemas import JudgeConfig


def test_complete_passes_model_temperature_and_returns_content(monkeypatch):
    captured = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        class M:
            content = '{"ok": true}'
        class C:
            message = M()
        return type("R", (), {"choices": [C()]})()

    monkeypatch.setattr(mod.litellm, "completion", fake_completion)
    cfg = JudgeConfig(provider_model="openai/gpt-4o", temperature=0.0)
    out = mod.complete(cfg, system="you judge", user="case", json_mode=True)
    assert out == '{"ok": true}'
    assert captured["model"] == "openai/gpt-4o"
    assert captured["temperature"] == 0.0
    assert captured["response_format"] == {"type": "json_object"}


def test_complete_reads_api_key_from_env(monkeypatch):
    monkeypatch.setenv("MY_KEY", "sk-xyz")
    captured = {}

    def fake_completion(**kwargs):
        captured.update(kwargs)
        class M: content = "{}"
        class C: message = M()
        return type("R", (), {"choices": [C()]})()

    monkeypatch.setattr(mod.litellm, "completion", fake_completion)
    cfg = JudgeConfig(provider_model="deepseek/deepseek-chat", api_key_env="MY_KEY")
    mod.complete(cfg, system="s", user="u")
    assert captured["api_key"] == "sk-xyz"
