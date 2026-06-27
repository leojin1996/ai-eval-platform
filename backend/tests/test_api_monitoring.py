from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_session
from app.db.models import EvalSet, Run, RunCase, TargetConfigRow
from app.main import create_app


@pytest.fixture
def client(db_session):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    return TestClient(app)


def _seed_monitoring_data(session):
    now = datetime.now(timezone.utc)
    eval_set = EvalSet(name="support-regression")
    target = TargetConfigRow(
        name="production-api",
        base_url="https://target.test",
        endpoint_path="/chat",
        method="POST",
        auth={"type": "none"},
        request_template={"message": "{{turns[-1].content}}"},
        response_extractor={"answer": "$.answer"},
    )
    session.add_all([eval_set, target])
    session.flush()

    run_a = Run(
        eval_set_id=eval_set.id,
        target_config_id=target.id,
        status="done",
        judge_provider="openai",
        judge_model="gpt-4o",
        judge_params={},
        started_at=now - timedelta(days=1),
        finished_at=now - timedelta(days=1, minutes=-3),
        summary={"pass_rate": 0.5, "passed": 1, "judged": 2, "errors": 1, "latency_p95_ms": 320},
    )
    run_b = Run(
        eval_set_id=eval_set.id,
        target_config_id=target.id,
        status="running",
        judge_provider="openai",
        judge_model="gpt-4o-mini",
        judge_params={},
        started_at=now,
        summary={},
    )
    session.add_all([run_a, run_b])
    session.flush()

    session.add_all(
        [
            RunCase(run_id=run_a.id, external_id="pass", latency_ms=100, passed=True, overall_score=4.5,
                    response_raw={"tools_called": ["faq_tool", "page_tool"]},
                    target_usage={"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "llm_calls": 2}),
            RunCase(run_id=run_a.id, external_id="fail", latency_ms=320, error="HTTP 500", passed=False, overall_score=2.0,
                    response_raw={"tools_called": ["order_tool"]},
                    target_usage={"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10, "llm_calls": 1}),
            RunCase(run_id=run_b.id, external_id="active", latency_ms=200, passed=None, overall_score=None),
        ]
    )
    session.commit()


def test_monitoring_summary_series_and_groups(client, db_session):
    _seed_monitoring_data(db_session)

    resp = client.get("/api/monitoring?range_days=7&group_by=target")

    assert resp.status_code == 200
    body = resp.json()
    assert body["summary"]["run_count"] == 2
    assert body["summary"]["case_count"] == 3
    assert body["summary"]["active_runs"] == 1
    assert body["summary"]["error_rate"] == pytest.approx(1 / 3)
    assert body["summary"]["avg_pass_rate"] == 0.5
    assert body["summary"]["avg_score"] == pytest.approx(3.25)
    assert body["summary"]["latency_p95_ms"] == 320
    assert body["summary"]["target_tokens_total"] == 25
    assert body["summary"]["target_prompt_tokens"] == 18
    assert body["summary"]["target_completion_tokens"] == 7
    assert body["summary"]["llm_call_count"] == 3
    assert body["summary"]["input_tokens_total"] == 18
    assert body["summary"]["output_tokens_total"] == 7
    assert body["summary"]["tools_called_total"] == 3

    assert len(body["series"]) == 7
    assert sum(point["run_count"] for point in body["series"]) == 2
    assert sum(point["case_count"] for point in body["series"]) == 3
    assert sum(point["error_count"] for point in body["series"]) == 1
    assert sum(point["target_tokens_total"] for point in body["series"]) == 25
    assert sum(point["llm_call_count"] for point in body["series"]) == 3
    assert sum(point["tools_called_total"] for point in body["series"]) == 3

    assert body["groups"] == [
        {
            "key": str(db_session.query(TargetConfigRow).one().id),
            "label": "production-api",
            "run_count": 2,
            "case_count": 3,
            "error_rate": pytest.approx(1 / 3),
            "avg_pass_rate": 0.5,
            "latency_p95_ms": 320,
            "target_tokens_total": 25,
            "llm_call_count": 3,
            "tools_called_total": 3,
        }
    ]
