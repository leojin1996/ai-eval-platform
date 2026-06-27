"""Tests for app/whitebox/analysis_job.py (own_session pattern)."""
import pytest
from app.db.models import Run, RunCase, RepoRow
from app.whitebox.analysis_job import analyze_run_job


def _seed(session, ready=True):
    repo = RepoRow(git_url="file:///x", ref="main",
                   clone_status="ready" if ready else "pending",
                   local_path="/tmp", log_source={"type": "none"})
    session.add(repo); session.flush()
    run = Run(repo_id=repo.id, status="done", analysis_status="none", judge_params={})
    session.add(run); session.flush()
    session.add(RunCase(run_id=run.id, external_id="c1", answer="ok", passed=True,
                        overall_score=5.0, scores=[]))
    session.commit()
    return run.id


def test_analyze_run_job_with_injected_factory(db_session, monkeypatch):
    """analyze_run_job returns run_id when session_factory is provided (own=False path)."""
    from app.schemas import Diagnosis, Evidence
    import app.whitebox.orchestrator as orch

    rid = _seed(db_session)

    # Stub analyze_run so we don't hit real LLM
    def fake_analyze(session, run_id, **kwargs):
        run = session.get(Run, run_id)
        run.analysis_status = "done"
        run.analysis_summary = {"summary": "stubbed", "fixes": [], "analyzed": 0}
        session.commit()
        return run.analysis_summary

    monkeypatch.setattr(orch, "analyze_run", fake_analyze)

    # Pass a factory lambda — own=False, so session.close() is NOT called inside job
    result = analyze_run_job(rid, session_factory=lambda: db_session)
    assert result == rid
    run = db_session.get(Run, rid)
    assert run.analysis_status == "done"


def test_analyze_run_job_own_session_closes(db_session, monkeypatch):
    """analyze_run_job with own_session=True calls session.close() via finally."""
    from app.schemas import Diagnosis
    import app.whitebox.orchestrator as orch
    import app.whitebox.analysis_job as job_mod

    rid = _seed(db_session)

    closed = []

    class FakeSession:
        def get(self, model, pk):
            return db_session.get(model, pk)
        def query(self, *a, **kw):
            return db_session.query(*a, **kw)
        def commit(self):
            db_session.commit()
        def close(self):
            closed.append(True)

    fake_session = FakeSession()

    def fake_factory():
        return fake_session

    def fake_analyze(session, run_id, **kwargs):
        run = session.get(Run, run_id)
        run.analysis_status = "done"
        run.analysis_summary = {"summary": "ok", "fixes": [], "analyzed": 0}
        session.commit()

    monkeypatch.setattr(orch, "analyze_run", fake_analyze)

    # Simulate own_session=True by patching SessionLocal
    import app.api.deps as deps_mod
    monkeypatch.setattr(deps_mod, "SessionLocal", fake_factory)

    result = analyze_run_job(rid)  # no session_factory → own=True
    assert result == rid
    assert closed == [True]  # close() was called
