from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from app.api.deps import get_session
from app.api.schemas_api import RepoIn, RepoOut
from app.db.models import RepoRow, Run
from app.runner.queue import enqueue_clone

router = APIRouter()


def _out(r) -> RepoOut:
    return RepoOut(id=r.id, name=r.name, source_type=r.source_type or "git",
                   git_url=r.git_url, branch=r.ref, local_path=r.local_path,
                   clone_status=r.clone_status, commit_sha=r.commit_sha,
                   clone_error=r.clone_error, log_source=r.log_source)


@router.post("/repos", response_model=RepoOut)
def create_repo(body: RepoIn, session=Depends(get_session)):
    if body.source_type == "local":
        path = (body.local_path or "").strip()
        if not path:
            raise HTTPException(400, "local_path is required for a local project")
        # git_url stores the configured source location (here, the local path) so
        # the existing NOT NULL column and list/display logic keep working.
        row = RepoRow(name=body.name, source_type="local", git_url=path, ref=None,
                      log_source=body.log_source, clone_status="pending")
    else:
        url = (body.git_url or "").strip()
        if not url:
            raise HTTPException(400, "git_url is required for a git repository")
        row = RepoRow(name=body.name, source_type="git", git_url=url, ref=body.branch,
                      log_source=body.log_source, clone_status="pending")
    session.add(row); session.commit()
    enqueue_clone(row.id)
    return _out(row)


@router.get("/repos", response_model=list[RepoOut])
def list_repos(session=Depends(get_session)):
    return [_out(r) for r in session.query(RepoRow).order_by(RepoRow.id.desc()).all()]


@router.post("/repos/{repo_id}/clone", response_model=RepoOut)
def reclone(repo_id: int, session=Depends(get_session)):
    r = session.get(RepoRow, repo_id)
    if r is None: raise HTTPException(404, "repo not found")
    r.clone_status = "pending"; session.commit(); enqueue_clone(repo_id)
    return _out(r)


@router.delete("/repos/{repo_id}")
def delete_repo(repo_id: int, session=Depends(get_session)):
    r = session.get(RepoRow, repo_id)
    if r is None:
        raise HTTPException(404, "repo not found")
    run_count = session.query(Run).filter_by(repo_id=repo_id).count()
    if run_count > 0:
        raise HTTPException(400, detail="Cannot delete repository: it is used by one or more runs.")
    session.delete(r)
    session.commit()
    return {"ok": True}
