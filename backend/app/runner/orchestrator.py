from __future__ import annotations
import asyncio
from datetime import datetime, timezone
from app.schemas import EvalCase, TargetConfig, JudgeConfig, CaseResult, RunReport
from app.adapter.target_adapter import build_request, extract
from app.runner.target_client import call_target
from app.judge.judge import judge_case


async def _eval_one(
    case, target, judge, sem, pass_threshold, token, call_fn, judge_fn, run_id=None,
    *, should_cancel=None,
) -> CaseResult:
    while True:
        if should_cancel and should_cancel():
            return CaseResult(external_id=case.external_id, error="cancelled")
        try:
            await asyncio.wait_for(sem.acquire(), timeout=0.5)
            break
        except asyncio.TimeoutError:
            continue
    try:
        if should_cancel and should_cancel():
            return CaseResult(external_id=case.external_id, error="cancelled")
        result = CaseResult(external_id=case.external_id)
        try:
            # warm-up turns (all but the last): establish server-side session
            session_id = None
            if len(case.turns) > 1:
                session_id = f"eval-{run_id or 0}-{case.external_id}"
                for turn in case.turns[:-1]:
                    warm = EvalCase(
                        external_id=case.external_id,
                        turns=[turn],
                        metadata=case.metadata,
                    )
                    warm_spec = build_request(warm, target, token=token, session_id=session_id)
                    await call_fn(warm_spec)  # fire-and-forget: warm server-side session

            # final (judged) turn
            spec = build_request(case, target, token=token, session_id=session_id)
            result.request_payload = spec.json_body
            http = await call_fn(spec)
            result.response_raw = http.raw
            result.latency_ms = http.latency_ms
            if http.error:
                result.error = http.error
                return result
            extracted = extract(http.raw or {}, target) or {}
            result.target_usage = extracted.get("usage") or {}
            answer = extracted.get("answer")
            result.answer = answer
            if not answer:
                result.error = "no answer extracted from response"
                return result
            # judge_fn is synchronous (litellm.completion blocks); run it off the
            # event loop so `concurrency` actually parallelizes LLM judging.
            result.judge = await asyncio.to_thread(
                judge_fn, case, answer, judge, pass_threshold=pass_threshold
            )
        except Exception as e:  # isolate any per-case failure (build/call/extract/judge)
            result.error = f"{type(e).__name__}: {e}"
        return result
    finally:
        sem.release()


def _summary(cases: list[CaseResult], *, total: int | None = None) -> dict:
    judged = [c for c in cases if c.judge is not None]
    passed = sum(1 for c in judged if c.judge.passed)
    errors = sum(1 for c in cases if c.error)
    dim_totals: dict[str, list[int]] = {}
    for c in judged:
        for s in c.judge.scores:
            dim_totals.setdefault(s.dimension, []).append(s.score)
    dim_avg = {d: round(sum(v) / len(v), 3) for d, v in dim_totals.items()}
    lat = sorted(c.latency_ms for c in cases if c.latency_ms is not None)
    p95 = lat[int(len(lat) * 0.95) - 1] if lat else None
    usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "llm_calls": 0}
    for c in cases:
        target_usage = c.target_usage or {}
        usage["prompt_tokens"] += int(target_usage.get("prompt_tokens") or 0)
        usage["completion_tokens"] += int(target_usage.get("completion_tokens") or 0)
        usage["total_tokens"] += int(target_usage.get("total_tokens") or 0)
        usage["llm_calls"] += int(target_usage.get("llm_calls") or 0)
    case_total = total if total is not None else len(cases)
    completed = len(cases)
    out = {
        "total": case_total,
        "completed": completed,
        "progress_pct": round(completed / case_total * 100, 1) if case_total else 0.0,
        "judged": len(judged),
        "passed": passed,
        "errors": errors,
        "pass_rate": round(passed / len(judged), 3) if judged else 0.0,
        "dimension_avg": dim_avg,
        "latency_p95_ms": p95,
        "target_usage": usage,
    }
    if cases:
        out["last_completed_id"] = cases[-1].external_id
    return out


def _case_to_row(run_id: int, result: CaseResult, eval_case_id: int | None = None):
    from app.db.models import RunCase
    return RunCase(
        run_id=run_id, eval_case_id=eval_case_id,
        external_id=result.external_id, request_payload=result.request_payload,
        response_raw=result.response_raw, answer=result.answer, latency_ms=result.latency_ms,
        error=result.error, target_usage=result.target_usage,
        scores=[s.model_dump() for s in result.judge.scores] if result.judge else [],
        overall_score=result.judge.overall_score if result.judge else None,
        passed=result.judge.passed if result.judge else None,
        judge_rationale=result.judge.rationale if result.judge else None,
        failure_record=result.judge.failure_record if result.judge else {},
    )


def _init_run_progress(session, run_id: int, total: int) -> None:
    from app.db.models import Run
    run = session.get(Run, run_id)
    run.summary = {
        "total": total,
        "completed": 0,
        "progress_pct": 0.0,
        "judged": 0,
        "passed": 0,
        "errors": 0,
        "pass_rate": 0.0,
    }
    session.commit()


def _persist_case_progress(session, run_id: int, result: CaseResult,
                           completed: list[CaseResult], total: int,
                           eval_case_id: int | None = None) -> None:
    from app.db.models import Run
    completed.append(result)
    session.add(_case_to_row(run_id, result, eval_case_id=eval_case_id))
    run = session.get(Run, run_id)
    run.summary = _summary(completed, total=total)
    session.commit()


def _persist(session, target, judge, repo_id, report, run_id=None, *, incremental=False,
             eval_case_ids: dict[str, int] | None = None) -> int:
    from app.db.models import Run, RunCase
    provider = judge.provider_model.split("/", 1)[0]
    model = judge.provider_model.split("/", 1)[-1]
    if run_id is not None:
        run = session.get(Run, run_id)
        run.status = "done"
        run.finished_at = datetime.now(timezone.utc)
        run.summary = report.summary
        if not run.judge_provider:
            run.judge_provider, run.judge_model = provider, model
    else:
        run = Run(
            target_config_id=None, repo_id=repo_id,
            judge_provider=provider, judge_model=model,
            judge_params={"temperature": judge.temperature},
            judge_prompt_version=judge.prompt_version,
            status="done", started_at=datetime.now(timezone.utc),
            finished_at=datetime.now(timezone.utc), summary=report.summary,
            config_snapshot={"target": target.model_dump(), "judge": judge.model_dump()},
        )
        session.add(run)
    session.flush()
    if not incremental:
        ids = eval_case_ids or {}
        for c in report.cases:
            session.add(RunCase(
                run_id=run.id, eval_case_id=ids.get(c.external_id),
                external_id=c.external_id, request_payload=c.request_payload,
                response_raw=c.response_raw, answer=c.answer, latency_ms=c.latency_ms, error=c.error,
                target_usage=c.target_usage,
                scores=[s.model_dump() for s in c.judge.scores] if c.judge else [],
                overall_score=c.judge.overall_score if c.judge else None,
                passed=c.judge.passed if c.judge else None,
                judge_rationale=c.judge.rationale if c.judge else None,
                failure_record=c.judge.failure_record if c.judge else {},
            ))
    session.commit()
    return run.id


async def run_evaluation(cases, target, judge, *, session=None, run_id=None, repo_id=None,
                         concurrency=4, pass_threshold=3.5, target_token=None,
                         target_timeout: float = 120.0,
                         call_fn=call_target, judge_fn=judge_case,
                         should_cancel=None,
                         eval_case_ids: dict[str, int] | None = None) -> RunReport:
    async def _call(spec):
        return await call_fn(spec, timeout=target_timeout)

    sem = asyncio.Semaphore(concurrency)
    total = len(cases)
    incremental = session is not None and run_id is not None
    completed: list[CaseResult] = []
    persist_lock = asyncio.Lock()
    eval_case_id_map: dict[str, int] = eval_case_ids or {}

    if incremental:
        _init_run_progress(session, run_id, total)

    async def _run_one(case):
        if should_cancel and should_cancel():
            result = CaseResult(external_id=case.external_id, error="cancelled")
            if incremental:
                async with persist_lock:
                    _persist_case_progress(session, run_id, result, completed, total,
                                           eval_case_id=eval_case_id_map.get(case.external_id))
            return result
        result = await _eval_one(
            case, target, judge, sem, pass_threshold, target_token, _call, judge_fn, run_id=run_id,
            should_cancel=should_cancel,
        )
        if incremental:
            async with persist_lock:
                _persist_case_progress(session, run_id, result, completed, total,
                                       eval_case_id=eval_case_id_map.get(case.external_id))
        return result

    results = await asyncio.gather(*[_run_one(c) for c in cases])
    report = RunReport(
        target_name=target.name, judge_provider_model=judge.provider_model,
        judge_prompt_version=judge.prompt_version, total=len(results),
        summary=_summary(results, total=total), cases=results,
    )
    if session is not None:
        if incremental and should_cancel and should_cancel():
            from app.runner.cancel import RunCancelled, finalize_cancel
            from app.db.models import Run
            run = session.get(Run, run_id)
            finalize_cancel(session, run)
            report.run_id = run_id
            raise RunCancelled()
        report.run_id = _persist(
            session, target, judge, repo_id, report, run_id=run_id, incremental=incremental,
            eval_case_ids=eval_case_id_map,
        )
    return report
