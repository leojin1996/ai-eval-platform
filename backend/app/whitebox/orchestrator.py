from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, as_completed
from app.db.models import EvalCaseRow, Run, RunCase, RepoRow
from app.schemas import CaseEvidence, DimensionScore, Diagnosis, JudgeConfig, LogSource
from app.whitebox.tools import RepoTools, LogReader
from app.whitebox.agent import diagnose_case


def normalize_model(m: str) -> str:
    """Ensure model has a provider prefix; bare names get 'openai/' prepended."""
    m = m.strip().lower()
    return m if "/" in m else "openai/" + m


def _evidence(rc: RunCase, golden_answer: str | None = None) -> CaseEvidence:
    return CaseEvidence(external_id=rc.external_id, question=(rc.request_payload or {}).get("message", ""),
                        golden_answer=golden_answer,
                        answer=rc.answer, response_raw=rc.response_raw,
                        scores=[DimensionScore(**s) for s in (rc.scores or [])],
                        judge_rationale=rc.judge_rationale or "", error=rc.error)


def _is_successful_diagnosis(diagnosis: dict | None) -> bool:
    if not diagnosis or not isinstance(diagnosis, dict):
        return False
    if diagnosis.get("error"):
        return False
    return bool(diagnosis.get("root_cause"))


def _diagnosed_pairs(session, failing: list[RunCase]) -> list[tuple[CaseEvidence, Diagnosis]]:
    """Build (evidence, diagnosis) pairs for every failing case with a successful diagnosis."""
    out: list[tuple[CaseEvidence, Diagnosis]] = []
    for rc in failing:
        if not _is_successful_diagnosis(rc.diagnosis):
            continue
        eval_case = session.get(EvalCaseRow, rc.eval_case_id) if rc.eval_case_id else None
        golden = eval_case.golden_answer if eval_case else None
        out.append((_evidence(rc, golden_answer=golden), Diagnosis(**rc.diagnosis)))
    return out


def _priority_rank(priority: str | None) -> int:
    if not priority:
        return 999
    p = priority.strip().upper()
    if p.startswith("P") and p[1:].isdigit():
        return int(p[1:])
    order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    return order.get(p, 50)


def _sort_fixes(fixes: list[dict]) -> list[dict]:
    return sorted(fixes, key=lambda f: (_priority_rank(str(f.get("priority") or "")), str(f.get("title") or "")))


def _default_summarize(evs, cfg, locale="en"):
    from app.judge.llm_client import complete
    from app.whitebox.locale import analysis_language_rule, normalize_analysis_locale
    import json
    lang = normalize_analysis_locale(locale)
    payload = [{"id": e.external_id, "root_cause": d.root_cause} for e, d in evs]
    raw = complete(cfg,
                   "Summarize common root causes across the failing cases and propose prioritized fixes as JSON.\n"
                   "When multiple distinct issues exist, assign each fix a priority (P0 = highest impact, then P1, P2, ...).\n"
                   "Order fixes from highest to lowest priority.\n"
                   f"{analysis_language_rule(lang)}\n"
                   'Respond with ONLY: {"summary":str,"fixes":[{"priority":str,"title":str,"ref":str}]}',
                   json.dumps(payload), json_mode=True)
    try:
        data = json.loads(raw)
        if isinstance(data.get("fixes"), list):
            data["fixes"] = _sort_fixes([f for f in data["fixes"] if isinstance(f, dict)])
        return data
    except Exception:
        return {"summary": raw[:500], "fixes": []}


def analyze_run(session, run_id, *, diagnose_fn=diagnose_case, summarize_fn=None,
                model: str | None = None, locale: str | None = None):
    from app.runtime_config import get_runtime_config
    from app.whitebox.locale import resolve_analysis_locale
    runtime = get_runtime_config(session)
    run = session.get(Run, run_id)
    model = normalize_model(model or run.analyze_model or runtime.analyze_llm_model)
    resolved_locale = resolve_analysis_locale(explicit=locale, config_snapshot=run.config_snapshot)
    repo = session.get(RepoRow, run.repo_id) if run.repo_id else None
    if repo is None or repo.clone_status != "ready":
        run.analysis_status = "failed"
        run.analysis_summary = {"error": "repo not ready"}; session.commit()
        raise ValueError("repo not ready for analysis")
    run.analysis_status = "running"; run.analyze_model = model; session.commit()
    analysis_prompt = (run.analysis_prompt or "").strip() or None
    cfg = JudgeConfig(
        provider_model=model,
        api_key_env=runtime.judge_api_key_env,
        api_base=runtime.llm_api_base,
    )
    rt = RepoTools(repo.local_path); lr = LogReader(LogSource(**(repo.log_source or {"type": "none"})))
    failing = [rc for rc in session.query(RunCase).filter_by(run_id=run_id).all()
               if (rc.passed is False) or rc.error]

    # Pre-build evidence on the main thread — workers only see plain dataclasses,
    # never an ORM object or Session (SQLAlchemy sessions are not thread-safe).
    work: list[tuple[int, CaseEvidence]] = []
    for rc in failing:
        if rc.diagnosis:
            continue
        eval_case = session.get(EvalCaseRow, rc.eval_case_id) if rc.eval_case_id else None
        golden = eval_case.golden_answer if eval_case else None
        work.append((rc.id, _evidence(rc, golden_answer=golden)))

    def _diagnose_one(ev: CaseEvidence):
        # Returns (CaseEvidence, Diagnosis) on success, or (CaseEvidence, Exception)
        # — exceptions are returned, not raised, so a single broken case never
        # poisons the executor or the surrounding analyse_run() call.
        try:
            return ev, diagnose_fn(ev, rt, lr, cfg, analysis_prompt=analysis_prompt, locale=resolved_locale)
        except Exception as e:
            return ev, e

    diagnosed: list[tuple[CaseEvidence, object]] = []
    workers = max(1, min(runtime.analyze_concurrency, len(work) or 1))
    if work:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="diag") as ex:
            future_to_rcid = {ex.submit(_diagnose_one, ev): rc_id for rc_id, ev in work}
            # Commit each result as it lands so the UI's progress poll reflects
            # the running case count in near real time, regardless of how the
            # executor schedules them.
            for fut in as_completed(future_to_rcid):
                rc_id = future_to_rcid[fut]
                ev, payload = fut.result()
                rc = session.get(RunCase, rc_id)
                if isinstance(payload, Exception):
                    rc.diagnosis = {"error": f"{type(payload).__name__}: {payload}"}
                else:
                    rc.diagnosis = payload.model_dump() if hasattr(payload, "model_dump") else payload
                    diagnosed.append((ev, payload))
                session.commit()

    summarize = summarize_fn or (lambda evs, cfg: _default_summarize(evs, cfg, resolved_locale))
    # Re-load failing rows so summaries include both pre-existing and newly written diagnoses.
    failing = [rc for rc in session.query(RunCase).filter_by(run_id=run_id).all()
               if (rc.passed is False) or rc.error]
    all_diagnosed = _diagnosed_pairs(session, failing)
    if all_diagnosed:
        summary = summarize(all_diagnosed, cfg)
    elif failing:
        summary = {"summary": f"{len(failing)} failing case(s) found but none could be diagnosed",
                   "fixes": []}
    else:
        summary = {"summary": "no failing cases", "fixes": []}
    summary["analyzed"] = len(all_diagnosed)
    run.analysis_summary = summary; run.analysis_status = "done"
    run.finished_at = run.finished_at  # unchanged
    session.commit()
    return summary
