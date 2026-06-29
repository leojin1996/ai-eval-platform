from __future__ import annotations
from redis import Redis
from rq import Queue
from app.config import get_settings
from app.runtime_config import get_runtime_config


def _connection() -> Redis:
    return Redis.from_url(getattr(get_settings(), "redis_url", "redis://localhost:6379/0"))


def get_queue() -> Queue:
    return Queue("evals", connection=_connection())


def enqueue_run(run_id: int) -> str:
    from app.runner.service import execute_run
    timeout = get_runtime_config().run_job_timeout
    job = get_queue().enqueue(execute_run, run_id, job_timeout=timeout)
    return job.id


def enqueue_clone(repo_id: int) -> str:
    from app.whitebox.clone_job import clone_repo_job
    return get_queue().enqueue(clone_repo_job, repo_id, job_timeout=7200).id


def enqueue_analyze(run_id: int, locale: str | None = None) -> str:
    from app.whitebox.analysis_job import analyze_run_job
    timeout = get_runtime_config().analyze_job_timeout
    return get_queue().enqueue(analyze_run_job, run_id, locale, job_timeout=timeout).id
