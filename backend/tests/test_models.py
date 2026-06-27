from app.db.models import Run, RunCase, EvalSet


def test_run_and_runcase_roundtrip_with_json_columns(db_session):
    es = EvalSet(name="set-a", source_filename="a.csv")
    db_session.add(es)
    db_session.flush()

    run = Run(
        eval_set_id=es.id,
        target_config_id=None,
        repo_id=None,
        judge_provider="openai",
        judge_model="gpt-4o",
        judge_params={"temperature": 0.0},
        judge_prompt_version="v1",
        status="done",
        summary={"pass_rate": 0.5},
    )
    db_session.add(run)
    db_session.flush()

    rc = RunCase(
        run_id=run.id,
        external_id="c1",
        request_payload={"message": "hi"},
        answer="hello",
        latency_ms=12,
        scores=[{"dimension": "relevance", "score": 4}],
        overall_score=4.0,
        passed=True,
        failure_record={},
        target_usage={"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
    )
    db_session.add(rc)
    db_session.commit()

    got = db_session.query(RunCase).filter_by(run_id=run.id).one()
    assert got.scores[0]["dimension"] == "relevance"
    assert got.target_usage["total_tokens"] == 5
    assert got.run.judge_model == "gpt-4o"
