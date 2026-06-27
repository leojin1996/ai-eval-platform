from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path

from openpyxl import Workbook


SCRIPT = Path(__file__).parents[1] / "scripts" / "generate_ecosa_eval_sets.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("generate_ecosa_eval_sets", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _write_faq(path: Path):
    wb = Workbook()
    ws = wb.active
    ws.append(["Question", "Answer"])
    ws.append(["How thick is the Plush Topper?", "The Plush Topper is 5cm thick and has a 5-year warranty."])
    ws.append(["How long is the sleep trial?", "Most eligible mattresses include a 100 nights trial."])
    ws.append(["Is there a 100-night trial on the topper?", "The topper does not include the trial, but it has a 5-year warranty."])
    wb.save(path)


def test_generate_eval_sets_builds_grounded_csvs(tmp_path):
    root = tmp_path / "ecosa-ai"
    cases_dir = root / "tests" / "cases"
    data_dir = root / "data"
    cases_dir.mkdir(parents=True)
    data_dir.mkdir(parents=True)
    _write_faq(data_dir / "All_Official_FAQs.xlsx")

    cases = [
        {
            "id": "PROD-01",
            "q": "How thick is the Plush Topper?",
            "domain": "product",
            "action": "information",
            "escalate": False,
            "type": "A",
            "must_contain": ["5cm"],
            "must_not_contain": [],
            "source": "FAQ#1",
            "notes": "grounded product fact",
        },
        {
            "id": "ACC-01",
            "q": "I can't log in to my account.",
            "domain": "account",
            "action": "information",
            "escalate": False,
            "type": "B",
            "must_contain": [],
            "must_not_contain": ["i've logged you in"],
            "behavior": "Walk through login troubleshooting; do not claim account access was fixed.",
            "source": "tools.py AccountTool placeholder",
            "notes": "",
        },
        {
            "id": "CMP-03",
            "q": ["How long is the sleep trial?", "And does it apply to the topper?"],
            "domain": "returns_refunds->product",
            "action": "information",
            "escalate": False,
            "type": "A",
            "expect": [
                {"turn": 1, "must_contain": ["100 nights"]},
                {"turn": 2, "must_contain": ["5-year warranty"]},
            ],
            "source": "FAQ#2,#3",
            "notes": "multi-turn evidence should use expected terms",
        },
    ]
    (cases_dir / "product.json").write_text(json.dumps([cases[0]]))
    (cases_dir / "account.json").write_text(json.dumps([cases[1]]))
    (cases_dir / "compound.json").write_text(json.dumps([cases[2]]))

    out_dir = tmp_path / "out"
    module = _load_module()
    summary = module.generate_eval_sets(root, out_dir)

    assert summary["total_cases"] == 3
    assert summary["files"]["ecosa_all_supported.csv"] == 3
    assert summary["files"]["ecosa_static_factual_core.csv"] == 1
    assert summary["files"]["ecosa_behavior_handoff.csv"] == 1
    assert summary["files"]["ecosa_multiturn_pending.csv"] == 1

    rows = list(csv.DictReader((out_dir / "ecosa_all_supported.csv").open()))
    by_id = {row["case_id"]: row for row in rows}
    assert by_id["PROD-01"]["external_id"] == "PROD-01"
    assert "The Plush Topper is 5cm thick" in by_id["PROD-01"]["golden_answer"]
    assert by_id["PROD-01"]["evidence_status"] == "grounded"
    assert by_id["ACC-01"]["evidence_status"] == "behavior_contract"
    assert "Must not claim" in by_id["ACC-01"]["golden_answer"]
    assert "100 nights" in by_id["CMP-03"]["golden_answer"]
    assert "5-year warranty" in by_id["CMP-03"]["golden_answer"]
