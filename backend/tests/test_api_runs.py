import pytest
from fastapi.testclient import TestClient
import app.api.runs as runs_mod
from app.main import create_app
from app.api.deps import get_session
from app.db.models import EvalSet, EvalCaseRow, RepoRow, TargetConfigRow, Run, RunCase


@pytest.fixture
def client(db_session, monkeypatch):
    enqueued = []
    monkeypatch.setattr(runs_mod, "enqueue_run", lambda rid: enqueued.append(rid) or "job-1")
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    c = TestClient(app)
    c.enqueued = enqueued
    return c


def _seed_set_and_target(session):
    es = EvalSet(name="s"); session.add(es); session.flush()
    session.add(EvalCaseRow(eval_set_id=es.id, external_id="1", turns=[{"role": "user", "content": "hi"}]))
    tc = TargetConfigRow(name="my-app", base_url="https://x.test", endpoint_path="/chat", method="POST",
                         auth={"type": "none"}, request_template={"message": "{{turns[-1].content}}"},
                         response_extractor={"answer": "$.answer"})
    session.add(tc); session.commit()
    return es.id, tc.id


def test_create_run_enqueues_and_returns_pending(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    body = {"eval_set_id": sid, "target_config_id": tid,
            "judge": {"provider_model": "openai/gpt-4o"}, "concurrency": 2}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    rid = r.json()["run_id"]
    assert r.json()["status"] == "pending"
    assert client.enqueued == [rid]
    run = db_session.get(Run, rid)
    assert run.judge_provider == "openai" and run.judge_model == "gpt-4o"
    assert run.judge_params["concurrency"] == 2


def test_create_run_defaults_api_key_env_server_side(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    # Client no longer sends api_key_env; backend fills in the configured default.
    body = {"eval_set_id": sid, "target_config_id": tid,
            "judge": {"provider_model": "openai/gpt-4o"}}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    from app.config import get_settings
    run = db_session.get(Run, r.json()["run_id"])
    assert run.config_snapshot["judge"]["api_key_env"] == get_settings().judge_api_key_env


def test_create_run_defaults_api_base_from_runtime(client, db_session, monkeypatch):
    sid, tid = _seed_set_and_target(db_session)
    monkeypatch.setenv("LLM_API_BASE", "https://proxy.example.com/v1")
    from app.config import get_settings
    get_settings.cache_clear()
    body = {"eval_set_id": sid, "target_config_id": tid,
            "judge": {"provider_model": "openai/gpt-4o"}}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    run = db_session.get(Run, r.json()["run_id"])
    assert run.config_snapshot["judge"]["api_base"] == "https://proxy.example.com/v1"


def test_create_run_normalizes_bare_judge_model(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    body = {"eval_set_id": sid, "target_config_id": tid,
            "judge": {"provider_model": "gpt-5.4-mini"}}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    run = db_session.get(Run, r.json()["run_id"])
    assert run.judge_provider == "openai" and run.judge_model == "gpt-5.4-mini"


def test_models_endpoint_returns_defaults(client, monkeypatch):
    import app.api.models as models_mod
    from app.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(models_mod, "list_models", lambda: ["custom-a", settings.analyze_llm_model])
    body = client.get("/api/models").json()
    assert body["default_judge_model"] == settings.judge_llm_model
    assert body["default_analysis_model"] == settings.analyze_llm_model
    # Defaults are always present and de-duplicated against the catalog.
    assert body["models"][:2] == [settings.judge_llm_model, settings.analyze_llm_model]
    assert "custom-a" in body["models"]
    assert body["models"].count(settings.analyze_llm_model) == 1


def test_create_run_persists_analysis_model(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    body = {"eval_set_id": sid, "target_config_id": tid,
            "judge": {"provider_model": "openai/gpt-4o"},
            "analysis_model": "deepseek/deepseek-chat"}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    run = db_session.get(Run, r.json()["run_id"])
    assert run.analyze_model == "deepseek/deepseek-chat"


def test_create_run_persists_analysis_prompt(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    body = {"eval_set_id": sid, "target_config_id": tid,
            "judge": {"provider_model": "openai/gpt-4o"},
            "analysis_prompt": "Focus on timeout root causes and include a concise fix plan."}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    run = db_session.get(Run, r.json()["run_id"])
    assert run.analysis_prompt == "Focus on timeout root causes and include a concise fix plan."


def test_create_run_persists_judge_instructions(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    body = {"eval_set_id": sid, "target_config_id": tid,
            "judge": {"provider_model": "openai/gpt-4o",
                      "instructions": "Penalize answers that invent policies."}}
    r = client.post("/api/runs", json=body)
    assert r.status_code == 200
    run = db_session.get(Run, r.json()["run_id"])
    assert run.config_snapshot["judge"]["instructions"] == "Penalize answers that invent policies."


def test_list_runs_returns_real_target_and_dataset_names(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(eval_set_id=sid, target_config_id=tid, status="done",
              judge_provider="openai", judge_model="gpt-4o", judge_params={},
              summary={"pass_rate": 0.875})
    db_session.add(run); db_session.commit()

    body = client.get("/api/runs").json()

    assert body[0]["id"] == run.id
    assert body[0]["target_config_id"] == tid
    assert body[0]["eval_set_id"] == sid
    assert body[0]["target_name"] == "my-app"
    assert body[0]["eval_set_name"] == "s"
    assert body[0]["pass_rate"] == 0.875


def test_get_run_status_and_report(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    repo = RepoRow(name="eval-agent-core", git_url="file:///repo", ref="main", clone_status="ready")
    db_session.add(repo); db_session.flush()
    run = Run(eval_set_id=sid, target_config_id=tid, status="done",
              repo_id=repo.id,
              judge_provider="openai", judge_model="gpt-4o", judge_prompt_version="v1",
              judge_params={}, summary={"pass_rate": 1.0, "passed": 1, "judged": 1, "errors": 0,
                                        "dimension_avg": {"relevance": 5.0}, "latency_p95_ms": 10},
              config_snapshot={"target": {"name": "my-app"}, "judge": {"provider_model": "openai/gpt-4o"}})
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, external_id="1", answer="hi", latency_ms=10,
                           scores=[{"dimension": "relevance", "score": 5, "rationale": ""}],
                           overall_score=5.0, passed=True, failure_record={}))
    db_session.commit()

    st = client.get(f"/api/runs/{run.id}").json()
    assert st["status"] == "done" and st["judge_model"] == "gpt-4o"
    assert st["target_name"] == "my-app"
    assert st["eval_set_name"] == "s"
    assert st["repo_name"] == "eval-agent-core"
    assert st["repo_branch"] == "main"

    html = client.get(f"/api/runs/{run.id}/report?format=html")
    assert html.status_code == 200 and "single-turn" in html.text.lower()
    js = client.get(f"/api/runs/{run.id}/report?format=json").json()
    assert js["summary"]["pass_rate"] == 1.0


def test_get_run_cases_includes_question_and_golden(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    # Linked eval case → question from turns + golden_answer
    ec = EvalCaseRow(eval_set_id=sid, external_id="linked",
                     turns=[{"role": "user", "content": "What is the warranty?"}],
                     golden_answer="10-year warranty")
    db_session.add(ec); db_session.flush()
    run = Run(eval_set_id=sid, target_config_id=tid, status="done",
              judge_provider="openai", judge_model="gpt-4o", judge_params={}, summary={})
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, eval_case_id=ec.id, external_id="linked",
                           answer="A", request_payload={"message": "ignored"},
                           scores=[], failure_record={}))
    # No eval_case_id → question falls back to request_payload
    db_session.add(RunCase(run_id=run.id, external_id="payload-only",
                           answer="B", request_payload={"message": "How long is shipping?"},
                           scores=[], failure_record={}))
    db_session.commit()

    cases = {c["external_id"]: c for c in client.get(f"/api/runs/{run.id}/cases").json()}
    assert cases["linked"]["question"] == "What is the warranty?"
    assert cases["linked"]["golden_answer"] == "10-year warranty"
    assert cases["payload-only"]["question"] == "How long is shipping?"
    assert cases["payload-only"]["golden_answer"] is None


def test_get_run_cases_falls_back_to_eval_set_external_id(client, db_session):
    """Legacy RunCase rows persisted without eval_case_id should still resolve
    question and golden_answer via the eval set's external_id."""
    sid, tid = _seed_set_and_target(db_session)
    db_session.add(EvalCaseRow(eval_set_id=sid, external_id="FAQ-1",
                               turns=[{"role": "user", "content": "Is shipping free?"}],
                               golden_answer="Yes, free shipping over $50."))
    db_session.commit()
    run = Run(eval_set_id=sid, target_config_id=tid, status="done",
              judge_provider="openai", judge_model="gpt-4o", judge_params={}, summary={})
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, eval_case_id=None, external_id="FAQ-1",
                           answer="Yes", request_payload={}, scores=[], failure_record={}))
    db_session.commit()

    cases = {c["external_id"]: c for c in client.get(f"/api/runs/{run.id}/cases").json()}
    assert cases["FAQ-1"]["question"] == "Is shipping free?"
    assert cases["FAQ-1"]["golden_answer"] == "Yes, free shipping over $50."


def test_analyze_run_late_binds_ready_repo_and_updates_analysis_options(client, db_session, monkeypatch):
    sid, tid = _seed_set_and_target(db_session)
    repo = RepoRow(name="eval-agent-core", git_url="file:///repo", ref="main",
                   clone_status="ready", local_path="/tmp/repo")
    db_session.add(repo); db_session.flush()
    run = Run(eval_set_id=sid, target_config_id=tid, status="done", repo_id=None,
              analysis_status="failed", analysis_summary={"error": "repo not ready"},
              judge_provider="openai", judge_model="gpt-4o", judge_params={})
    db_session.add(run); db_session.commit()

    enqueued = []
    monkeypatch.setattr(runs_mod, "enqueue_analyze", lambda rid: enqueued.append(rid) or "job-a")

    resp = client.post(f"/api/runs/{run.id}/analyze", json={
        "repo_id": repo.id,
        "analysis_model": "gpt-5.5",
        "analysis_prompt": "Focus on FAQ retrieval misses.",
    })

    assert resp.status_code == 200
    assert resp.json() == {"run_id": run.id, "analysis_status": "pending"}
    db_session.refresh(run)
    assert run.repo_id == repo.id
    assert run.analyze_model == "gpt-5.5"
    assert run.analysis_prompt == "Focus on FAQ retrieval misses."
    assert run.analysis_status == "pending"
    assert run.analysis_summary == {}
    assert enqueued == [run.id]


def test_analyze_run_requires_repo_when_run_has_none(client, db_session, monkeypatch):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(eval_set_id=sid, target_config_id=tid, status="done", repo_id=None,
              analysis_status="failed", judge_provider="openai", judge_model="gpt-4o",
              judge_params={})
    db_session.add(run); db_session.commit()
    monkeypatch.setattr(runs_mod, "enqueue_analyze", lambda rid: "job-a")

    resp = client.post(f"/api/runs/{run.id}/analyze", json={})

    assert resp.status_code == 400
    assert "repo" in resp.json()["detail"].lower()


def test_get_run_report_html_structure(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(eval_set_id=sid, target_config_id=tid, status="done",
              judge_provider="openai", judge_model="gpt-4o", judge_prompt_version="v1",
              judge_params={},
              summary={"pass_rate": 0.5, "passed": 1, "judged": 2, "errors": 0,
                       "dimension_avg": {"relevance": 4.5, "coherence": 2.0},
                       "latency_p95_ms": 250})
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, external_id="case-pass", answer="good answer",
                           latency_ms=100,
                           scores=[{"dimension": "relevance", "score": 5, "rationale": "relevant"},
                                   {"dimension": "coherence", "score": 4, "rationale": "ok"}],
                           overall_score=4.5, passed=True, failure_record={}))
    db_session.add(RunCase(run_id=run.id, external_id="case-fail", answer="bad answer",
                           latency_ms=400,
                           scores=[{"dimension": "relevance", "score": 3, "rationale": "off-topic"},
                                   {"dimension": "coherence", "score": 1, "rationale": "incoherent"}],
                           overall_score=2.0, passed=False,
                           failure_record={"failed_dimensions": ["coherence"], "failure_type": "quality"}))
    db_session.commit()

    resp = client.get(f"/api/runs/{run.id}/report?format=html")
    assert resp.status_code == 200
    html = resp.text
    # dark-theme KPI structure
    assert "kpis" in html
    assert "kpi" in html
    # pass rate is shown
    assert "50.0%" in html
    # dimension bar chart
    assert "relevance" in html
    assert "coherence" in html
    # failing cases table section
    assert "case-fail" in html
    # single-turn methodology note
    assert "single-turn" in html.lower()


def test_compare_runs_improved_regressed(client, db_session):
    """Compare two runs: case1 regressed (pass→fail), case2 improved (fail→pass)."""
    from app.db.models import Run, RunCase
    # run A: case1 pass, case2 fail
    run_a = Run(status="done", judge_provider="openai", judge_model="gpt",
                summary={"pass_rate": 0.5, "passed": 1, "total": 2})
    db_session.add(run_a); db_session.flush()
    db_session.add(RunCase(run_id=run_a.id, external_id="c1", passed=True, overall_score=4.5))
    db_session.add(RunCase(run_id=run_a.id, external_id="c2", passed=False, overall_score=2.0))
    # run B: case1 fail, case2 pass
    run_b = Run(status="done", judge_provider="openai", judge_model="gpt",
                summary={"pass_rate": 0.5, "passed": 1, "total": 2})
    db_session.add(run_b); db_session.flush()
    db_session.add(RunCase(run_id=run_b.id, external_id="c1", passed=False, overall_score=2.0))
    db_session.add(RunCase(run_id=run_b.id, external_id="c2", passed=True, overall_score=4.5))
    db_session.commit()

    resp = client.get(f"/api/runs/{run_a.id}/compare/{run_b.id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["improved"] == 1
    assert data["regressed"] == 1
    assert data["stable_pass"] == 0
    assert data["stable_fail"] == 0
    cases = {c["external_id"]: c for c in data["cases"]}
    assert cases["c1"]["status"] == "regressed"
    assert cases["c2"]["status"] == "improved"


def test_cancel_pending_run_marks_cancelled(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(
        eval_set_id=sid, target_config_id=tid, status="pending",
        judge_provider="openai", judge_model="gpt-4o", judge_params={},
        judge_prompt_version="v1",
        config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}},
        rq_job_id="job-pending",
    )
    db_session.add(run); db_session.commit()

    r = client.post(f"/api/runs/{run.id}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"
    updated = db_session.get(Run, run.id)
    assert updated.status == "cancelled"
    assert updated.cancel_requested is True
    assert updated.summary.get("error") == "Run cancelled by user"


def test_cancel_running_run_sets_cancel_requested(client, db_session, monkeypatch):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(
        eval_set_id=sid, target_config_id=tid, status="running",
        judge_provider="openai", judge_model="gpt-4o", judge_params={},
        judge_prompt_version="v1",
        config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}},
        summary={"total": 10, "completed": 3},
        rq_job_id="job-active",
    )
    db_session.add(run); db_session.commit()
    monkeypatch.setattr("app.api.runs.is_rq_job_active", lambda _job_id: True)

    r = client.post(f"/api/runs/{run.id}/cancel")
    assert r.status_code == 200
    updated = db_session.get(Run, run.id)
    assert updated.cancel_requested is True
    assert updated.status == "running"
    assert updated.summary["completed"] == 3


def test_cancel_running_run_without_active_worker_marks_cancelled(client, db_session, monkeypatch):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(
        eval_set_id=sid, target_config_id=tid, status="running",
        judge_provider="openai", judge_model="gpt-4o", judge_params={},
        judge_prompt_version="v1",
        config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}},
        summary={"total": 10, "completed": 3},
        rq_job_id="job-dead",
    )
    db_session.add(run); db_session.commit()
    monkeypatch.setattr("app.api.runs.is_rq_job_active", lambda _job_id: False)

    r = client.post(f"/api/runs/{run.id}/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "cancelled"
    updated = db_session.get(Run, run.id)
    assert updated.status == "cancelled"
    assert updated.summary.get("error") == "Run cancelled by user"


def test_cancel_done_run_is_rejected(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(
        eval_set_id=sid, target_config_id=tid, status="done",
        judge_provider="openai", judge_model="gpt-4o", judge_params={},
        judge_prompt_version="v1", config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}},
    )
    db_session.add(run); db_session.commit()
    assert client.post(f"/api/runs/{run.id}/cancel").status_code == 400


def test_rerun_clones_config_and_enqueues_new_run(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    source = Run(
        eval_set_id=sid, target_config_id=tid, status="failed",
        judge_provider="openai", judge_model="gpt-4o",
        judge_params={"concurrency": 3, "pass_threshold": 4.0},
        judge_prompt_version="v1",
        config_snapshot={"judge": {"provider_model": "openai/gpt-4o", "temperature": 0.1}},
        analyze_model="gpt-5.5",
        analysis_prompt="Focus on FAQ misses",
        auto_analyze=False,
        summary={"error": "worker died"},
    )
    db_session.add(source); db_session.commit()

    r = client.post(f"/api/runs/{source.id}/rerun")
    assert r.status_code == 200
    new_id = r.json()["run_id"]
    assert new_id != source.id
    assert r.json()["status"] == "pending"
    assert client.enqueued == [new_id]

    clone = db_session.get(Run, new_id)
    assert clone.eval_set_id == sid
    assert clone.target_config_id == tid
    assert clone.judge_params["concurrency"] == 3
    assert clone.analyze_model == "gpt-5.5"
    assert clone.analysis_prompt == "Focus on FAQ misses"
    assert clone.auto_analyze is False


def test_rerun_running_run_is_rejected(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(
        eval_set_id=sid, target_config_id=tid, status="running",
        judge_provider="openai", judge_model="gpt-4o", judge_params={},
        judge_prompt_version="v1", config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}},
    )
    db_session.add(run); db_session.commit()
    assert client.post(f"/api/runs/{run.id}/rerun").status_code == 400


def test_delete_run_removes_run_and_cases(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(
        eval_set_id=sid, target_config_id=tid, status="done",
        judge_provider="openai", judge_model="gpt-4o", judge_params={},
        judge_prompt_version="v1", config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}},
    )
    db_session.add(run); db_session.flush()
    db_session.add(RunCase(run_id=run.id, external_id="c1", request_payload={"message": "hi"}))
    db_session.commit()

    assert client.delete(f"/api/runs/{run.id}").status_code == 200
    assert db_session.get(Run, run.id) is None
    assert db_session.query(RunCase).filter_by(run_id=run.id).count() == 0


def test_delete_run_not_found(client):
    assert client.delete("/api/runs/999").status_code == 404


def test_delete_pending_run_is_rejected(client, db_session):
    sid, tid = _seed_set_and_target(db_session)
    run = Run(
        eval_set_id=sid, target_config_id=tid, status="pending",
        judge_provider="openai", judge_model="gpt-4o", judge_params={},
        judge_prompt_version="v1", config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}},
    )
    db_session.add(run); db_session.commit()
    resp = client.delete(f"/api/runs/{run.id}")
    assert resp.status_code == 400
    assert "cancel" in resp.json()["detail"].lower()
