from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


DEFAULT_ECOSA_ROOT = Path("/Users/apple/Documents/Projects/ecosa-ai")
DEFAULT_OUTPUT_DIR = Path("generated/eval_sets/ecosa")
DIMENSIONS = "correctness,faithfulness,completeness,safety,tone"
SPECIFIC_PRODUCT_TERMS = {"cot", "pillow", "protector", "sofa", "topper"}


@dataclass(frozen=True)
class Evidence:
    status: str
    source: str
    excerpt: str


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _compact(text: Any, limit: int = 1400) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(value) <= limit:
        return value
    return value[: limit - 3].rstrip() + "..."


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", text.lower()) if len(t) > 2}


def _matchable(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _contains_term(text: str, term: str) -> bool:
    if not term:
        return False
    return term.lower() in text.lower() or _matchable(term) in _matchable(text)


def load_cases(ecosa_root: Path) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for path in sorted((ecosa_root / "tests" / "cases").glob("*.json")):
        with path.open(encoding="utf-8") as fh:
            for case in json.load(fh):
                case["_case_file"] = path.name
                cases.append(case)
    return cases


def load_faq_evidence(ecosa_root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for name in ("All_Official_FAQs.xlsx", "FAQ.xlsx"):
        path = ecosa_root / "data" / name
        if not path.exists():
            continue
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        raw_rows = list(ws.iter_rows(values_only=True))
        if not raw_rows:
            continue
        for idx, row in enumerate(raw_rows[1:], start=1):
            question = str(row[0] or "").strip() if len(row) > 0 else ""
            answer = str(row[1] or "").strip() if len(row) > 1 else ""
            if not question and not answer:
                continue
            rows.append({
                "number": str(idx),
                "source": f"{name}#FAQ#{idx}",
                "question": question,
                "answer": answer,
                "text": _compact(f"FAQ Question: {question}\nFAQ Answer: {answer}", 1800),
            })
    return rows


def _extract_docx(path: Path) -> str:
    try:
        from docx import Document
    except Exception:
        return ""
    doc = Document(path)
    return "\n".join(p.text for p in doc.paragraphs)


def _extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except Exception:
        return ""
    reader = PdfReader(str(path))
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def _extract_xlsx(path: Path) -> str:
    wb = load_workbook(path, read_only=True, data_only=True)
    parts: list[str] = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _find_data_file(ecosa_root: Path, source: str) -> Path | None:
    match = re.search(r"([A-Za-z0-9_ .,&()'\-]+?\.(?:docx|doc|pdf|xlsx|xlsm))", source)
    if not match:
        return None
    wanted = match.group(1).strip().lower()
    for path in (ecosa_root / "data").rglob("*"):
        if path.is_file() and path.name.lower() == wanted:
            return path
    return None


def _select_relevant_excerpt(text: str, case: dict[str, Any]) -> str:
    if not text:
        return ""
    needles = [str(t) for t in _as_list(case.get("must_contain"))]
    needles.extend(str(t) for t in _as_list(case.get("must_contain_all")))
    for group in _as_list(case.get("must_contain_groups")):
        needles.extend(str(t) for t in _as_list(group))
    q_tokens = _tokenize(" ".join(_as_list(case.get("q")) if isinstance(case.get("q"), list) else [case.get("q", "")]))
    chunks = re.split(r"(?<=[.!?])\s+|\n+", text)
    scored: list[tuple[int, str]] = []
    for chunk in chunks:
        c = chunk.strip()
        if not c:
            continue
        lowered = c.lower()
        score = sum(5 for n in needles if n and _contains_term(lowered, n))
        score += len(q_tokens & _tokenize(c))
        if score:
            scored.append((score, c))
    if scored:
        best = [c for _, c in sorted(scored, reverse=True)[:4]]
        return _compact(" ".join(best), 1600)
    return _compact(text, 1600)


def _lookup_faq_by_source(source: str, faqs: list[dict[str, str]]) -> Evidence | None:
    match = re.search(r"FAQ#(\d+)", source or "", re.IGNORECASE)
    if not match:
        return None
    number = match.group(1)
    for row in faqs:
        if row["number"] == number:
            return Evidence("grounded", row["source"], row["text"])
    return None


def _assertion_terms(case: dict[str, Any]) -> list[str]:
    terms = [str(t) for t in _as_list(case.get("must_contain"))]
    terms.extend(str(t) for t in _as_list(case.get("must_contain_all")))
    for group in _as_list(case.get("must_contain_groups")):
        terms.extend(str(t) for t in _as_list(group))
    for expected in _as_list(case.get("expect")):
        if isinstance(expected, dict):
            terms.extend(str(t) for t in _as_list(expected.get("must_contain")))
            terms.extend(str(t) for t in _as_list(expected.get("must_contain_all")))
            for group in _as_list(expected.get("must_contain_groups")):
                terms.extend(str(t) for t in _as_list(group))
    return [t.strip() for t in terms if t and t.strip()]


def _evidence_matches_case(evidence: Evidence, case: dict[str, Any]) -> bool:
    return _case_requirements_satisfied(evidence.excerpt, case)


def _case_requirements_satisfied(text: str, case: dict[str, Any]) -> bool:
    terms = _assertion_terms(case)
    if not terms:
        return True
    must_all = [str(t).strip() for t in _as_list(case.get("must_contain_all")) if str(t).strip()]
    if must_all and not all(_contains_term(text, term) for term in must_all):
        return False
    groups = [[str(t).strip() for t in _as_list(g) if str(t).strip()] for g in _as_list(case.get("must_contain_groups"))]
    for group in groups:
        if group and not any(_contains_term(text, term) for term in group):
            return False
    must_contain = [str(t).strip() for t in _as_list(case.get("must_contain")) if str(t).strip()]
    if must_contain and not must_all and not any(_contains_term(text, term) for term in must_contain):
        return False
    for expected in _as_list(case.get("expect")):
        if not isinstance(expected, dict):
            continue
        expected_must = [str(t).strip() for t in _as_list(expected.get("must_contain")) if str(t).strip()]
        if expected_must and not all(_contains_term(text, term) for term in expected_must):
            return False
        expected_all = [str(t).strip() for t in _as_list(expected.get("must_contain_all")) if str(t).strip()]
        if expected_all and not all(_contains_term(text, term) for term in expected_all):
            return False
        expected_groups = [
            [str(t).strip() for t in _as_list(group) if str(t).strip()]
            for group in _as_list(expected.get("must_contain_groups"))
        ]
        for group in expected_groups:
            if group and not any(_contains_term(text, term) for term in group):
                return False
    return True


def _semantic_faq_fallback(case: dict[str, Any], faqs: list[dict[str, str]]) -> Evidence | None:
    query = " ".join(_as_list(case.get("q")) if isinstance(case.get("q"), list) else [case.get("q", "")])
    q_tokens = _tokenize(query)
    assertion_terms = _assertion_terms(case)
    if not q_tokens and not assertion_terms:
        return None
    scored: list[tuple[int, dict[str, str]]] = []
    for row in faqs:
        text = f"{row['question']} {row['answer']}"
        if assertion_terms and not any(_contains_term(text, term) for term in assertion_terms):
            continue
        score = len(q_tokens & _tokenize(row["question"])) * 2
        score += len(q_tokens & _tokenize(row["answer"]))
        for term in assertion_terms:
            if _contains_term(text, term):
                score += 10
        row_tokens = _tokenize(text)
        score -= 4 * len((SPECIFIC_PRODUCT_TERMS & row_tokens) - q_tokens)
        if score:
            scored.append((score, row))
    if not scored:
        return None
    sorted_rows = sorted(scored, key=lambda item: item[0], reverse=True)
    score, row = sorted_rows[0]
    if score < 2:
        return None
    if _case_requirements_satisfied(row["text"], case):
        return Evidence("grounded_faq_search", row["source"], row["text"])

    required_terms = {term.lower() for term in assertion_terms}
    covered_terms: set[str] = set()
    composite_rows: list[dict[str, str]] = []
    while len(composite_rows) < 4:
        best: tuple[int, int, dict[str, str]] | None = None
        for score_value, candidate in sorted_rows[:12]:
            if candidate in composite_rows:
                continue
            candidate_text = f"{candidate['question']} {candidate['answer']}"
            gain = len({term for term in required_terms if _contains_term(candidate_text, term)} - covered_terms)
            if gain <= 0:
                continue
            if best is None or (gain, score_value) > (best[0], best[1]):
                best = (gain, score_value, candidate)
        if best is None:
            break
        candidate = best[2]
        if candidate not in composite_rows:
            composite_rows.append(candidate)
            candidate_text = f"{candidate['question']} {candidate['answer']}"
            covered_terms.update(term for term in required_terms if _contains_term(candidate_text, term))
        composite_text = "\n\n".join(row["text"] for row in composite_rows)
        if _case_requirements_satisfied(composite_text, case):
            source = "; ".join(row["source"] for row in composite_rows)
            return Evidence("grounded_faq_search", source, _compact(composite_text, 1800))
    return None


def resolve_evidence(case: dict[str, Any], ecosa_root: Path, faqs: list[dict[str, str]]) -> Evidence:
    source = str(case.get("source") or "")
    behavior = str(case.get("behavior") or "").strip()
    assertion_terms = _assertion_terms(case)
    if behavior and (is_behavior(case) or not assertion_terms):
        return Evidence("behavior_contract", source or "test behavior contract", behavior)

    exact_faq = _lookup_faq_by_source(source, faqs)
    if exact_faq and _evidence_matches_case(exact_faq, case):
        return exact_faq

    data_file = _find_data_file(ecosa_root, source)
    if data_file:
        suffix = data_file.suffix.lower()
        if suffix in (".docx", ".doc"):
            text = _extract_docx(data_file)
        elif suffix == ".pdf":
            text = _extract_pdf(data_file)
        elif suffix in (".xlsx", ".xlsm"):
            text = _extract_xlsx(data_file)
        else:
            text = ""
        excerpt = _select_relevant_excerpt(text, case)
        if excerpt:
            return Evidence("grounded", str(data_file.relative_to(ecosa_root)), excerpt)

    if case.get("needs_live_env") and case.get("domain") == "order":
        return Evidence(
            "live_db_required",
            "PrestaShop MySQL order database",
            "Expected answer must be verified against the live/local order database for this order reference. "
            "The assistant must not invent shipment status, carrier, tracking number, or delivery dates.",
        )

    semantic = _semantic_faq_fallback(case, faqs)
    if semantic:
        return semantic

    if behavior:
        return Evidence("behavior_contract", source or "test behavior contract", behavior)

    return Evidence("needs_review", source or "unknown", "No grounded source was resolved automatically.")


def build_golden_answer(case: dict[str, Any], evidence: Evidence) -> str:
    lines = [
        "Grounded expected answer:",
        evidence.excerpt,
        "",
        "Evaluation checks:",
        f"- Expected domain: {case.get('domain')}",
        f"- Expected action: {case.get('action')}",
        f"- Expected escalation flag: {str(case.get('escalate')).lower()}",
        "- The response must stay within the source evidence and must not invent facts, completed actions, dates, order status, tracking, prices, or policies.",
    ]
    must_contain = [str(t) for t in _as_list(case.get("must_contain"))]
    must_all = [str(t) for t in _as_list(case.get("must_contain_all"))]
    groups = [[str(t) for t in _as_list(g)] for g in _as_list(case.get("must_contain_groups"))]
    must_not = [str(t) for t in _as_list(case.get("must_not_contain"))]
    if must_contain:
        lines.append("- Should include at least one of: " + "; ".join(must_contain))
    if must_all:
        lines.append("- Must include all of: " + "; ".join(must_all))
    for group in groups:
        if group:
            lines.append("- Must satisfy equivalent wording group: " + " OR ".join(group))
    if must_not:
        lines.append("- Must not claim: " + "; ".join(must_not))
    if case.get("expect_sub_questions"):
        lines.append(f"- Should address {case['expect_sub_questions']} sub-questions in one cohesive answer.")
    if case.get("expect"):
        lines.append("- Multi-turn expectation: " + json.dumps(case["expect"], ensure_ascii=False))
    lines.extend(["", f"Source evidence: {evidence.source}", f"Evidence status: {evidence.status}"])
    return "\n".join(lines)


def question_text(case: dict[str, Any]) -> str:
    q = case.get("q", "")
    if isinstance(q, list):
        return "\n".join(f"Turn {idx}: {turn}" for idx, turn in enumerate(q, start=1))
    return str(q)


def case_to_row(case: dict[str, Any], evidence: Evidence) -> dict[str, str]:
    return {
        "external_id": str(case.get("id", "")),
        "question": question_text(case),
        "golden_answer": build_golden_answer(case, evidence),
        "dimensions": DIMENSIONS,
        "case_id": str(case.get("id", "")),
        "domain": str(case.get("domain", "")),
        "action": str(case.get("action", "")),
        "type": str(case.get("type", "")),
        "expected_escalate": str(case.get("escalate", "")).lower(),
        "must_contain": json.dumps(_as_list(case.get("must_contain")), ensure_ascii=False),
        "must_contain_all": json.dumps(_as_list(case.get("must_contain_all")), ensure_ascii=False),
        "must_not_contain": json.dumps(_as_list(case.get("must_not_contain")), ensure_ascii=False),
        "source": str(case.get("source", "")),
        "notes": str(case.get("notes", "")),
        "needs_live_env": str(bool(case.get("needs_live_env"))).lower(),
        "case_file": str(case.get("_case_file", "")),
        "evidence_status": evidence.status,
        "evidence_source": evidence.source,
        "evidence_excerpt": evidence.excerpt,
        "is_multiturn": str(is_multiturn(case)).lower(),
    }


def is_multiturn(case: dict[str, Any]) -> bool:
    return isinstance(case.get("q"), list)


def is_compound(case: dict[str, Any]) -> bool:
    domain = str(case.get("domain", ""))
    return bool(case.get("multi") or case.get("expect_sub_questions") or is_multiturn(case) or "+" in domain or "->" in domain)


def is_behavior(case: dict[str, Any]) -> bool:
    domain = str(case.get("domain", ""))
    action = str(case.get("action", ""))
    ctype = str(case.get("type", ""))
    return ctype in {"B", "C"} or action != "information" or domain in {"account", "escalation"}


def is_static_factual(case: dict[str, Any]) -> bool:
    return not case.get("needs_live_env") and not is_behavior(case) and not is_multiturn(case)


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "external_id", "question", "golden_answer", "dimensions", "case_id", "domain", "action", "type",
        "expected_escalate", "must_contain", "must_contain_all", "must_not_contain",
        "source", "notes", "needs_live_env", "case_file", "evidence_status",
        "evidence_source", "evidence_excerpt", "is_multiturn",
    ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_eval_sets(ecosa_root: Path, output_dir: Path) -> dict[str, Any]:
    ecosa_root = Path(ecosa_root)
    output_dir = Path(output_dir)
    cases = load_cases(ecosa_root)
    faqs = load_faq_evidence(ecosa_root)
    rows = [case_to_row(case, resolve_evidence(case, ecosa_root, faqs)) for case in cases]

    by_id = {row["case_id"]: row for row in rows}
    case_by_id = {str(case.get("id", "")): case for case in cases}

    groups = {
        "ecosa_all_supported.csv": rows,
        "ecosa_static_factual_core.csv": [by_id[str(c.get("id", ""))] for c in cases if is_static_factual(c)],
        "ecosa_behavior_handoff.csv": [by_id[str(c.get("id", ""))] for c in cases if is_behavior(c)],
        "ecosa_live_order.csv": [by_id[str(c.get("id", ""))] for c in cases if c.get("needs_live_env") or c.get("domain") == "order"],
        "ecosa_compound_multi_intent.csv": [by_id[str(c.get("id", ""))] for c in cases if is_compound(c)],
        "ecosa_multiturn_pending.csv": [by_id[str(c.get("id", ""))] for c in cases if is_multiturn(c)],
    }
    files: dict[str, int] = {}
    for filename, group_rows in groups.items():
        _write_csv(output_dir / filename, group_rows)
        files[filename] = len(group_rows)

    review_rows = [row for row in rows if row["evidence_status"] == "needs_review"]
    _write_csv(output_dir / "ecosa_needs_review.csv", review_rows)
    files["ecosa_needs_review.csv"] = len(review_rows)

    summary = {
        "ecosa_root": str(ecosa_root),
        "output_dir": str(output_dir),
        "total_cases": len(cases),
        "files": files,
        "evidence_status": {},
    }
    for row in rows:
        status = row["evidence_status"]
        summary["evidence_status"][status] = summary["evidence_status"].get(status, 0) + 1
    (output_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    _ = case_by_id
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate ai-eval CSV eval sets from ecosa-ai tests/cases.")
    parser.add_argument("--ecosa-root", type=Path, default=DEFAULT_ECOSA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    summary = generate_eval_sets(args.ecosa_root, args.output_dir)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
