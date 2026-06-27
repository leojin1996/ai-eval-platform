import pytest
from fastapi.testclient import TestClient
import app.api.runs as runs_mod
from app.main import create_app
from app.api.deps import get_session
from app.db.models import EvalSet, TargetConfigRow, RepoRow, Run

@pytest.fixture
def client(db_session, monkeypatch):
    monkeypatch.setattr(runs_mod, "enqueue_run", lambda rid: "j")
    seen = []
    monkeypatch.setattr(runs_mod, "enqueue_analyze", lambda rid: seen.append(rid) or "ja")
    app = create_app(); app.dependency_overrides[get_session] = lambda: db_session
    c = TestClient(app); c.seen = seen; return c

def test_manual_analyze_enqueues_and_is_idempotent(client, db_session):
    repo = RepoRow(git_url="file:///x", ref="main", clone_status="ready")
    db_session.add(repo); db_session.commit()
    run = Run(status="done", analysis_status="none", judge_params={}, repo_id=repo.id)
    db_session.add(run); db_session.commit()
    assert client.post(f"/api/runs/{run.id}/analyze").status_code == 200
    assert client.seen == [run.id]
    db_session.get(Run, run.id).analysis_status = "running"; db_session.commit()
    client.post(f"/api/runs/{run.id}/analyze")  # idempotent: no second enqueue
    assert client.seen == [run.id]

def test_run_status_exposes_analysis(client, db_session):
    run = Run(status="done", analysis_status="done", analysis_summary={"summary": "s"}, judge_params={})
    db_session.add(run); db_session.commit()
    body = client.get(f"/api/runs/{run.id}").json()
    assert body["analysis_status"] == "done" and body["analysis_summary"]["summary"] == "s"

def test_create_run_rejects_not_ready_repo(client, db_session):
    es = EvalSet(name="s"); db_session.add(es)
    tc = TargetConfigRow(name="t", base_url="x", endpoint_path="/c", method="POST",
                         auth={}, request_template={}, response_extractor={})
    repo = RepoRow(git_url="file:///x", ref="main", clone_status="pending")
    db_session.add_all([tc, repo]); db_session.commit()
    r = client.post("/api/runs", json={"eval_set_id": es.id, "target_config_id": tc.id,
                                       "judge": {"provider_model": "openai/gpt-5.4-mini"}, "repo_id": repo.id})
    assert r.status_code == 400  # clone not ready
