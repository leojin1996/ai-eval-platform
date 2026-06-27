from sqlalchemy import text
from app.db.session import make_engine, create_all
from app.db.migrate import ensure_columns

def test_ensure_columns_adds_missing_and_is_idempotent(tmp_path):
    url = f"sqlite:///{tmp_path/'old.db'}"
    eng = make_engine(url)
    # simulate an OLD schema: tables without the new columns
    with eng.begin() as c:
        c.execute(text("CREATE TABLE runs (id INTEGER PRIMARY KEY, status TEXT)"))
        c.execute(text("CREATE TABLE run_cases (id INTEGER PRIMARY KEY, run_id INTEGER)"))
    ensure_columns(eng)
    ensure_columns(eng)  # idempotent
    with eng.connect() as c:
        run_cols = {r[1] for r in c.execute(text("PRAGMA table_info(runs)"))}
        case_cols = {r[1] for r in c.execute(text("PRAGMA table_info(run_cases)"))}
    assert {"analysis_status", "analysis_summary", "analyze_model", "auto_analyze",
            "cancel_requested", "rq_job_id"} <= run_cols
    assert "target_usage" in case_cols
