from __future__ import annotations
import json
from pathlib import Path
from jinja2 import Environment, FileSystemLoader
from app.schemas import RunReport

_TEMPLATES = Path(__file__).parent / "templates"
_env = Environment(loader=FileSystemLoader(str(_TEMPLATES)), autoescape=True)


def _md_cell(text: str, *, max_len: int = 80) -> str:
    return (text or "").replace("\n", " ").replace("|", "\\|")[:max_len]


def _dim_failure_counts(report: RunReport) -> list[tuple[str, int]]:
    dim_failure: dict[str, int] = {}
    for c in report.cases:
        if c.judge and not c.judge.passed and c.judge.failure_record:
            for d in (c.judge.failure_record.get("failed_dimensions") or []):
                dim_failure[d] = dim_failure.get(d, 0) + 1
    return sorted(dim_failure.items(), key=lambda x: -x[1])


def to_json(report: RunReport, *, analysis_summary: dict | None = None,
            case_diagnosis: dict | None = None) -> str:
    payload = report.model_dump()
    if analysis_summary:
        payload["analysis_summary"] = analysis_summary
    if case_diagnosis:
        payload["case_diagnosis"] = case_diagnosis
    return json.dumps(payload, indent=2, ensure_ascii=False)


def to_markdown(report: RunReport, *, analysis_summary: dict | None = None,
                case_diagnosis: dict | None = None) -> str:
    s = report.summary
    analysis_summary = analysis_summary or {}
    case_diagnosis = case_diagnosis or {}
    lines = [
        f"# Eval Report: {report.target_name}",
        f"- Judge: `{report.judge_provider_model}` (prompt {report.judge_prompt_version})",
        f"- Pass rate: {round(s.get('pass_rate', 0) * 100, 1)}% "
        f"({s.get('passed', 0)}/{s.get('judged', 0)}), errors: {s.get('errors', 0)}",
        "- Note: single-turn run (one user message per case, no history).",
    ]

    dim_avg = s.get("dimension_avg") or {}
    if dim_avg:
        lines.extend(["", "## Dimension Performance", ""])
        for dim, avg in dim_avg.items():
            lines.append(f"- **{dim}**: {round(float(avg), 2)}/5")

    dim_failure_sorted = _dim_failure_counts(report)
    if dim_failure_sorted:
        lines.extend(["", "## Failure Analysis by Dimension", ""])
        for dim, count in dim_failure_sorted:
            lines.append(f"- **{dim}**: {count}")

    if analysis_summary:
        lines.extend(["", "## Root Cause Analysis (Analyzer)", ""])
        summary_text = analysis_summary.get("summary")
        if summary_text:
            lines.append(str(summary_text))
            lines.append("")
        fixes = analysis_summary.get("fixes") or []
        if fixes:
            lines.extend(["### Suggested Fixes", ""])
            for fix in fixes:
                if not isinstance(fix, dict):
                    continue
                title = fix.get("title") or fix.get("description") or "Fix"
                priority = fix.get("priority") or fix.get("severity") or ""
                ref = fix.get("ref") or fix.get("file") or ""
                prefix = f"[{priority}] " if priority else ""
                suffix = f" (`{ref}`)" if ref else ""
                lines.append(f"- {prefix}**{title}**{suffix}")
                desc = fix.get("description")
                if desc and desc != title:
                    lines.append(f"  - {desc}")
        analyzed = analysis_summary.get("analyzed")
        if analyzed is not None:
            lines.extend(["", f"_Cases analyzed: {analyzed}_"])

    lines.extend([
        "",
        "## All Cases",
        "",
        "| ID | Result | Score | Latency(ms) | Answer/Error |",
        "|----|--------|-------|-------------|--------------|",
    ])
    for c in report.cases:
        result = "PASS" if c.judge and c.judge.passed else ("ERROR" if c.error else "FAIL")
        score = c.judge.overall_score if c.judge else "-"
        snippet = _md_cell(c.error or c.answer or "")
        lines.append(f"| {c.external_id} | {result} | {score} | {c.latency_ms} | {snippet} |")

    failing = [c for c in report.cases if not (c.judge and c.judge.passed)]
    if failing:
        lines.extend(["", "## Failing Cases", ""])
        for c in failing:
            lines.append(f"### `{c.external_id}`")
            lines.append("")
            if c.judge:
                lines.append(f"- **Score**: {c.judge.overall_score}")
                if c.judge.rationale:
                    lines.append(f"- **Judge rationale**: {c.judge.rationale}")
                failed_dims = (c.judge.failure_record or {}).get("failed_dimensions") or []
                if failed_dims:
                    lines.append(f"- **Failed dimensions**: {', '.join(str(d) for d in failed_dims)}")
            if c.error:
                lines.append(f"- **Error**: {c.error}")
            elif c.answer:
                lines.append(f"- **Answer**: {c.answer}")

            diag = case_diagnosis.get(c.external_id)
            if isinstance(diag, dict):
                if diag.get("error"):
                    lines.append(f"- **Diagnosis error**: {diag['error']}")
                elif diag.get("root_cause"):
                    lines.append(f"- **Root cause**: {diag['root_cause']}")
                    if diag.get("suggested_fix"):
                        lines.append(f"- **Suggested fix**: {diag['suggested_fix']}")
                    if diag.get("confidence") is not None:
                        conf = round(float(diag["confidence"]) * 100)
                        lines.append(f"- **Confidence**: {conf}%")
                    evidence = diag.get("evidence") or []
                    if evidence:
                        lines.append("- **Evidence**:")
                        for ev in evidence:
                            if not isinstance(ev, dict):
                                continue
                            ref = ev.get("ref") or ""
                            note = ev.get("note") or ""
                            kind = ev.get("kind") or ""
                            lines.append(f"  - [{kind}] `{ref}`: {note}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def to_html(report: RunReport, *, analysis_summary: dict | None = None, case_diagnosis: dict | None = None) -> str:
    dim_failure_sorted = _dim_failure_counts(report)
    max_fail = max((v for _, v in dim_failure_sorted), default=1)

    return _env.get_template("report.html.j2").render(
        r=report,
        analysis_summary=analysis_summary or {},
        case_diagnosis=case_diagnosis or {},
        dim_failure_sorted=dim_failure_sorted,
        max_fail=max_fail,
    )
