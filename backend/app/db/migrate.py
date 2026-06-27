from __future__ import annotations
from sqlalchemy import text
from sqlalchemy.engine import Engine

_COLUMNS = {
    "eval_sets": [("description", "TEXT")],
    "repos": [("name", "VARCHAR"), ("clone_status", "VARCHAR DEFAULT 'pending'"),
              ("clone_error", "TEXT"), ("log_source", "JSON"),
              ("source_type", "VARCHAR DEFAULT 'git'")],
    "runs": [("analysis_status", "VARCHAR DEFAULT 'none'"), ("analysis_summary", "JSON"),
             ("analyze_model", "VARCHAR"), ("analysis_prompt", "TEXT"),
             ("auto_analyze", "BOOLEAN DEFAULT 1"),
             ("cancel_requested", "BOOLEAN DEFAULT 0"), ("rq_job_id", "VARCHAR")],
    "run_cases": [("diagnosis", "JSON"), ("target_usage", "JSON")],
}

def ensure_columns(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    with engine.begin() as conn:
        for table, cols in _COLUMNS.items():
            existing = {r[1] for r in conn.execute(text(f"PRAGMA table_info({table})"))}
            if not existing:
                continue  # table absent (fresh DB) -> create_all handles it
            for name, decl in cols:
                if name not in existing:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {decl}"))
