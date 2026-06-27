import io
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.api.deps import get_session
from app.db.session import make_engine, make_session_factory, create_all


@pytest.fixture
def client(db_session):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    return TestClient(app)


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_upload_csv_eval_set(client):
    csv = b"question,region\nWhat is your return policy?,AU\nDo you ship to NZ?,NZ\n"
    r = client.post("/api/eval-sets", data={"name": "set-a", "description": "Primary QA benchmark"},
                    files={"file": ("e.csv", io.BytesIO(csv), "text/csv")})
    assert r.status_code == 200
    body = r.json()
    assert body["case_count"] == 2 and body["name"] == "set-a"
    assert body["description"] == "Primary QA benchmark"

    lst = client.get("/api/eval-sets").json()
    assert lst[0]["case_count"] == 2
    assert lst[0]["description"] == "Primary QA benchmark"

    cases = client.get(f"/api/eval-sets/{body['id']}/cases").json()
    assert cases[0]["question"] == "What is your return policy?"
    assert cases[0]["metadata"]["region"] == "AU"


def test_create_manual_eval_set(client):
    payload = {
        "name": "manual-eval-set",
        "entries": [
            {
                "input_prompt": "Summarize the refund policy.",
                "expected_output": "The answer should mention refunds within 30 days.",
            },
            {
                "input_prompt": "Do you support enterprise SSO?",
                "expected_output": "The answer should confirm SSO support.",
            },
        ],
    }

    r = client.post("/api/eval-sets/manual", json=payload)

    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "manual-eval-set"
    assert body["case_count"] == 2

    cases = client.get(f"/api/eval-sets/{body['id']}/cases").json()
    assert cases == [
        {
            "external_id": "manual-1",
            "question": "Summarize the refund policy.",
            "golden_answer": "The answer should mention refunds within 30 days.",
            "dimensions": None,
            "metadata": {"source": "manual"},
        },
        {
            "external_id": "manual-2",
            "question": "Do you support enterprise SSO?",
            "golden_answer": "The answer should confirm SSO support.",
            "dimensions": None,
            "metadata": {"source": "manual"},
        },
    ]
