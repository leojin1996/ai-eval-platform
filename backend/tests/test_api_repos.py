import pytest
from fastapi.testclient import TestClient
import app.api.repos as repos_mod
from app.main import create_app
from app.api.deps import get_session
from app.db.models import RepoRow

@pytest.fixture
def client(db_session, monkeypatch):
    enq = []
    monkeypatch.setattr(repos_mod, "enqueue_clone", lambda rid: enq.append(rid) or "job")
    app = create_app(); app.dependency_overrides[get_session] = lambda: db_session
    c = TestClient(app); c.enq = enq; return c

def test_create_repo_enqueues_clone(client, db_session):
    r = client.post("/api/repos", json={"name": "ecosa", "git_url": "file:///x", "branch": "main",
                                        "log_source": {"type": "local_dir", "path": "/logs"}})
    assert r.status_code == 200
    rid = r.json()["id"]
    assert client.enq == [rid]
    row = db_session.get(RepoRow, rid)
    assert row.clone_status == "pending" and row.source_type == "git"
    lst = client.get("/api/repos").json()
    assert lst[0]["clone_status"] == "pending" and lst[0]["branch"] == "main"


def test_create_local_repo_stores_path_and_enqueues(client, db_session):
    r = client.post("/api/repos", json={"name": "ecosa-local", "source_type": "local",
                                        "local_path": "/data/local-projects/ecosa-ai"})
    assert r.status_code == 200
    body = r.json()
    rid = body["id"]
    assert client.enq == [rid]
    assert body["source_type"] == "local"
    assert body["git_url"] == "/data/local-projects/ecosa-ai"
    row = db_session.get(RepoRow, rid)
    assert row.source_type == "local" and row.git_url == "/data/local-projects/ecosa-ai"
    assert row.ref is None and row.clone_status == "pending"


def test_create_local_repo_requires_path(client):
    r = client.post("/api/repos", json={"name": "x", "source_type": "local", "local_path": "   "})
    assert r.status_code == 400


def test_create_git_repo_requires_url(client):
    r = client.post("/api/repos", json={"name": "x", "source_type": "git"})
    assert r.status_code == 400


def test_delete_repo(client, db_session):
    r = client.post("/api/repos", json={"name": "ecosa", "git_url": "file:///x", "branch": "main",
                                        "log_source": {"type": "none"}})
    rid = r.json()["id"]
    assert client.delete(f"/api/repos/{rid}").status_code == 200
    assert db_session.get(RepoRow, rid) is None


def test_delete_repo_not_found(client):
    assert client.delete("/api/repos/999").status_code == 404


def test_delete_repo_blocked_when_used_by_run(client, db_session):
    from app.db.models import Run
    r = client.post("/api/repos", json={"name": "ecosa", "git_url": "file:///x", "branch": "main",
                                        "log_source": {"type": "none"}})
    rid = r.json()["id"]
    db_session.add(Run(repo_id=rid))
    db_session.commit()
    resp = client.delete(f"/api/repos/{rid}")
    assert resp.status_code == 400
    assert "runs" in resp.json()["detail"].lower()
