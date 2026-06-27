import pytest
from datetime import datetime, timezone
from app.schemas import (EvalCase, Turn, TargetConfig, JudgeConfig, HttpResult,
                         JudgeResult, DimensionScore)
from app.runner.orchestrator import run_evaluation
from app.db.models import Run, RunCase

TARGET = TargetConfig(name="t", base_url="https://x.test", endpoint_path="/chat",
                      request_template={"message": "{{turns[-1].content}}"},
                      response_extractor={"answer": "$.answer"})
JUDGE = JudgeConfig(provider_model="openai/gpt-4o")
CASES = [EvalCase(external_id=str(i), turns=[Turn(content=f"q{i}")]) for i in range(2)]


def _ok_call(answer):
    async def _fn(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": answer}, latency_ms=10)
    return _fn


def _ok_judge(res):
    def _fn(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return res
    return _fn


@pytest.mark.asyncio
async def test_run_evaluation_updates_existing_run(db_session):
    pending = Run(status="pending", judge_provider="openai", judge_model="gpt-4o",
                  judge_params={}, judge_prompt_version="v1", started_at=datetime.now(timezone.utc))
    db_session.add(pending)
    db_session.commit()
    pid = pending.id

    jr = JudgeResult(scores=[DimensionScore(dimension="relevance", score=4, rationale="")],
                     overall_score=4.0, passed=True)
    report = await run_evaluation(CASES, TARGET, JUDGE, session=db_session, run_id=pid,
                                  call_fn=_ok_call("hi"), judge_fn=_ok_judge(jr))

    assert report.run_id == pid
    assert db_session.query(Run).count() == 1          # updated, not created anew
    assert db_session.get(Run, pid).status == "done"
    assert db_session.query(RunCase).filter_by(run_id=pid).count() == 2
