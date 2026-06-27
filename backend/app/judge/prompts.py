from __future__ import annotations
from app.schemas import EvalCase
from app.judge.dimensions import DIMENSION_GUIDE

PROMPT_VERSION = "v1"


def build_system(dimensions: list[str], instructions: str | None = None) -> str:
    lines = [f"- {d}: {DIMENSION_GUIDE.get(d, d)}" for d in dimensions]
    parts = [
        "You are a strict evaluator of an AI customer-service assistant. "
        "Score the assistant's answer on each dimension from 1 (poor) to 5 (excellent).\n"
        "Dimensions:\n" + "\n".join(lines)
    ]
    if instructions and instructions.strip():
        parts.append(
            "Additional evaluation instructions from the user:\n"
            f"{instructions.strip()}\n"
            "Apply these instructions when scoring, but you MUST still respond in the "
            "exact JSON format described below."
        )
    parts.append(
        "Respond with ONLY a JSON object of the form:\n"
        '{"scores": [{"dimension": "<name>", "score": <1-5>, "rationale": "<short>"}], '
        '"overall_rationale": "<short>"}'
    )
    return "\n\n".join(parts)


def build_user(case: EvalCase, answer: str) -> str:
    parts = [f"User question:\n{case.last_user_message}", f"Assistant answer:\n{answer}"]
    if case.golden_answer:
        parts.append(f"Reference/golden answer:\n{case.golden_answer}")
    return "\n\n".join(parts)
