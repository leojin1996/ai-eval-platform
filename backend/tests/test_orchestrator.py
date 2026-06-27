import pytest
from app.schemas import (EvalCase, Turn, TargetConfig, AuthConfig, JudgeConfig,
                         HttpResult, JudgeResult, DimensionScore)
from app.runner.orchestrator import run_evaluation

TARGET = TargetConfig(name="t", base_url="https://x.test", endpoint_path="/chat",
                      request_template={"message": "{{turns[-1].content}}"},
                      response_extractor={"answer": "$.answer"})
JUDGE = JudgeConfig(provider_model="openai/gpt-4o")
CASES = [EvalCase(external_id=str(i), turns=[Turn(content=f"q{i}")]) for i in range(3)]


def _ok_call(answer):
    async def _fn(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": answer}, latency_ms=10)
    return _fn


def _ok_judge(res):
    def _fn(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return res
    return _fn


@pytest.mark.asyncio
async def test_run_evaluation_happy_path():
    judge_res = JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                            overall_score=5.0, passed=True)
    report = await run_evaluation(CASES, TARGET, JUDGE,
                                  call_fn=_ok_call("hello"), judge_fn=_ok_judge(judge_res))
    assert report.total == 3
    assert all(c.answer == "hello" and c.judge.passed for c in report.cases)


@pytest.mark.asyncio
async def test_run_evaluation_isolates_http_error():
    async def _err_call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=500, raw=None, latency_ms=5, error="HTTP 500")

    def _judge_should_not_run(*a, **k):
        raise AssertionError("judge must not run when answer missing")

    report = await run_evaluation(CASES, TARGET, JUDGE,
                                  call_fn=_err_call, judge_fn=_judge_should_not_run)
    assert report.total == 3
    assert all(c.error == "HTTP 500" and c.judge is None for c in report.cases)


@pytest.mark.asyncio
async def test_run_evaluation_isolates_unexpected_exception():
    """An unexpected exception in one case must NOT abort the whole run.

    Cases that succeed should still be fully judged; the failing case gets
    a non-None .error and the run returns normally (no raise).
    """
    judge_res = JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                            overall_score=5.0, passed=True)

    # call_fn raises RuntimeError for case index 1, succeeds for others
    async def _mixed_call(spec, timeout=30.0, client=None):
        if spec.json_body and spec.json_body.get("message") == "q1":
            raise RuntimeError("simulated network explosion")
        return HttpResult(status_code=200, raw={"answer": "hello"}, latency_ms=10)

    report = await run_evaluation(CASES, TARGET, JUDGE,
                                  call_fn=_mixed_call, judge_fn=_ok_judge(judge_res))

    assert report.total == 3, "run must complete and return all cases"

    failing = [c for c in report.cases if c.external_id == "1"]
    assert len(failing) == 1
    assert failing[0].error is not None, "failing case must record the error"
    assert failing[0].judge is None, "failing case must not have a judge result"

    sibling_cases = [c for c in report.cases if c.external_id != "1"]
    assert all(c.judge is not None and c.judge.passed for c in sibling_cases), \
        "sibling cases must still be judged"


@pytest.mark.asyncio
async def test_run_evaluation_updates_progress_incrementally(db_session):
    from app.db.models import Run, RunCase
    run = Run(status="running", judge_provider="openai", judge_model="gpt-4o",
              judge_params={}, judge_prompt_version="v1",
              config_snapshot={"judge": JUDGE.model_dump()})
    db_session.add(run); db_session.commit()
    judge_res = JudgeResult(scores=[DimensionScore(dimension="relevance", score=4, rationale="")],
                            overall_score=4.0, passed=True)
    report = await run_evaluation(CASES, TARGET, JUDGE, session=db_session, run_id=run.id,
                                  call_fn=_ok_call("hi"), judge_fn=_ok_judge(judge_res))
    assert report.run_id == run.id
    run = db_session.get(Run, run.id)
    assert run.status == "done"
    assert run.summary["total"] == 3
    assert run.summary["completed"] == 3
    assert run.summary["progress_pct"] == 100.0
    assert run.summary["last_completed_id"] is not None
    assert db_session.query(RunCase).filter_by(run_id=run.id).count() == 3


@pytest.mark.asyncio
async def test_run_evaluation_persists_when_session_given(db_session):
    from app.db.models import Run, RunCase
    judge_res = JudgeResult(scores=[DimensionScore(dimension="relevance", score=4, rationale="")],
                            overall_score=4.0, passed=True)
    report = await run_evaluation(CASES, TARGET, JUDGE, session=db_session,
                                  call_fn=_ok_call("hi"), judge_fn=_ok_judge(judge_res))
    assert report.run_id is not None
    assert db_session.query(Run).count() == 1
    assert db_session.query(RunCase).count() == 3


@pytest.mark.asyncio
async def test_run_evaluation_skips_queued_cases_after_cancel(db_session):
    """Cases waiting on the semaphore must not call the target after cancel."""
    import asyncio
    from app.db.models import Run
    from app.runner.cancel import RunCancelled

    run = Run(status="running", judge_provider="openai", judge_model="gpt-4o",
              judge_params={}, judge_prompt_version="v1",
              config_snapshot={"judge": JUDGE.model_dump()})
    db_session.add(run)
    db_session.commit()

    gate = asyncio.Event()
    entered_first = asyncio.Event()
    cancel_flag = {"value": False}
    target_calls: list[str] = []

    async def gated_call(spec, timeout=30.0, client=None):
        msg = spec.json_body.get("message") if spec.json_body else None
        target_calls.append(msg)
        if msg == "q0":
            entered_first.set()
            await gate.wait()
        return HttpResult(status_code=200, raw={"answer": "hi"}, latency_ms=1)

    judge_res = JudgeResult(scores=[DimensionScore(dimension="relevance", score=4, rationale="")],
                            overall_score=4.0, passed=True)
    task = asyncio.create_task(run_evaluation(
        CASES[:2], TARGET, JUDGE, session=db_session, run_id=run.id,
        concurrency=1, call_fn=gated_call, judge_fn=_ok_judge(judge_res),
        should_cancel=lambda: cancel_flag["value"],
    ))
    await entered_first.wait()
    cancel_flag["value"] = True
    gate.set()

    with pytest.raises(RunCancelled):
        await task

    assert target_calls == ["q0"]
    run = db_session.get(Run, run.id)
    assert run.status == "cancelled"


@pytest.mark.asyncio
async def test_run_evaluation_persists_target_usage(db_session):
    from app.db.models import Run, RunCase
    target = TargetConfig(name="t", base_url="https://x.test", endpoint_path="/chat",
                          request_template={"message": "{{turns[-1].content}}"},
                          response_extractor={"answer": "$.answer"})
    judge_res = JudgeResult(scores=[DimensionScore(dimension="relevance", score=4, rationale="")],
                            overall_score=4.0, passed=True)

    async def _usage_call(spec, timeout=30.0, client=None):
        return HttpResult(
            status_code=200,
            raw={"answer": "hi", "usage": {"prompt_tokens": 10, "completion_tokens": 4, "total_tokens": 14, "llm_calls": 2}},
            latency_ms=10,
        )

    report = await run_evaluation(CASES[:2], target, JUDGE, session=db_session,
                                  call_fn=_usage_call, judge_fn=_ok_judge(judge_res))
    assert report.summary["target_usage"] == {
        "prompt_tokens": 20,
        "completion_tokens": 8,
        "total_tokens": 28,
        "llm_calls": 4,
    }

    run = db_session.get(Run, report.run_id)
    assert run.summary["target_usage"]["total_tokens"] == 28
    assert run.summary["target_usage"]["llm_calls"] == 4
    rows = db_session.query(RunCase).order_by(RunCase.id.asc()).all()
    assert [row.target_usage["total_tokens"] for row in rows] == [14, 14]
    assert [row.target_usage["llm_calls"] for row in rows] == [2, 2]
