from __future__ import annotations
import json
from app.schemas import EvalCase, JudgeConfig, JudgeResult, DimensionScore
from app.judge.dimensions import DEFAULT_DIMENSIONS
from app.judge.prompts import build_system, build_user
from app.judge.llm_client import complete


def _parse(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
    return json.loads(text)


def judge_case(case: EvalCase, answer: str, config: JudgeConfig, *,
               complete_fn=complete, pass_threshold: float = 3.5) -> JudgeResult:
    dims = case.dimensions or DEFAULT_DIMENSIONS
    system = build_system(dims, config.instructions)
    user = build_user(case, answer)

    data = None
    for attempt in range(2):
        sys_prompt = system if attempt == 0 else system + "\n\nReturn STRICT valid JSON only, no prose."
        raw = complete_fn(config, sys_prompt, user, json_mode=True)
        try:
            data = _parse(raw)
            if not isinstance(data, dict):
                raise ValueError(f"expected JSON object, got {type(data).__name__}")
            break
        except (json.JSONDecodeError, ValueError):
            data = None
    if data is None:
        raise ValueError("Judge returned unparseable JSON after retry")

    scores = [DimensionScore(dimension=s["dimension"], score=int(s["score"]),
                             rationale=s.get("rationale", "")) for s in data.get("scores", [])]
    overall = round(sum(s.score for s in scores) / len(scores), 3) if scores else 0.0
    failed = [s.dimension for s in scores if s.score < pass_threshold]
    min_dim = min(scores, key=lambda s: s.score).dimension if scores else None
    return JudgeResult(
        scores=scores,
        overall_score=overall,
        passed=bool(scores) and overall >= pass_threshold,
        rationale=data.get("overall_rationale", ""),
        failure_record={"failed_dimensions": failed, "min_dimension": min_dim},
    )
