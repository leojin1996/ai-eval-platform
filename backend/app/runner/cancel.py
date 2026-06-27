from __future__ import annotations

from datetime import datetime, timezone

from app.db.models import Run


class RunCancelled(Exception):
    """Raised when a run stops early because the user requested cancellation."""


def is_cancel_requested(session, run_id: int) -> bool:
    session.expire_all()
    run = session.get(Run, run_id)
    return bool(run and run.cancel_requested)


def finalize_cancel(session, run: Run, *, message: str = "Run cancelled by user") -> None:
    summary = dict(run.summary or {})
    summary["error"] = message
    run.status = "cancelled"
    run.finished_at = datetime.now(timezone.utc)
    run.summary = summary
    session.commit()


def try_cancel_rq_job(job_id: str | None) -> None:
    if not job_id:
        return
    try:
        from rq.exceptions import NoSuchJobError
        from rq.job import Job

        from app.runner.queue import _connection

        job = Job.fetch(job_id, connection=_connection())
        job.cancel()
    except Exception:
        # Best-effort: worker may already be running or the job may be gone.
        pass
