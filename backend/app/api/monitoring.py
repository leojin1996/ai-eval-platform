from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import ceil
from typing import Any

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_session
from app.db.models import EvalSet, Run, RunCase, TargetConfigRow

router = APIRouter()

_ACTIVE_STATUSES = {"pending", "running"}
_GROUP_BY_VALUES = {"target", "eval_set", "judge_model", "status"}


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _run_time(run: Run) -> datetime | None:
    return _as_utc(run.started_at) or _as_utc(run.finished_at)


def _percentile_95(values: list[int]) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, ceil(len(ordered) * 0.95) - 1)
    return ordered[index]


def _avg(values: list[float]) -> float | None:
    if not values:
        return None
    return round(sum(values) / len(values), 3)


def _int_metric(value: Any) -> int:
    if isinstance(value, bool) or value is None:
        return 0
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return 0


def _llm_calls(case: RunCase) -> int:
    usage = case.target_usage or {}
    explicit = _int_metric(usage.get("llm_calls"))
    if explicit:
        return explicit
    return 1 if _int_metric(usage.get("total_tokens")) else 0


def _tools_called(case: RunCase) -> int:
    raw = case.response_raw or {}
    if not isinstance(raw, dict):
        return 0
    explicit = _int_metric(raw.get("tools_called_count"))
    if explicit:
        return explicit
    tools = raw.get("tools_called")
    if isinstance(tools, list):
        return len(tools)
    return 0


def _metrics(runs: list[Run], cases_by_run: dict[int, list[RunCase]]) -> dict[str, Any]:
    cases = [case for run in runs for case in cases_by_run.get(run.id, [])]
    errors = sum(1 for case in cases if case.error)
    pass_rates = [
        float((run.summary or {}).get("pass_rate"))
        for run in runs
        if isinstance((run.summary or {}).get("pass_rate"), (int, float))
    ]
    scores = [float(case.overall_score) for case in cases if case.overall_score is not None]
    latencies = [int(case.latency_ms) for case in cases if case.latency_ms is not None]
    case_count = len(cases)
    prompt_tokens = sum(_int_metric((case.target_usage or {}).get("prompt_tokens")) for case in cases)
    completion_tokens = sum(_int_metric((case.target_usage or {}).get("completion_tokens")) for case in cases)
    total_tokens = sum(_int_metric((case.target_usage or {}).get("total_tokens")) for case in cases)
    llm_call_count = sum(_llm_calls(case) for case in cases)
    tools_called_total = sum(_tools_called(case) for case in cases)
    return {
        "run_count": len(runs),
        "case_count": case_count,
        "active_runs": sum(1 for run in runs if run.status in _ACTIVE_STATUSES),
        "error_count": errors,
        "error_rate": errors / case_count if case_count else 0.0,
        "avg_pass_rate": _avg(pass_rates),
        "avg_score": _avg(scores),
        "latency_p95_ms": _percentile_95(latencies),
        "target_prompt_tokens": prompt_tokens,
        "target_completion_tokens": completion_tokens,
        "target_tokens_total": total_tokens,
        "input_tokens_total": prompt_tokens,
        "output_tokens_total": completion_tokens,
        "llm_call_count": llm_call_count,
        "tools_called_total": tools_called_total,
    }


def _group_key(run: Run, group_by: str) -> str:
    if group_by == "target":
        return str(run.target_config_id or "none")
    if group_by == "eval_set":
        return str(run.eval_set_id or "none")
    if group_by == "judge_model":
        provider = run.judge_provider or "unknown"
        model = run.judge_model or "unknown"
        return f"{provider}/{model}"
    return run.status or "unknown"


def _group_label(key: str, group_by: str, target_names: dict[int, str], eval_set_names: dict[int, str]) -> str:
    if group_by == "target":
        return target_names.get(int(key), f"Target #{key}") if key.isdigit() else "No target"
    if group_by == "eval_set":
        return eval_set_names.get(int(key), f"Eval Set #{key}") if key.isdigit() else "No eval set"
    return key


@router.get("/monitoring")
def get_monitoring(
    range_days: int = Query(7, ge=1, le=90),
    group_by: str = Query("target"),
    session=Depends(get_session),
):
    if group_by not in _GROUP_BY_VALUES:
        group_by = "target"

    now = datetime.now(timezone.utc)
    start_day = (now - timedelta(days=range_days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    end_time = now

    all_runs = session.query(Run).order_by(Run.started_at.asc(), Run.id.asc()).all()
    runs = [run for run in all_runs if (ts := _run_time(run)) is not None and start_day <= ts <= end_time]
    run_ids = [run.id for run in runs]
    case_rows = session.query(RunCase).filter(RunCase.run_id.in_(run_ids)).all() if run_ids else []
    cases_by_run: dict[int, list[RunCase]] = {}
    for case in case_rows:
        cases_by_run.setdefault(case.run_id, []).append(case)

    buckets: dict[str, list[Run]] = {
        (start_day + timedelta(days=offset)).date().isoformat(): []
        for offset in range(range_days)
    }
    for run in runs:
        ts = _run_time(run)
        if ts is not None:
            buckets.setdefault(ts.date().isoformat(), []).append(run)

    series = []
    for bucket, bucket_runs in buckets.items():
        point = _metrics(bucket_runs, cases_by_run)
        point["bucket"] = bucket
        series.append(point)

    target_ids = {run.target_config_id for run in runs if run.target_config_id is not None}
    eval_set_ids = {run.eval_set_id for run in runs if run.eval_set_id is not None}
    target_names = {
        row.id: row.name
        for row in session.query(TargetConfigRow).filter(TargetConfigRow.id.in_(target_ids)).all()
    } if target_ids else {}
    eval_set_names = {
        row.id: row.name
        for row in session.query(EvalSet).filter(EvalSet.id.in_(eval_set_ids)).all()
    } if eval_set_ids else {}

    grouped_runs: dict[str, list[Run]] = {}
    for run in runs:
        grouped_runs.setdefault(_group_key(run, group_by), []).append(run)

    groups = []
    for key, group_runs in sorted(grouped_runs.items()):
        metrics = _metrics(group_runs, cases_by_run)
        groups.append({
            "key": key,
            "label": _group_label(key, group_by, target_names, eval_set_names),
            "run_count": metrics["run_count"],
            "case_count": metrics["case_count"],
            "error_rate": metrics["error_rate"],
            "avg_pass_rate": metrics["avg_pass_rate"],
            "latency_p95_ms": metrics["latency_p95_ms"],
            "target_tokens_total": metrics["target_tokens_total"],
            "llm_call_count": metrics["llm_call_count"],
            "tools_called_total": metrics["tools_called_total"],
        })

    return {
        "range_days": range_days,
        "group_by": group_by,
        "summary": _metrics(runs, cases_by_run),
        "series": series,
        "groups": groups,
    }
