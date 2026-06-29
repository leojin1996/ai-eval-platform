from __future__ import annotations
from app.schemas import CaseEvidence
from app.whitebox.locale import AnalysisLocale, analysis_language_rule

ANALYZE_PROMPT_VERSION = "v1"


def build_system(locale: AnalysisLocale = "en") -> str:
    return (
        "You are a senior engineer diagnosing why an AI service gave a failing answer. "
        "Use the tools to read the service's source code and logs. Then return ONLY a JSON "
        'object: {"root_cause": str, "evidence": [{"kind":"code|log","ref":"file:line or log ref","note":str}], '
        '"suggested_fix": str, "confidence": 0..1}. Cite concrete file:line or log references.\n\n'
        f"{analysis_language_rule(locale)}"
    )


def build_user(ev: CaseEvidence) -> str:
    import json
    parts = [f"Question: {ev.question}", f"Answer (failing): {ev.answer}"]
    if ev.golden_answer:
        parts.append(f"Reference answer: {ev.golden_answer}")
    if ev.scores:
        parts.append("Scores: " + json.dumps([s.model_dump() for s in ev.scores]))
    if ev.judge_rationale:
        parts.append(f"Judge rationale: {ev.judge_rationale}")
    if ev.response_raw:
        parts.append("Raw target response: " + json.dumps(ev.response_raw)[:1500])
    if ev.error:
        parts.append(f"Error: {ev.error}")
    return "\n".join(parts)


def force_final_message(locale: AnalysisLocale) -> str:
    if locale == "zh":
        return "你已经收集了足够的上下文。请立即仅返回 JSON 诊断对象，不要再调用任何工具。"
    return (
        "You have gathered enough context. "
        "Respond NOW with ONLY the JSON diagnosis object — do not call any more tools."
    )
