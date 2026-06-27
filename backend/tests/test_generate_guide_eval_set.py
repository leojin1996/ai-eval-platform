from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path


SCRIPT = Path(__file__).parents[1] / "scripts" / "generate_guide_eval_set.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("generate_guide_eval_set", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_generate_guide_eval_set_has_best_answers_and_sources(tmp_path):
    root = tmp_path / "ecosa-ai"
    guide_dir = root / "data" / "guides"
    guide_dir.mkdir(parents=True)
    (guide_dir / "Unboxing & Setup Instructions.pdf").write_bytes(b"%PDF-1.4\n")
    (guide_dir / "Product Care Instructions and Cleaning Guidelines.docx").write_bytes(b"docx")

    module = _load_module()
    summary = module.generate_guide_eval_set(root, tmp_path / "out")

    assert summary["eval_case_count"] == 20
    assert summary["allocation"]["Unboxing & Setup Instructions.pdf"] == 14
    assert summary["allocation"]["Product Care Instructions and Cleaning Guidelines.docx"] == 6

    rows = list(csv.DictReader((tmp_path / "out" / "ecosa_guides_eval_set.csv").open()))
    assert len(rows) == 20
    assert all(row["question"] for row in rows)
    assert all(row["golden_answer"].startswith("Best answer: ") for row in rows)
    assert all("Answer source:" in row["golden_answer"] for row in rows)
    assert all(row["source_document"] for row in rows)
    assert all(row["source_section"] for row in rows)
    assert all(row["source_paragraph"] for row in rows)
