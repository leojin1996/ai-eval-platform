from app.schemas import RunReport, CaseResult, JudgeResult, DimensionScore
from app.report.export import to_json, to_markdown, to_html

REPORT = RunReport(
    run_id=1, target_name="my-app", judge_provider_model="openai/gpt-4o",
    judge_prompt_version="v1", total=2,
    summary={"pass_rate": 0.5, "passed": 1, "judged": 2, "errors": 0,
             "dimension_avg": {"relevance": 4.0}, "latency_p95_ms": 120},
    cases=[
        CaseResult(external_id="1", answer="ok", latency_ms=100,
                   judge=JudgeResult(scores=[DimensionScore(dimension="relevance", score=5, rationale="")],
                                     overall_score=5.0, passed=True)),
        CaseResult(external_id="2", answer="bad", latency_ms=140,
                   judge=JudgeResult(scores=[DimensionScore(dimension="relevance", score=2, rationale="")],
                                     overall_score=2.0, passed=False)),
    ],
)


def test_to_json_roundtrips():
    import json
    data = json.loads(to_json(REPORT))
    assert data["summary"]["pass_rate"] == 0.5


def test_to_markdown_has_summary_and_rows():
    md = to_markdown(REPORT)
    assert "pass_rate" in md or "Pass rate" in md
    assert "openai/gpt-4o" in md
    assert md.count("\n") > 3


def test_to_html_includes_key_facts_and_single_turn_banner():
    html = to_html(REPORT)
    assert "openai/gpt-4o" in html
    assert "50" in html  # 50% pass rate rendered
    assert "single-turn" in html.lower()


def test_to_html_escapes_script_injection():
    from app.schemas import CaseResult
    xss_report = RunReport(
        run_id=99, target_name="xss-test", judge_provider_model="openai/gpt-4o",
        judge_prompt_version="v1", total=1,
        summary={"pass_rate": 1.0, "passed": 1, "judged": 1, "errors": 0,
                 "dimension_avg": {}, "latency_p95_ms": 50},
        cases=[
            CaseResult(external_id="x1", answer="<script>alert(1)</script>", latency_ms=50),
        ],
    )
    html = to_html(xss_report)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
