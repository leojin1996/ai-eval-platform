from __future__ import annotations
import json
from app.schemas import CaseEvidence, Diagnosis, Evidence, JudgeConfig
from app.judge.llm_client import complete_with_tools
from app.whitebox.tools import openai_tool_specs
from app.whitebox.prompts import build_system, build_user, force_final_message

def _parse(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`"); text = text[4:] if text.lower().startswith("json") else text
    return json.loads(text)

def _dispatch(name, args, repo_tools, log_reader, ctx):
    a = json.loads(args or "{}")
    if name == "list_dir": return repo_tools.list_dir(a.get("rel", "."))
    if name == "read_file": return repo_tools.read_file(a["rel"])
    if name == "grep": return repo_tools.grep(a["pattern"], a.get("rel", "."))
    if name == "grep_log": return log_reader.grep(a["pattern"], ctx)
    return f"unknown tool {name}"

def _build_custom_instruction(analysis_prompt: str) -> str:
    return ("Additional user analysis instructions:\n"
            f"{analysis_prompt}\n\n"
            "Follow these instructions when diagnosing the case, unless they conflict "
            "with tool safety or the required JSON diagnosis schema.")

def diagnose_case(evidence: CaseEvidence, repo_tools, log_reader, config: JudgeConfig, *,
                  analysis_prompt: str | None = None,
                  locale: str = "en",
                  complete_fn=complete_with_tools, max_steps: int = 12) -> Diagnosis:
    from app.whitebox.locale import normalize_analysis_locale

    lang = normalize_analysis_locale(locale)
    ctx = {}
    if evidence.response_raw:
        ctx = {"request_id": evidence.response_raw.get("request_id", ""),
               "session_id": evidence.response_raw.get("session_id", "")}
    messages = [{"role": "system", "content": build_system(lang)}]
    if analysis_prompt and analysis_prompt.strip():
        messages.append({"role": "user", "content": _build_custom_instruction(analysis_prompt.strip())})
    messages.append({"role": "user", "content": build_user(evidence)})
    tools = openai_tool_specs()
    final = None
    for step in range(max_steps):
        # On the last allowed step, force the model to stop exploring and emit the
        # diagnosis (some models, e.g. GPT-5.x, otherwise keep calling tools forever).
        force_final = step == max_steps - 1
        if force_final:
            messages.append({"role": "user", "content": force_final_message(lang)})
        res = complete_fn(config, messages, tools, tool_choice="none" if force_final else "auto")
        if not force_final and res["tool_calls"]:
            messages.append({"role": "assistant", "content": res.get("content"), "tool_calls":
                [{"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["arguments"]}} for c in res["tool_calls"]]})
            for c in res["tool_calls"]:
                try: out = str(_dispatch(c["name"], c["arguments"], repo_tools, log_reader, ctx))
                except Exception as e: out = f"error: {e}"
                messages.append({"role": "tool", "tool_call_id": c["id"], "content": out[:8000]})
            continue
        final = res.get("content"); break
    if final is None:
        raise ValueError("agent did not produce a final diagnosis")
    try: data = _parse(final)
    except Exception:
        raise ValueError("diagnosis JSON unparseable")
    return Diagnosis(root_cause=data.get("root_cause", ""),
                     evidence=[Evidence(**e) for e in data.get("evidence", [])],
                     suggested_fix=data.get("suggested_fix", ""),
                     confidence=float(data.get("confidence", 0.0)))
