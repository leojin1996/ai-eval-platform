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


def is_rq_job_active(job_id: str | None) -> bool:
    if not job_id:
        return False
    try:
        from rq.job import Job, JobStatus

        from app.runner.queue import _connection

        job = Job.fetch(job_id, connection=_connection())
        status = job.get_status(refresh=True)
        return status in (JobStatus.QUEUED, JobStatus.STARTED, JobStatus.DEFERRED, JobStatus.SCHEDULED)
    except Exception:
        return False


def try_cancel_rq_job(job_id: str | None) -> bool:
    """Best-effort RQ cancel. Returns True if a live job was found and cancelled."""
    if not job_id:
        return False
    try:
        from rq.exceptions import NoSuchJobError
        from rq.job import Job

        from app.runner.queue import _connection

        job = Job.fetch(job_id, connection=_connection())
        if not is_rq_job_active(job_id):
            return False
        job.cancel()
        return True
    except NoSuchJobError:
        return False
    except Exception:
        return False


def reconcile_stale_runs(session) -> None:
    """Mark orphaned or cancel-requested runs terminal after worker/API restarts."""
    runs = session.query(Run).filter(Run.status.in_(("pending", "running"))).all()
    for run in runs:
        active = is_rq_job_active(run.rq_job_id)
        if run.cancel_requested:
            if run.status == "pending" or not active:
                finalize_cancel(session, run)
            continue
        if run.status == "running" and not active:
            summary = dict(run.summary or {})
            summary["error"] = "Worker stopped before the run finished"
            run.status = "failed"
            run.finished_at = datetime.now(timezone.utc)
            run.summary = summary
            session.commit()
