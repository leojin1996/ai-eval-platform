from app.db.models import RepoRow
from app.whitebox.clone_job import clone_repo_job

def test_clone_job_marks_ready(db_session):
    r = RepoRow(git_url="file:///x", ref="main", clone_status="pending"); db_session.add(r); db_session.commit()
    def fake_clone(git_url, branch, dest_root, token_env=None):
        return {"local_path": "/cache/abc", "commit_sha": "deadbeef"}
    clone_repo_job(r.id, session_factory=lambda: db_session, clone_fn=fake_clone)
    db_session.refresh(r)
    assert r.clone_status == "ready" and r.commit_sha == "deadbeef" and r.local_path == "/cache/abc"

def test_clone_job_marks_failed(db_session):
    r = RepoRow(git_url="file:///x", ref="main", clone_status="pending"); db_session.add(r); db_session.commit()
    def boom(*a, **k): raise RuntimeError("no such ref")
    clone_repo_job(r.id, session_factory=lambda: db_session, clone_fn=boom)
    db_session.refresh(r)
    assert r.clone_status == "failed" and "no such ref" in (r.clone_error or "")


def test_clone_job_none_repo_returns_without_raising(db_session):
    """clone_repo_job with a non-existent repo_id returns the id without raising."""
    result = clone_repo_job(99999, session_factory=lambda: db_session)
    assert result == 99999


def test_clone_job_local_uses_register_and_marks_ready(db_session):
    r = RepoRow(source_type="local", git_url="/data/local-projects/ecosa-ai",
                clone_status="pending")
    db_session.add(r); db_session.commit()
    seen = {}
    def fake_register(path):
        seen["path"] = path
        return {"local_path": path, "commit_sha": None}
    def boom_clone(*a, **k):
        raise AssertionError("git clone must not run for a local project")
    clone_repo_job(r.id, session_factory=lambda: db_session,
                   clone_fn=boom_clone, register_local_fn=fake_register)
    db_session.refresh(r)
    assert seen["path"] == "/data/local-projects/ecosa-ai"
    assert r.clone_status == "ready" and r.local_path == "/data/local-projects/ecosa-ai"


def test_clone_job_local_missing_path_marks_failed(db_session):
    r = RepoRow(source_type="local", git_url="/nope", clone_status="pending")
    db_session.add(r); db_session.commit()
    def fake_register(path):
        raise RuntimeError("local path not found inside the container: /nope")
    clone_repo_job(r.id, session_factory=lambda: db_session, register_local_fn=fake_register)
    db_session.refresh(r)
    assert r.clone_status == "failed" and "not found" in (r.clone_error or "")
