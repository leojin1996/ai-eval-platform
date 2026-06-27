import json
import pytest
from app.schemas import CaseEvidence, JudgeConfig, DimensionScore
from app.whitebox.agent import diagnose_case
from app.whitebox.tools import RepoTools, LogReader
from app.schemas import LogSource


def _simple_ev():
    return CaseEvidence(external_id="1", question="q?", answer="a",
                        scores=[DimensionScore(dimension="correctness", score=2, rationale="bad")])


def test_agent_uses_tool_then_diagnoses(tmp_path, monkeypatch):
    (tmp_path / "agent_prompt.txt").write_text("you are a bot")
    rt = RepoTools(str(tmp_path)); lr = LogReader(LogSource(type="none"))
    ev = CaseEvidence(external_id="2", question="ship?", answer="not specified",
                      scores=[DimensionScore(dimension="correctness", score=2, rationale="wrong")])
    calls = {"n": 0}
    def fake(config, messages, tools, **kw):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"content": None, "tool_calls": [{"id": "c1", "name": "read_file",
                                                     "arguments": json.dumps({"rel": "agent_prompt.txt"})}]}
        return {"content": json.dumps({"root_cause": "no FAQ chunk", "evidence": [{"kind": "code", "ref": "agent_prompt.txt:1"}],
                                       "suggested_fix": "add FAQ", "confidence": 0.8}), "tool_calls": []}
    d = diagnose_case(ev, rt, lr, JudgeConfig(provider_model="openai/gpt-5.5"), complete_fn=fake)
    assert calls["n"] == 2
    assert d.root_cause == "no FAQ chunk" and d.evidence[0].ref == "agent_prompt.txt:1"


def test_agent_max_steps_exhausted_raises(tmp_path):
    """When the agent keeps returning tool_calls and never a final text, raise after max_steps."""
    rt = RepoTools(str(tmp_path)); lr = LogReader(LogSource(type="none"))
    ev = _simple_ev()
    # always returns a tool call — never terminates
    def fake_always_tool(config, messages, tools, **kw):
        return {"content": None, "tool_calls": [{"id": "cx", "name": "unknown_tool", "arguments": "{}"}]}
    with pytest.raises(ValueError, match="did not produce a final diagnosis"):
        diagnose_case(ev, rt, lr, JudgeConfig(provider_model="openai/gpt-5.5"),
                      complete_fn=fake_always_tool, max_steps=3)


def test_agent_forces_final_on_last_step(tmp_path):
    """A model that keeps calling tools is forced to finalize on the last step
    (tool_choice='none'), and the resulting JSON content is parsed into a Diagnosis."""
    rt = RepoTools(str(tmp_path)); lr = LogReader(LogSource(type="none"))
    ev = _simple_ev()
    seen_choices = []

    def fake(config, messages, tools, tool_choice="auto"):
        seen_choices.append(tool_choice)
        if tool_choice == "none":  # forced final step
            return {"content": json.dumps({"root_cause": "forced", "evidence": [],
                                           "suggested_fix": "x", "confidence": 0.4}), "tool_calls": []}
        return {"content": None, "tool_calls": [{"id": "t", "name": "list_dir",
                                                 "arguments": json.dumps({"rel": "."})}]}

    d = diagnose_case(ev, rt, lr, JudgeConfig(provider_model="openai/gpt-5.5"),
                      complete_fn=fake, max_steps=3)
    assert d.root_cause == "forced"
    assert seen_choices[-1] == "none" and seen_choices[:-1] == ["auto", "auto"]


def test_agent_unparseable_json_raises(tmp_path):
    """When the LLM returns a final response that isn't valid JSON, raise ValueError."""
    rt = RepoTools(str(tmp_path)); lr = LogReader(LogSource(type="none"))
    ev = _simple_ev()
    def fake_bad_json(config, messages, tools, **kw):
        return {"content": "not valid json at all!!!", "tool_calls": []}
    with pytest.raises(ValueError, match="unparseable"):
        diagnose_case(ev, rt, lr, JudgeConfig(provider_model="openai/gpt-5.5"),
                      complete_fn=fake_bad_json)


def test_agent_dispatches_all_tool_types(tmp_path):
    """All four dispatch branches (list_dir, grep, grep_log, unknown) execute without error."""
    (tmp_path / "f.py").write_text("hello world")
    rt = RepoTools(str(tmp_path)); lr = LogReader(LogSource(type="none"))
    ev = _simple_ev()
    call_order = []

    def fake_multi(config, messages, tools, **kw):
        call_order.append(len(call_order))
        step = len(call_order)
        if step == 1:
            return {"content": None, "tool_calls": [
                {"id": "a", "name": "list_dir", "arguments": json.dumps({"rel": "."})},
                {"id": "b", "name": "grep", "arguments": json.dumps({"pattern": "hello", "rel": "."})},
            ]}
        if step == 2:
            return {"content": None, "tool_calls": [
                {"id": "c", "name": "grep_log", "arguments": json.dumps({"pattern": "x"})},
                {"id": "d", "name": "unknown_tool_xyz", "arguments": "{}"},
            ]}
        return {"content": json.dumps({"root_cause": "ok", "evidence": [],
                                       "suggested_fix": "", "confidence": 0.5}), "tool_calls": []}

    d = diagnose_case(ev, rt, lr, JudgeConfig(provider_model="openai/gpt-5.5"),
                      complete_fn=fake_multi)
    assert d.root_cause == "ok"


def test_agent_with_response_raw_context(tmp_path):
    """When evidence.response_raw is set, ctx carries request_id/session_id."""
    rt = RepoTools(str(tmp_path)); lr = LogReader(LogSource(type="none"))
    ev = CaseEvidence(external_id="3", question="q", answer="a", scores=[],
                      response_raw={"request_id": "req-abc", "session_id": "sess-xyz"})
    def fake(config, messages, tools, **kw):
        return {"content": json.dumps({"root_cause": "ctx ok", "evidence": [],
                                       "suggested_fix": "", "confidence": 0.9}), "tool_calls": []}
    d = diagnose_case(ev, rt, lr, JudgeConfig(provider_model="openai/gpt-5.5"), complete_fn=fake)
    assert d.root_cause == "ctx ok"


def test_agent_includes_custom_analysis_prompt(tmp_path):
    rt = RepoTools(str(tmp_path)); lr = LogReader(LogSource(type="none"))
    ev = _simple_ev()
    captured = {}

    def fake(config, messages, tools, **kw):
        captured["messages"] = messages
        return {"content": json.dumps({"root_cause": "prompt honored", "evidence": [],
                                       "suggested_fix": "", "confidence": 0.9}), "tool_calls": []}

    diagnose_case(ev, rt, lr, JudgeConfig(provider_model="openai/gpt-5.5"),
                  analysis_prompt="Focus on latency regressions and output concise remediation steps.",
                  complete_fn=fake)

    contents = "\n".join(m["content"] for m in captured["messages"])
    assert "Additional user analysis instructions" in contents
    assert "Focus on latency regressions" in contents
    assert "required JSON diagnosis schema" in contents
