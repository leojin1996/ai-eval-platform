import csv
import pytest
from openpyxl import Workbook
from app.ingest.eval_set_parser import parse_eval_set


def _write_csv(path, rows, header):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def test_parse_csv_minimal(tmp_path):
    p = tmp_path / "e.csv"
    _write_csv(p, [["What is your return policy?", "", "", ""]],
               ["question", "golden_answer", "region", "dimensions"])
    cases = parse_eval_set(p)
    assert len(cases) == 1
    assert cases[0].last_user_message == "What is your return policy?"
    assert cases[0].golden_answer is None


def test_parse_csv_full_fields_and_metadata(tmp_path):
    p = tmp_path / "e.csv"
    _write_csv(
        p,
        [["Where is order 123?", "It shipped.", "correctness|relevance", "AU", "order", "vip,urgent"]],
        ["question", "golden_answer", "dimensions", "region", "domain", "tags"],
    )
    case = parse_eval_set(p)[0]
    assert case.golden_answer == "It shipped."
    assert case.dimensions == ["correctness", "relevance"]
    assert case.metadata["region"] == "AU"
    assert case.metadata["domain"] == "order"
    assert case.metadata["tags"] == ["vip", "urgent"]


def test_parse_csv_uses_external_id_when_present(tmp_path):
    p = tmp_path / "e.csv"
    _write_csv(p, [["CMP-03", "Follow-up question", "Expected answer"]], ["external_id", "question", "golden_answer"])

    case = parse_eval_set(p)[0]

    assert case.external_id == "CMP-03"
    assert "external_id" not in case.metadata


def test_parse_rejects_missing_question(tmp_path):
    p = tmp_path / "e.csv"
    _write_csv(p, [["", "x"]], ["question", "golden_answer"])
    with pytest.raises(ValueError):
        parse_eval_set(p)


def test_parse_xlsx(tmp_path):
    p = tmp_path / "e.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["question", "region"])
    ws.append(["Do you ship to NZ?", "NZ"])
    wb.save(p)
    cases = parse_eval_set(p)
    assert cases[0].last_user_message == "Do you ship to NZ?"
    assert cases[0].metadata["region"] == "NZ"
