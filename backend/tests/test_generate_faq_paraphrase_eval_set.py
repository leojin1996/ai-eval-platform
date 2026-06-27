from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

from openpyxl import Workbook


SCRIPT = Path(__file__).parents[1] / "scripts" / "generate_faq_paraphrase_eval_set.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("generate_faq_paraphrase_eval_set", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _write_workbook(path: Path, rows: list[tuple[str, str]]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Question", "Answer"])
    for question, answer in rows:
        ws.append([question, answer])
    wb.save(path)


def test_generate_faq_paraphrases_marks_answer_source(tmp_path):
    root = tmp_path / "ecosa-ai"
    data = root / "data"
    data.mkdir(parents=True)
    _write_workbook(data / "FAQ.xlsx", [("How do I clean the mattress?", "Spot clean it with lukewarm water.")])
    _write_workbook(data / "All_Official_FAQs.xlsx", [("Can I return the topper?", "The topper cannot be returned once opened.")])

    module = _load_module()
    summary = module.generate_faq_paraphrase_eval_set(root, tmp_path / "out")

    assert summary["source_faq_count"] == 2
    assert summary["eval_case_count"] == 6

    rows = list(csv.DictReader((tmp_path / "out" / "ecosa_faq_paraphrases.csv").open()))
    assert len(rows) == 6
    assert rows[0]["external_id"] == "FAQ-0001-P1"
    assert rows[0]["source_reference"] == "FAQ.xlsx#Sheet1!A2:B2"
    assert rows[0]["source_row"] == "2"
    assert "Answer source: FAQ.xlsx#Sheet1!A2:B2" in rows[0]["golden_answer"]
    assert rows[3]["external_id"] == "OFFICIAL-0001-P1"
    assert rows[3]["source_reference"] == "All_Official_FAQs.xlsx#Sheet1!A2:B2"
