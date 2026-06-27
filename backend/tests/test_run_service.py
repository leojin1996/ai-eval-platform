import pytest
from datetime import datetime, timezone
from app.db.models import EvalSet, EvalCaseRow, TargetConfigRow, Run, RunCase
from app.schemas import HttpResult, JudgeResult, DimensionScore
from app.runner.service import load_run_inputs, execute_run


def _seed(session):
    es = EvalSet(name="s", source_filename="s.csv")
    session.add(es); session.flush()
    session.add(EvalCaseRow(eval_set_id=es.id, external_id="1",
                            turns=[{"role": "user", "content": "hi"}], case_metadata={"region": "AU"}))
    tc = TargetConfigRow(name="t", base_url="https://x.test", endpoint_path="/chat", method="POST",
                         auth={"type": "none", "header_name": "Authorization", "token_env": None},
                         request_template={"message": "{{turns[-1].content}}"},
                         response_extractor={"answer": "$.answer"})
    session.add(tc); session.flush()
    run = Run(eval_set_id=es.id, target_config_id=tc.id, status="pending",
              judge_provider="openai", judge_model="gpt-4o",
              judge_params={"temperature": 0.0, "concurrency": 2, "pass_threshold": 3.5},
              judge_prompt_version="v1",
              config_snapshot={"judge": {"provider_model": "openai/gpt-4o", "temperature": 0.0,
                                         "prompt_version": "v1", "api_key_env": None, "api_base": None}})
    session.add(run); session.commit()
    return run.id


def test_load_run_inputs_rebuilds_domain_objects(db_session):
    rid = _seed(db_session)
    cases, target, judge, repo_id, eval_case_ids = load_run_inputs(db_session, rid)
    assert cases[0].last_user_message == "hi"
    assert cases[0].metadata["region"] == "AU"
    assert target.endpoint_path == "/chat"
    assert judge.provider_model == "openai/gpt-4o"
    assert eval_case_ids == {"1": db_session.query(EvalCaseRow).filter_by(external_id="1").one().id}


def test_execute_run_marks_done_and_persists_cases(db_session):
    rid = _seed(db_session)

    async def _call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    out = execute_run(rid, session_factory=lambda: db_session, call_fn=_call, judge_fn=_judge)
    assert out == rid
    assert db_session.get(Run, rid).status == "done"
    assert db_session.query(RunCase).filter_by(run_id=rid).count() == 1


def test_execute_run_uses_direct_target_token_before_env_var(db_session, monkeypatch):
    rid = _seed(db_session)
    run = db_session.get(Run, rid)
    target = db_session.get(TargetConfigRow, run.target_config_id)
    target.auth = {
        "type": "bearer",
        "header_name": "Authorization",
        "token_env": "TARGET_BEARER_TOKEN",
        "token": "direct-secret",
    }
    db_session.commit()
    monkeypatch.setenv("TARGET_BEARER_TOKEN", "env-secret")
    seen = {}

    async def _call(spec, timeout=30.0, client=None):
        seen["authorization"] = spec.headers.get("Authorization")
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    execute_run(rid, session_factory=lambda: db_session, call_fn=_call, judge_fn=_judge)

    assert seen["authorization"] == "Bearer direct-secret"


def test_execute_run_falls_back_to_token_env(db_session, monkeypatch):
    rid = _seed(db_session)
    run = db_session.get(Run, rid)
    target = db_session.get(TargetConfigRow, run.target_config_id)
    target.auth = {"type": "bearer", "header_name": "Authorization", "token_env": "TARGET_BEARER_TOKEN"}
    db_session.commit()
    monkeypatch.setenv("TARGET_BEARER_TOKEN", "env-secret")
    seen = {}

    async def _call(spec, timeout=30.0, client=None):
        seen["authorization"] = spec.headers.get("Authorization")
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    execute_run(rid, session_factory=lambda: db_session, call_fn=_call, judge_fn=_judge)

    assert seen["authorization"] == "Bearer env-secret"


def test_execute_run_links_run_cases_to_eval_cases(db_session):
    """Each persisted RunCase must carry eval_case_id so the report can show
    the golden answer alongside the model answer."""
    rid = _seed(db_session)

    async def _call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    execute_run(rid, session_factory=lambda: db_session, call_fn=_call, judge_fn=_judge)
    rc = db_session.query(RunCase).filter_by(run_id=rid).one()
    ec = db_session.query(EvalCaseRow).filter_by(external_id="1").one()
    assert rc.eval_case_id == ec.id


def test_execute_run_marks_failed_when_inputs_broken(db_session):
    # Run exists (so it is loaded and set to "running"), but its target_config_id
    # points nowhere -> load_run_inputs raises -> the except branch writes "failed".
    es = EvalSet(name="s"); db_session.add(es); db_session.flush()
    db_session.add(EvalCaseRow(eval_set_id=es.id, external_id="1",
                               turns=[{"role": "user", "content": "hi"}]))
    run = Run(eval_set_id=es.id, target_config_id=999999, status="pending",
              judge_provider="openai", judge_model="gpt-4o", judge_params={},
              judge_prompt_version="v1", config_snapshot={"judge": {"provider_model": "openai/gpt-4o"}})
    db_session.add(run); db_session.commit()
    rid = run.id

    with pytest.raises(Exception):
        execute_run(rid, session_factory=lambda: db_session)
    assert db_session.get(Run, rid).status == "failed"


def test_execute_run_with_real_sessionmaker(tmp_path):
    # Production-style path: a real sessionmaker (NOT a lambda) on a temp-file DB.
    # This is the test that catches the `session_factory.__name__` bug — a sessionmaker
    # has no __name__, so a finally-block that inspects it would raise here.
    from app.db.session import make_engine, make_session_factory, create_all
    engine = make_engine(f"sqlite:///{tmp_path / 'it.db'}")
    create_all(engine)
    Factory = make_session_factory(engine)
    seed = Factory()
    rid = _seed(seed)
    seed.close()

    async def _call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    out = execute_run(rid, session_factory=Factory, call_fn=_call, judge_fn=_judge)
    assert out == rid
    check = Factory()
    assert check.get(Run, rid).status == "done"
    check.close()


def test_execute_run_recovers_when_persist_commit_fails(db_session, monkeypatch):
    from sqlalchemy.exc import OperationalError
    rid = _seed(db_session)

    async def _ok_call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _ok_judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    real_commit = db_session.commit
    state = {"n": 0}

    def flaky_commit():
        state["n"] += 1
        if state["n"] == 2:   # 1 = worker's running-commit; 2 = _persist's done-commit
            raise OperationalError("database is locked", None, Exception("locked"))
        return real_commit()

    monkeypatch.setattr(db_session, "commit", flaky_commit)

    with pytest.raises(Exception):
        execute_run(rid, session_factory=lambda: db_session, call_fn=_ok_call, judge_fn=_ok_judge)

    monkeypatch.setattr(db_session, "commit", real_commit)   # restore for the read
    assert db_session.get(Run, rid).status == "failed"


def test_execute_run_default_session_factory(monkeypatch, tmp_path):
    from app.db.session import make_engine, make_session_factory, create_all
    import app.api.deps as deps
    engine = make_engine(f"sqlite:///{tmp_path / 'def.db'}")
    create_all(engine)
    Factory = make_session_factory(engine)
    monkeypatch.setattr(deps, "SessionLocal", Factory)
    seed = Factory(); rid = _seed(seed); seed.close()

    async def _call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    out = execute_run(rid, call_fn=_call, judge_fn=_judge)   # NO session_factory -> default path
    assert out == rid
    check = Factory(); assert check.get(Run, rid).status == "done"; check.close()


def _seed_with_repo(session, auto_analyze=True, clone_status="ready"):
    """Seed a run that has a linked repo."""
    from app.db.models import RepoRow
    repo = RepoRow(git_url="file:///x", ref="main", clone_status=clone_status,
                   local_path="/tmp", log_source={"type": "none"})
    session.add(repo); session.flush()
    es = EvalSet(name="s2"); session.add(es); session.flush()
    session.add(EvalCaseRow(eval_set_id=es.id, external_id="1",
                            turns=[{"role": "user", "content": "hi"}]))
    tc = TargetConfigRow(name="t2", base_url="https://x.test", endpoint_path="/chat", method="POST",
                         auth={"type": "none"}, request_template={"message": "{{turns[-1].content}}"},
                         response_extractor={"answer": "$.answer"})
    session.add(tc); session.flush()
    run = Run(eval_set_id=es.id, target_config_id=tc.id, repo_id=repo.id,
              status="pending", auto_analyze=auto_analyze,
              judge_provider="openai", judge_model="gpt-4o",
              judge_params={"temperature": 0.0, "concurrency": 2, "pass_threshold": 3.5},
              judge_prompt_version="v1",
              config_snapshot={"judge": {"provider_model": "openai/gpt-4o", "temperature": 0.0,
                                         "prompt_version": "v1", "api_key_env": None, "api_base": None}})
    session.add(run); session.commit()
    return run.id


def test_execute_run_skips_when_already_cancelled(db_session, monkeypatch):
    rid = _seed(db_session)
    run = db_session.get(Run, rid)
    run.cancel_requested = True
    run.status = "cancelled"
    db_session.commit()

    def _should_not_run(*a, **k):
        raise AssertionError("run_evaluation should not start for cancelled runs")

    monkeypatch.setattr("app.runner.service.asyncio.run", _should_not_run)
    out = execute_run(rid, session_factory=lambda: db_session)
    assert out == rid
    assert db_session.get(Run, rid).status == "cancelled"


def test_execute_run_auto_triggers_analyze_when_repo_and_auto_analyze(db_session, monkeypatch):
    """After eval completes, enqueue_analyze is called when run.repo_id and auto_analyze=True."""
    enqueued = []

    # enqueue_analyze is imported lazily (local import inside execute_run).
    # We patch it in the queue module so the lazy import resolves to our stub.
    import app.runner.queue as queue_mod
    monkeypatch.setattr(queue_mod, "enqueue_analyze", lambda rid: enqueued.append(rid) or "ja")

    rid = _seed_with_repo(db_session, auto_analyze=True)

    async def _call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    execute_run(rid, session_factory=lambda: db_session, call_fn=_call, judge_fn=_judge)
    assert enqueued == [rid]


def test_execute_run_no_auto_analyze_when_flag_is_false(db_session, monkeypatch):
    """When auto_analyze=False, enqueue_analyze must NOT be called."""
    import app.runner.queue as queue_mod
    enqueued = []
    monkeypatch.setattr(queue_mod, "enqueue_analyze", lambda rid: enqueued.append(rid) or "ja")

    rid = _seed_with_repo(db_session, auto_analyze=False)

    async def _call(spec, timeout=30.0, client=None):
        return HttpResult(status_code=200, raw={"answer": "yo"}, latency_ms=5)

    def _judge(case, answer, config, *, complete_fn=None, pass_threshold=3.5):
        return JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                           overall_score=5.0, passed=True)

    execute_run(rid, session_factory=lambda: db_session, call_fn=_call, judge_fn=_judge)
    assert enqueued == []
