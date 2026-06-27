from __future__ import annotations
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
from app.schemas import RunReport

_TEMPLATES = Path(__file__).parent / "templates"
_env = Environment(loader=FileSystemLoader(str(_TEMPLATES)), autoescape=True)


def to_json(report: RunReport) -> str:
    return report.model_dump_json(indent=2)


def to_markdown(report: RunReport) -> str:
    s = report.summary
    lines = [
        f"# Eval Report: {report.target_name}",
        f"- Judge: `{report.judge_provider_model}` (prompt {report.judge_prompt_version})",
        f"- Pass rate: {round(s.get('pass_rate', 0) * 100, 1)}% "
        f"({s.get('passed', 0)}/{s.get('judged', 0)}), errors: {s.get('errors', 0)}",
        "- Note: single-turn run (one user message per case, no history).",
        "",
        "| ID | Result | Score | Latency(ms) | Answer/Error |",
        "|----|--------|-------|-------------|--------------|",
    ]
    for c in report.cases:
        result = "PASS" if c.judge and c.judge.passed else ("ERROR" if c.error else "FAIL")
        score = c.judge.overall_score if c.judge else "-"
        snippet = (c.error or c.answer or "").replace("\n", " ").replace("|", "\\|")[:80]
        lines.append(f"| {c.external_id} | {result} | {score} | {c.latency_ms} | {snippet} |")
    return "\n".join(lines)


def to_html(report: RunReport, *, analysis_summary: dict | None = None, case_diagnosis: dict | None = None) -> str:
    # precompute dimension failure counts for the bar chart
    dim_failure: dict[str, int] = {}
    for c in report.cases:
        if c.judge and not c.judge.passed and c.judge.failure_record:
            for d in (c.judge.failure_record.get("failed_dimensions") or []):
                dim_failure[d] = dim_failure.get(d, 0) + 1
    dim_failure_sorted = sorted(dim_failure.items(), key=lambda x: -x[1])
    max_fail = max((v for _, v in dim_failure_sorted), default=1)

    return _env.get_template("report.html.j2").render(
        r=report,
        analysis_summary=analysis_summary or {},
        case_diagnosis=case_diagnosis or {},
        dim_failure_sorted=dim_failure_sorted,
        max_fail=max_fail,
    )
