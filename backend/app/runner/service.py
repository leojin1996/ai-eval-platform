from __future__ import annotations
import asyncio
import os
from datetime import datetime, timezone
from app.db.models import Run, EvalCaseRow, TargetConfigRow
from app.schemas import EvalCase, Turn, TargetConfig, AuthConfig, JudgeConfig
from app.runner.orchestrator import run_evaluation
from app.runner.target_client import call_target
from app.judge.judge import judge_case
from app.runner.cancel import RunCancelled, finalize_cancel, is_cancel_requested, try_cancel_rq_job


def load_run_inputs(session, run_id: int):
    run = session.get(Run, run_id)
    if run is None:
        raise ValueError(f"run {run_id} not found")
    rows = session.query(EvalCaseRow).filter_by(eval_set_id=run.eval_set_id).all()
    cases = [
        EvalCase(external_id=r.external_id, turns=[Turn(**t) for t in r.turns],
                 golden_answer=r.golden_answer, dimensions=r.dimensions, metadata=r.case_metadata or {})
        for r in rows
    ]
    eval_case_ids = {r.external_id: r.id for r in rows}
    tc = session.get(TargetConfigRow, run.target_config_id)
    target = TargetConfig(name=tc.name, base_url=tc.base_url, endpoint_path=tc.endpoint_path,
                          method=tc.method, auth=AuthConfig(**(tc.auth or {})),
                          request_template=tc.request_template, response_extractor=tc.response_extractor)
    judge_data = dict(run.config_snapshot["judge"])
    from app.runtime_config import get_runtime_config
    runtime = get_runtime_config(session)
    if not judge_data.get("api_key_env"):
        judge_data["api_key_env"] = runtime.judge_api_key_env
    if not judge_data.get("api_base") and runtime.llm_api_base:
        judge_data["api_base"] = runtime.llm_api_base
    judge = JudgeConfig(**judge_data)
    return cases, target, judge, run.repo_id, eval_case_ids


def execute_run(run_id: int, *, session_factory=None, call_fn=None, judge_fn=None) -> int:
    own_session = session_factory is None
    if own_session:
        from app.api.deps import SessionLocal
        session_factory = SessionLocal
    session = session_factory()
    try:
        run = session.get(Run, run_id)
        if run is None:
            raise ValueError(f"run {run_id} not found")
        if run.cancel_requested or run.status == "cancelled":
            return run_id
        if run.status in ("done", "failed"):
            return run_id
        run.status = "running"
        run.started_at = datetime.now(timezone.utc)
        session.commit()

        cases, target, judge, repo_id, eval_case_ids = load_run_inputs(session, run_id)
        token = target.auth.token or (os.environ.get(target.auth.token_env) if target.auth.token_env else None)
        params = run.judge_params or {}
        from app.runtime_config import get_runtime_config
        runtime = get_runtime_config(session)
        asyncio.run(run_evaluation(
            cases, target, judge, session=session, run_id=run_id, repo_id=repo_id,
            target_token=token, concurrency=int(params.get("concurrency", 4)),
            pass_threshold=float(params.get("pass_threshold", 3.5)),
            target_timeout=float(runtime.target_request_timeout),
            call_fn=call_fn or call_target, judge_fn=judge_fn or judge_case,
            should_cancel=lambda: is_cancel_requested(session, run_id),
            eval_case_ids=eval_case_ids,
        ))
        run = session.get(Run, run_id)
        if run and run.cancel_requested:
            finalize_cancel(session, run)
            return run_id
        if run and run.repo_id and run.auto_analyze:
            from app.runner.queue import enqueue_analyze
            from app.whitebox.locale import resolve_analysis_locale
            locale = resolve_analysis_locale(config_snapshot=run.config_snapshot)
            enqueue_analyze(run_id, locale)
        return run_id
    except RunCancelled:
        return run_id
    except Exception as e:
        session.rollback()
        run = session.get(Run, run_id)
        if run is not None:
            run.status = "failed"
            run.summary = {"error": f"{type(e).__name__}: {e}"}
            session.commit()
        raise
    finally:
        if own_session:
            session.close()
