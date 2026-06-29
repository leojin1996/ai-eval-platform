from __future__ import annotations
from app.whitebox.orchestrator import analyze_run

def analyze_run_job(run_id: int, locale: str | None = None, *, session_factory=None) -> int:
    own = session_factory is None
    if own:
        from app.api.deps import SessionLocal
        session_factory = SessionLocal
    session = session_factory()
    try:
        analyze_run(session, run_id, locale=locale)
        return run_id
    finally:
        if own:
            session.close()
