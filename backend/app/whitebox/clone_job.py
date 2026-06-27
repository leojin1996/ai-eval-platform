from __future__ import annotations
from app.db.models import RepoRow
from app.whitebox.repo_clone import clone_repo, register_local_repo
from app.config import get_settings

def clone_repo_job(repo_id: int, *, session_factory=None, clone_fn=clone_repo,
                   register_local_fn=register_local_repo) -> int:
    own = session_factory is None
    if own:
        from app.api.deps import SessionLocal
        session_factory = SessionLocal
    session = session_factory()
    try:
        repo = session.get(RepoRow, repo_id)
        if repo is None:
            return repo_id
        repo.clone_status = "cloning"; session.commit()
        try:
            if (repo.source_type or "git") == "local":
                # For local projects git_url holds the configured absolute path.
                out = register_local_fn(repo.git_url)
            else:
                out = clone_fn(repo.git_url, repo.ref or "main", get_settings().repos_cache_dir,
                               token_env="ECOSA_GIT_ACCESS_TOKEN")
            repo.local_path = out["local_path"]; repo.commit_sha = out["commit_sha"]
            repo.clone_status = "ready"; repo.clone_error = None
        except Exception as e:
            repo.clone_status = "failed"; repo.clone_error = f"{type(e).__name__}: {e}"
        session.commit()
        return repo_id
    finally:
        if own:
            session.close()
