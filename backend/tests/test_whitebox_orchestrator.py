from app.db.models import EvalCaseRow, EvalSet, Run, RunCase, RepoRow
from app.schemas import Diagnosis, Evidence
from app.whitebox.orchestrator import analyze_run, normalize_model, _sort_fixes

def _seed(session, ready=True):
    repo = RepoRow(git_url="file:///x", ref="main", clone_status="ready" if ready else "pending",
                   local_path="/tmp", log_source={"type": "none"})
    session.add(repo); session.flush()
    run = Run(repo_id=repo.id, status="done", analysis_status="none", judge_params={})
    session.add(run); session.flush()
    session.add(RunCase(run_id=run.id, external_id="2", answer="bad", passed=False,
                        overall_score=2.0, scores=[{"dimension": "correctness", "score": 2, "rationale": "x"}]))
    session.add(RunCase(run_id=run.id, external_id="1", answer="ok", passed=True, overall_score=5.0, scores=[]))
    session.commit(); return run.id

def test_analyze_run_diagnoses_failing_only(db_session):
    rid = _seed(db_session)
    def fake_diag(ev, rt, lr, cfg, **k):
        return Diagnosis(root_cause="rc " + ev.external_id, evidence=[Evidence(kind="code", ref="a:1")],
                         suggested_fix="fix", confidence=0.7)
    s = analyze_run(db_session, rid, diagnose_fn=fake_diag, summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})
    from app.db.models import Run, RunCase
    failing = db_session.query(RunCase).filter_by(run_id=rid, external_id="2").one()
    passing = db_session.query(RunCase).filter_by(run_id=rid, external_id="1").one()
    assert failing.diagnosis["root_cause"] == "rc 2"
    assert passing.diagnosis in (None, {}, )  # passing case not diagnosed
    assert db_session.get(Run, rid).analysis_status == "done"
    assert db_session.get(Run, rid).analysis_summary["summary"] == "s"

def test_analyze_run_requires_ready_repo(db_session):
    rid = _seed(db_session, ready=False)
    import pytest
    with pytest.raises(Exception):
        analyze_run(db_session, rid, diagnose_fn=lambda *a, **k: None)


def test_analyze_run_per_case_exception_is_isolated(db_session):
    """If diagnose_fn raises for a case, that case gets an error dict but the run continues."""
    import pytest
    rid = _seed(db_session)
    def boom(ev, rt, lr, cfg, **k):
        raise RuntimeError("oops")
    # Should NOT raise — exception is caught per-case
    s = analyze_run(db_session, rid, diagnose_fn=boom,
                    summarize_fn=lambda evs, cfg: {"summary": "x", "fixes": []})
    failing = db_session.query(RunCase).filter_by(run_id=rid, external_id="2").one()
    assert "error" in failing.diagnosis
    assert db_session.get(Run, rid).analysis_status == "done"


def test_analyze_run_skips_already_diagnosed_failures(db_session):
    repo = RepoRow(git_url="file:///x", ref="main", clone_status="ready",
                   local_path="/tmp", log_source={"type": "none"})
    db_session.add(repo); db_session.flush()
    run = Run(repo_id=repo.id, status="done", analysis_status="none", judge_params={})
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, external_id="done", answer="bad",
                           passed=False, overall_score=2.0, scores=[],
                           diagnosis={"root_cause": "already done"}))
    db_session.add(RunCase(run_id=run.id, external_id="todo", answer="bad",
                           passed=False, overall_score=2.0, scores=[]))
    db_session.commit()

    seen = []
    summarized = []

    def fake_diag(ev, rt, lr, cfg, **k):
        seen.append(ev.external_id)
        return Diagnosis(root_cause="new " + ev.external_id,
                         evidence=[Evidence(kind="code", ref="a:1")],
                         suggested_fix="fix", confidence=0.7)

    def fake_summarize(evs, cfg):
        summarized.append([e.external_id for e, _ in evs])
        return {"summary": "s", "fixes": []}

    analyze_run(db_session, run.id, diagnose_fn=fake_diag, summarize_fn=fake_summarize)

    assert seen == ["todo"]
    existing = db_session.query(RunCase).filter_by(run_id=run.id, external_id="done").one()
    pending = db_session.query(RunCase).filter_by(run_id=run.id, external_id="todo").one()
    assert existing.diagnosis == {"root_cause": "already done"}
    assert pending.diagnosis["root_cause"] == "new todo"
    assert summarized == [["done", "todo"]]
    assert db_session.get(Run, run.id).analysis_summary["analyzed"] == 2


def test_analyze_run_no_failing_cases(db_session):
    """When all cases pass, summary is 'no failing cases' and no diagnosis is called."""
    repo = RepoRow(git_url="file:///x", ref="main", clone_status="ready",
                   local_path="/tmp", log_source={"type": "none"})
    db_session.add(repo); db_session.flush()
    run = Run(repo_id=repo.id, status="done", analysis_status="none", judge_params={})
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, external_id="1", answer="ok", passed=True,
                           overall_score=5.0, scores=[]))
    db_session.commit()
    called = []
    s = analyze_run(db_session, run.id, diagnose_fn=lambda *a, **k: called.append(1),
                    summarize_fn=lambda evs, cfg: {"summary": "x", "fixes": []})
    assert called == []
    assert s["summary"] == "no failing cases"


def test_analyze_run_default_summarize_is_called(db_session, monkeypatch):
    """When summarize_fn is None, _default_summarize is invoked (stub llm_client.complete)."""
    import app.judge.llm_client as llm_mod
    import json as _json

    rid = _seed(db_session)

    diag_calls = []
    def fake_diag(ev, rt, lr, cfg, **k):
        diag_calls.append(ev.external_id)
        return Diagnosis(root_cause="rc", evidence=[Evidence(kind="code", ref="f:1")],
                         suggested_fix="fix", confidence=0.8)

    monkeypatch.setattr(llm_mod, "complete",
                        lambda cfg, system, user, **kw:
                        _json.dumps({"summary": "s", "fixes": []}))

    s = analyze_run(db_session, rid, diagnose_fn=fake_diag)  # no summarize_fn → default
    assert s["summary"] == "s"
    assert diag_calls == ["2"]  # only failing case


# --- new tests for fixes ---

def test_normalize_model_adds_prefix():
    assert normalize_model("gpt-5.5") == "openai/gpt-5.5"
    assert normalize_model("  GPT-5.5  ") == "openai/gpt-5.5"


def test_normalize_model_preserves_existing_prefix():
    assert normalize_model("openai/gpt-5.5") == "openai/gpt-5.5"
    assert normalize_model("anthropic/claude-3") == "anthropic/claude-3"


def test_analyze_run_model_from_env(db_session, monkeypatch):
    """When no model arg is passed, analyze_run uses ANALYZE_LLM_MODEL from env."""
    import app.config as cfg_mod
    monkeypatch.setenv("ANALYZE_LLM_MODEL", "my-custom-model")
    # Clear lru_cache so the new env var is picked up
    cfg_mod.get_settings.cache_clear()
    try:
        rid = _seed(db_session)
        captured = {}
        def fake_diag(ev, rt, lr, cfg, **k):
            captured["model"] = cfg.provider_model
            return Diagnosis(root_cause="rc", evidence=[Evidence(kind="code", ref="f:1")],
                             suggested_fix="fix", confidence=0.8)
        analyze_run(db_session, rid, diagnose_fn=fake_diag,
                    summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})
        assert captured["model"] == "openai/my-custom-model"
    finally:
        cfg_mod.get_settings.cache_clear()


def test_analyze_run_prefers_model_saved_on_run(db_session, monkeypatch):
    """A run-level analyze_model overrides the server default analysis model."""
    import app.config as cfg_mod
    monkeypatch.setenv("ANALYZE_LLM_MODEL", "server-default-model")
    cfg_mod.get_settings.cache_clear()
    try:
        rid = _seed(db_session)
        run = db_session.get(Run, rid)
        run.analyze_model = "deepseek/deepseek-chat"
        db_session.commit()

        captured = {}
        def fake_diag(ev, rt, lr, cfg, **k):
            captured["model"] = cfg.provider_model
            return Diagnosis(root_cause="rc", evidence=[Evidence(kind="code", ref="f:1")],
                             suggested_fix="fix", confidence=0.8)

        analyze_run(db_session, rid, diagnose_fn=fake_diag,
                    summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})

        assert captured["model"] == "deepseek/deepseek-chat"
    finally:
        cfg_mod.get_settings.cache_clear()


def test_analyze_run_passes_saved_analysis_prompt_to_diagnosis(db_session):
    rid = _seed(db_session)
    run = db_session.get(Run, rid)
    run.analysis_prompt = "Prioritize authentication failures and cite the relevant log lines."
    db_session.commit()

    captured = {}
    def fake_diag(ev, rt, lr, cfg, **k):
        captured["analysis_prompt"] = k.get("analysis_prompt")
        return Diagnosis(root_cause="rc", evidence=[Evidence(kind="code", ref="f:1")],
                         suggested_fix="fix", confidence=0.8)

    analyze_run(db_session, rid, diagnose_fn=fake_diag,
                summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})

    assert captured["analysis_prompt"] == "Prioritize authentication failures and cite the relevant log lines."


def test_analyze_run_passes_runtime_api_base_to_llm(db_session, monkeypatch):
    rid = _seed(db_session)
    monkeypatch.setenv("LLM_API_BASE", "https://proxy.example.com/v1")
    from app.config import get_settings
    get_settings.cache_clear()

    captured = {}

    def fake_diag(ev, rt, lr, cfg, **k):
        captured["api_base"] = cfg.api_base
        return Diagnosis(root_cause="rc", evidence=[Evidence(kind="code", ref="f:1")],
                         suggested_fix="fix", confidence=0.8)

    analyze_run(db_session, rid, diagnose_fn=fake_diag,
                summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})

    assert captured["api_base"] == "https://proxy.example.com/v1"
    get_settings.cache_clear()


def test_analyze_run_passes_locale_to_diagnose(db_session):
    rid = _seed(db_session)
    run = db_session.get(Run, rid)
    run.config_snapshot = {"judge": {"provider_model": "openai/gpt-4o"}, "analysis": {"locale": "zh"}}
    db_session.commit()

    captured = {}

    def fake_diag(ev, rt, lr, cfg, **k):
        captured["locale"] = k.get("locale")
        return Diagnosis(root_cause="rc", evidence=[Evidence(kind="code", ref="f:1")],
                         suggested_fix="fix", confidence=0.8)

    analyze_run(db_session, rid, diagnose_fn=fake_diag,
                summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})

    assert captured["locale"] == "zh"


def test_analyze_run_runs_failing_cases_in_parallel(db_session):
    """With analyze_concurrency=N and N failing cases, all N diagnose_fn calls
    must overlap. A threading.Barrier with parties=N is the cleanest assertion:
    if the orchestrator ran sequentially, the first call would block at the
    barrier forever and time out."""
    import threading
    from app.runtime_config import upsert_overrides

    n = 4
    upsert_overrides(db_session, {"analyze_concurrency": n})

    repo = RepoRow(git_url="file:///x", ref="main", clone_status="ready",
                   local_path="/tmp", log_source={"type": "none"})
    db_session.add(repo); db_session.flush()
    run = Run(repo_id=repo.id, status="done", analysis_status="none", judge_params={})
    db_session.add(run); db_session.flush()
    for i in range(n):
        db_session.add(RunCase(run_id=run.id, external_id=f"f{i}", answer="bad",
                               passed=False, overall_score=1.0, scores=[]))
    # Plus one passing case that must NOT show up at the barrier.
    db_session.add(RunCase(run_id=run.id, external_id="p", answer="ok",
                           passed=True, overall_score=5.0, scores=[]))
    db_session.commit()

    barrier = threading.Barrier(n, timeout=5.0)

    def parallel_diag(ev, rt, lr, cfg, **k):
        barrier.wait()  # raises BrokenBarrierError on timeout (sequential mode)
        return Diagnosis(root_cause=f"rc-{ev.external_id}",
                         evidence=[Evidence(kind="code", ref="f:1")],
                         suggested_fix="fix", confidence=0.9)

    analyze_run(db_session, run.id, diagnose_fn=parallel_diag,
                summarize_fn=lambda evs, cfg: {"summary": "ok", "fixes": []})

    rows = db_session.query(RunCase).filter_by(run_id=run.id).all()
    failing_diagnoses = [rc.diagnosis for rc in rows if rc.external_id.startswith("f")]
    assert all(d and "root_cause" in d for d in failing_diagnoses), \
        f"barrier timed out — diagnose ran sequentially: {failing_diagnoses!r}"
    passing = next(rc for rc in rows if rc.external_id == "p")
    assert passing.diagnosis in (None, {})


def test_analyze_run_concurrency_one_is_still_correct(db_session):
    """analyze_concurrency=1 keeps the legacy serial path semantics."""
    from app.runtime_config import upsert_overrides
    upsert_overrides(db_session, {"analyze_concurrency": 1})

    rid = _seed(db_session)

    def stub(ev, rt, lr, cfg, **k):
        return Diagnosis(root_cause="serial", evidence=[Evidence(kind="code", ref="x:1")],
                         suggested_fix="f", confidence=0.5)

    analyze_run(db_session, rid, diagnose_fn=stub,
                summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})
    rc = db_session.query(RunCase).filter_by(run_id=rid, external_id="2").one()
    assert rc.diagnosis["root_cause"] == "serial"


def test_analyze_run_golden_answer_in_evidence(db_session):
    """Failing RunCase linked to an EvalCaseRow passes golden_answer into evidence."""
    # Seed an EvalSet + EvalCaseRow
    es = EvalSet(name="test-set"); db_session.add(es); db_session.flush()
    ec = EvalCaseRow(eval_set_id=es.id, external_id="case-1",
                     turns=[{"role": "user", "content": "q"}],
                     golden_answer="EXPECTED")
    db_session.add(ec); db_session.flush()

    repo = RepoRow(git_url="file:///x", ref="main", clone_status="ready",
                   local_path="/tmp", log_source={"type": "none"})
    db_session.add(repo); db_session.flush()
    run = Run(repo_id=repo.id, status="done", analysis_status="none", judge_params={})
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, eval_case_id=ec.id, external_id="case-1",
                           answer="wrong", passed=False, overall_score=1.0, scores=[]))
    db_session.commit()

    captured = {}
    def fake_diag(ev, rt, lr, cfg, **k):
        captured["golden_answer"] = ev.golden_answer
        return Diagnosis(root_cause="rc", evidence=[Evidence(kind="code", ref="f:1")],
                         suggested_fix="fix", confidence=0.8)

    analyze_run(db_session, run.id, diagnose_fn=fake_diag,
                summarize_fn=lambda evs, cfg: {"summary": "s", "fixes": []})
    assert captured["golden_answer"] == "EXPECTED"


def test_sort_fixes_orders_by_priority():
    fixes = [
        {"priority": "P2", "title": "later"},
        {"priority": "P0", "title": "first"},
        {"priority": "P1", "title": "middle"},
    ]
    ordered = _sort_fixes(fixes)
    assert [f["priority"] for f in ordered] == ["P0", "P1", "P2"]


def test_analyze_run_summarizes_all_existing_diagnoses_when_no_new_work(db_session):
    repo = RepoRow(git_url="file:///x", ref="main", clone_status="ready",
                   local_path="/tmp", log_source={"type": "none"})
    db_session.add(repo); db_session.flush()
    run = Run(repo_id=repo.id, status="done", analysis_status="none", judge_params={})
    db_session.add(run); db_session.flush()
    for ext in ("a", "b", "c"):
        db_session.add(RunCase(run_id=run.id, external_id=ext, answer="bad",
                               passed=False, overall_score=2.0, scores=[],
                               diagnosis={"root_cause": f"rc {ext}", "evidence": []}))
    db_session.commit()

    summarized = []
    def fake_summarize(evs, cfg):
        summarized.append(len(evs))
        return {"summary": "all", "fixes": [{"priority": "P0", "title": "fix", "ref": "x"}]}

    def boom(*a, **k):
        raise AssertionError("diagnose should not run when all failures already have diagnoses")

    s = analyze_run(db_session, run.id, diagnose_fn=boom, summarize_fn=fake_summarize)
    assert summarized == [3]
    assert s["analyzed"] == 3
    assert s["summary"] == "all"
