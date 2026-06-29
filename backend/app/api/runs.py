from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException, Response
from app.api.deps import get_session
from app.api.schemas_api import AnalyzeRunIn, RunIn, RunOut, RunStatusOut
from app.db.models import EvalSet, EvalCaseRow, Run, RunCase, TargetConfigRow, RepoRow
from app.schemas import RunReport, CaseResult, JudgeResult, DimensionScore
from app.runner.queue import enqueue_run, enqueue_analyze
from app.runner.cancel import finalize_cancel, is_rq_job_active, try_cancel_rq_job
from app.report.export import to_html, to_markdown, to_json

router = APIRouter()


def _enqueue_run(session, run: Run) -> str:
    job_id = enqueue_run(run.id)
    run.rq_job_id = job_id
    session.commit()
    return job_id


def _clone_run_from_source(session, source: Run) -> Run:
    if source.repo_id is not None:
        repo = session.get(RepoRow, source.repo_id)
        if repo is None or repo.clone_status != "ready":
            raise HTTPException(400, "repo not ready (clone must finish before it can be used)")
    run = Run(
        eval_set_id=source.eval_set_id,
        target_config_id=source.target_config_id,
        repo_id=source.repo_id,
        judge_provider=source.judge_provider,
        judge_model=source.judge_model,
        judge_params=dict(source.judge_params or {}),
        judge_prompt_version=source.judge_prompt_version,
        status="pending",
        config_snapshot=dict(source.config_snapshot or {}),
        analyze_model=source.analyze_model,
        analysis_prompt=source.analysis_prompt,
        auto_analyze=source.auto_analyze,
    )
    session.add(run)
    session.commit()
    _enqueue_run(session, run)
    return run


def _normalize_provider_model(provider_model: str) -> str:
    """Bare model names (e.g. ``gpt-4o``) get an ``openai/`` provider prefix so
    LiteLLM and the provider/model split stay consistent."""
    provider_model = provider_model.strip()
    return provider_model if "/" in provider_model else f"openai/{provider_model}"


@router.post("/runs", response_model=RunOut)
def create_run(body: RunIn, session=Depends(get_session)):
    if body.repo_id is not None:
        repo = session.get(RepoRow, body.repo_id)
        if repo is None or repo.clone_status != "ready":
            raise HTTPException(400, "repo not ready (clone must finish before it can be used)")
    # The API key and base URL are configured server-side; default to the
    # configured values when the client doesn't (and shouldn't) send them.
    from app.runtime_config import get_runtime_config
    runtime = get_runtime_config(session)
    if not body.judge.api_key_env:
        body.judge.api_key_env = runtime.judge_api_key_env
    if not body.judge.api_base and runtime.llm_api_base:
        body.judge.api_base = runtime.llm_api_base
    body.judge.provider_model = _normalize_provider_model(body.judge.provider_model)
    provider, _, model = body.judge.provider_model.partition("/")
    analysis_locale = body.analysis_locale or "en"
    run = Run(
        eval_set_id=body.eval_set_id, target_config_id=body.target_config_id, repo_id=body.repo_id,
        judge_provider=provider, judge_model=model or provider,
        judge_params={"temperature": body.judge.temperature, "concurrency": body.concurrency,
                      "pass_threshold": body.pass_threshold},
        judge_prompt_version=body.judge.prompt_version, status="pending",
        config_snapshot={"judge": body.judge.model_dump(),
                         "analysis": {"model": body.analysis_model, "prompt": body.analysis_prompt,
                                      "locale": analysis_locale}},
        analyze_model=body.analysis_model,
        analysis_prompt=body.analysis_prompt,
        auto_analyze=body.auto_analyze,
    )
    session.add(run); session.commit()
    _enqueue_run(session, run)
    return RunOut(run_id=run.id, status="pending")


@router.get("/runs")
def list_runs(session=Depends(get_session)):
    out = []
    for r in session.query(Run).order_by(Run.id.desc()).all():
        target = session.get(TargetConfigRow, r.target_config_id) if r.target_config_id else None
        eval_set = session.get(EvalSet, r.eval_set_id) if r.eval_set_id else None
        repo = session.get(RepoRow, r.repo_id) if r.repo_id else None
        out.append({"id": r.id, "status": r.status,
                    "judge_provider_model": f"{r.judge_provider}/{r.judge_model}",
                    "target_config_id": r.target_config_id,
                    "eval_set_id": r.eval_set_id,
                    "repo_id": repo.id if repo else None,
                    "repo_name": (repo.name or repo.git_url) if repo else None,
                    "repo_branch": repo.ref if repo else None,
                    "target_name": target.name if target else None,
                    "eval_set_name": eval_set.name if eval_set else None,
                    "pass_rate": (r.summary or {}).get("pass_rate"),
                    "started_at": r.started_at.isoformat() if r.started_at else None})
    return out


@router.get("/runs/{run_id}", response_model=RunStatusOut)
def get_run(run_id: int, session=Depends(get_session)):
    r = session.get(Run, run_id)
    if r is None:
        raise HTTPException(404, "run not found")
    target = session.get(TargetConfigRow, r.target_config_id) if r.target_config_id else None
    eval_set = session.get(EvalSet, r.eval_set_id) if r.eval_set_id else None
    repo = session.get(RepoRow, r.repo_id) if r.repo_id else None
    return RunStatusOut(id=r.id, status=r.status, cancel_requested=bool(r.cancel_requested),
                        judge_provider=r.judge_provider,
                        judge_model=r.judge_model, judge_prompt_version=r.judge_prompt_version,
                        target_name=target.name if target else None,
                        eval_set_name=eval_set.name if eval_set else None,
                        repo_id=repo.id if repo else None,
                        repo_name=(repo.name or repo.git_url) if repo else None,
                        repo_branch=repo.ref if repo else None,
                        summary=r.summary or {},
                        started_at=r.started_at.isoformat() if r.started_at else None,
                        finished_at=r.finished_at.isoformat() if r.finished_at else None,
                        analysis_status=r.analysis_status or "none",
                        analysis_summary=r.analysis_summary or {})


def _rebuild_report(session, run: Run) -> RunReport:
    cases = []
    for rc in session.query(RunCase).filter_by(run_id=run.id).all():
        judge = None
        if rc.scores:
            judge = JudgeResult(
                scores=[DimensionScore(**s) for s in rc.scores],
                overall_score=rc.overall_score or 0.0, passed=bool(rc.passed),
                rationale=rc.judge_rationale or "", failure_record=rc.failure_record or {})
        cases.append(CaseResult(external_id=rc.external_id, request_payload=rc.request_payload or {},
                                response_raw=rc.response_raw, answer=rc.answer, latency_ms=rc.latency_ms,
                                error=rc.error, target_usage=rc.target_usage or {}, judge=judge))
    target_name = (run.config_snapshot or {}).get("target", {}).get("name")
    if not target_name and run.target_config_id:
        tc = session.get(TargetConfigRow, run.target_config_id)
        target_name = tc.name if tc else "target"
    return RunReport(run_id=run.id, target_name=target_name or "target",
                     judge_provider_model=f"{run.judge_provider}/{run.judge_model}",
                     judge_prompt_version=run.judge_prompt_version or "v1",
                     total=len(cases), summary=run.summary or {}, cases=cases)


_QUESTION_KEYS = ("message", "query", "question", "input", "prompt", "text")


def _question_from_turns(turns: list | None) -> str | None:
    if not turns:
        return None
    for turn in reversed(turns):
        if isinstance(turn, dict) and turn.get("role") == "user":
            return turn.get("content")
    return None


def _question_from_payload(payload: dict | None) -> str | None:
    if not isinstance(payload, dict):
        return None
    for key in _QUESTION_KEYS:
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return None


@router.get("/runs/{run_id}/cases")
def get_run_cases(run_id: int, session=Depends(get_session)):
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    rows = session.query(RunCase).filter_by(run_id=run_id).all()
    eval_ids = {r.eval_case_id for r in rows if r.eval_case_id is not None}
    eval_cases = {
        ec.id: ec for ec in session.query(EvalCaseRow).filter(EvalCaseRow.id.in_(eval_ids)).all()
    } if eval_ids else {}
    # Backfill lookup: legacy RunCase rows persisted without eval_case_id (and
    # in-flight runs prior to the eval_case_id wiring) still need to resolve
    # question / golden_answer via the eval set's external_id.
    eval_by_external: dict[str, EvalCaseRow] = {}
    needs_external_lookup = [r.external_id for r in rows if r.eval_case_id is None and run.eval_set_id is not None]
    if needs_external_lookup:
        for ec in session.query(EvalCaseRow).filter(
            EvalCaseRow.eval_set_id == run.eval_set_id,
            EvalCaseRow.external_id.in_(set(needs_external_lookup)),
        ).all():
            eval_by_external[ec.external_id] = ec
    out = []
    for r in rows:
        ec = eval_cases.get(r.eval_case_id) if r.eval_case_id is not None else eval_by_external.get(r.external_id)
        question = (_question_from_turns(ec.turns) if ec else None) or _question_from_payload(r.request_payload)
        out.append({"external_id": r.external_id, "answer": r.answer, "latency_ms": r.latency_ms,
                    "error": r.error, "overall_score": r.overall_score, "passed": r.passed,
                    "scores": r.scores, "judge_rationale": r.judge_rationale,
                    "target_usage": r.target_usage or {},
                    "question": question,
                    "golden_answer": ec.golden_answer if ec else None,
                    "failure_record": r.failure_record, "diagnosis": r.diagnosis})
    return out


@router.post("/runs/{run_id}/analyze")
def analyze(run_id: int, body: AnalyzeRunIn | None = None, session=Depends(get_session)):
    run = session.get(Run, run_id)
    if run is None: raise HTTPException(404, "run not found")
    if run.analysis_status in ("pending", "running"):
        return {"run_id": run_id, "analysis_status": run.analysis_status}
    body = body or AnalyzeRunIn()

    if body.repo_id is not None:
        repo = session.get(RepoRow, body.repo_id)
        if repo is None or repo.clone_status != "ready":
            raise HTTPException(400, "repo not ready (clone must finish before it can be used)")
        if run.repo_id is not None and run.repo_id != repo.id:
            raise HTTPException(400, "run already has a different repo")
        run.repo_id = repo.id
    elif run.repo_id is None:
        raise HTTPException(400, "repo is required for analysis")
    else:
        repo = session.get(RepoRow, run.repo_id)
        if repo is None or repo.clone_status != "ready":
            raise HTTPException(400, "repo not ready (clone must finish before it can be used)")

    if body.analysis_model is not None:
        run.analyze_model = body.analysis_model
    if body.analysis_prompt is not None:
        run.analysis_prompt = body.analysis_prompt
    from app.whitebox.locale import resolve_analysis_locale
    snap = dict(run.config_snapshot or {})
    analysis = dict(snap.get("analysis") or {})
    if body.analysis_model is not None:
        analysis["model"] = body.analysis_model
    if body.analysis_prompt is not None:
        analysis["prompt"] = body.analysis_prompt
    if body.analysis_locale is not None:
        analysis["locale"] = body.analysis_locale
    snap["analysis"] = analysis
    run.config_snapshot = snap
    locale = resolve_analysis_locale(explicit=body.analysis_locale, config_snapshot=run.config_snapshot)
    if body.force:
        rows = session.query(RunCase).filter_by(run_id=run_id).all()
        for row in rows:
            if (row.passed is False) or row.error:
                row.diagnosis = None

    run.analysis_status = "pending"; run.analysis_summary = {}; session.commit()
    enqueue_analyze(run_id, locale)
    return {"run_id": run_id, "analysis_status": "pending"}


@router.post("/runs/{run_id}/cancel", response_model=RunOut)
def cancel_run(run_id: int, session=Depends(get_session)):
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    if run.status not in ("pending", "running"):
        raise HTTPException(400, f"cannot cancel run in status {run.status}")
    run.cancel_requested = True
    if run.status == "pending":
        finalize_cancel(session, run)
    else:
        session.commit()
        try_cancel_rq_job(run.rq_job_id)
        session.refresh(run)
        if not is_rq_job_active(run.rq_job_id):
            finalize_cancel(session, run)
    session.refresh(run)
    return RunOut(run_id=run.id, status=run.status)


@router.post("/runs/{run_id}/rerun", response_model=RunOut)
def rerun_run(run_id: int, session=Depends(get_session)):
    source = session.get(Run, run_id)
    if source is None:
        raise HTTPException(404, "run not found")
    if source.status in ("pending", "running"):
        raise HTTPException(400, "wait for the current run to finish or cancel it before rerunning")
    if source.eval_set_id is None or source.target_config_id is None:
        raise HTTPException(400, "run is missing eval set or target configuration")
    run = _clone_run_from_source(session, source)
    return RunOut(run_id=run.id, status="pending")


@router.delete("/runs/{run_id}")
def delete_run(run_id: int, session=Depends(get_session)):
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    if run.status in ("pending", "running"):
        raise HTTPException(400, "cannot delete run while it is pending or running; cancel it first")
    session.query(RunCase).filter_by(run_id=run_id).delete()
    session.delete(run)
    session.commit()
    return {"ok": True}


@router.get("/runs/{run_id}/report")
def get_run_report(run_id: int, format: str = "json", session=Depends(get_session)):
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "run not found")
    report = _rebuild_report(session, run)
    case_rows = session.query(RunCase).filter_by(run_id=run_id).all()
    case_diagnosis = {r.external_id: r.diagnosis for r in case_rows if r.diagnosis}
    analysis_summary = run.analysis_summary or {}
    if format == "html":
        return Response(
            to_html(report, analysis_summary=analysis_summary, case_diagnosis=case_diagnosis),
            media_type="text/html",
        )
    if format in ("md", "markdown"):
        return Response(
            to_markdown(report, analysis_summary=analysis_summary, case_diagnosis=case_diagnosis),
            media_type="text/markdown; charset=utf-8",
        )
    return Response(
        to_json(report, analysis_summary=analysis_summary, case_diagnosis=case_diagnosis),
        media_type="application/json; charset=utf-8",
    )


@router.get("/runs/{run_a}/compare/{run_b}")
def compare_runs(run_a: int, run_b: int, session=Depends(get_session)):
    a = session.get(Run, run_a)
    b = session.get(Run, run_b)
    if a is None or b is None:
        raise HTTPException(404, "run not found")

    cases_a = {c.external_id: c for c in session.query(RunCase).filter_by(run_id=run_a).all()}
    cases_b = {c.external_id: c for c in session.query(RunCase).filter_by(run_id=run_b).all()}
    all_ids = sorted(set(cases_a) | set(cases_b))

    improved = regressed = stable_pass = stable_fail = only_a = only_b = 0
    case_diffs = []
    for eid in all_ids:
        ca = cases_a.get(eid)
        cb = cases_b.get(eid)
        pa = bool(ca.passed) if ca and ca.passed is not None else None
        pb = bool(cb.passed) if cb and cb.passed is not None else None

        if pa is None and pb is not None:
            status = "only_b"; only_b += 1
        elif pb is None and pa is not None:
            status = "only_a"; only_a += 1
        elif pa is None and pb is None:
            status = "both_error"
        elif pa and pb:
            status = "stable_pass"; stable_pass += 1
        elif not pa and not pb:
            status = "stable_fail"; stable_fail += 1
        elif not pa and pb:
            status = "improved"; improved += 1
        else:
            status = "regressed"; regressed += 1

        score_a = ca.overall_score if ca else None
        score_b = cb.overall_score if cb else None
        case_diffs.append({
            "external_id": eid,
            "status": status,
            "score_a": score_a,
            "score_b": score_b,
            "score_delta": round((score_b or 0.0) - (score_a or 0.0), 2)
                           if score_a is not None and score_b is not None else None,
            "rationale_a": ca.judge_rationale if ca else None,
            "rationale_b": cb.judge_rationale if cb else None,
        })

    def _run_info(r):
        target = session.get(TargetConfigRow, r.target_config_id) if r.target_config_id else None
        es = session.get(EvalSet, r.eval_set_id) if r.eval_set_id else None
        return {
            "id": r.id, "status": r.status,
            "target_name": target.name if target else None,
            "eval_set_name": es.name if es else None,
            "pass_rate": (r.summary or {}).get("pass_rate"),
            "passed": (r.summary or {}).get("passed"),
            "total": (r.summary or {}).get("total"),
            "finished_at": r.finished_at.isoformat() if r.finished_at else None,
        }

    pr_a = (a.summary or {}).get("pass_rate") or 0.0
    pr_b = (b.summary or {}).get("pass_rate") or 0.0
    return {
        "run_a": _run_info(a),
        "run_b": _run_info(b),
        "delta_pass_rate": round(pr_b - pr_a, 3),
        "improved": improved,
        "regressed": regressed,
        "stable_pass": stable_pass,
        "stable_fail": stable_fail,
        "cases": case_diffs,
    }
