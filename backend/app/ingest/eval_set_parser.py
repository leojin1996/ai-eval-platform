from __future__ import annotations
import csv
import json
from pathlib import Path
from typing import Any
from app.schemas import EvalCase, Turn

KNOWN = {"external_id", "question", "golden_answer", "dimensions", "prior_turns"}
LIST_META = {"tags"}


def _split_list(value: str) -> list[str]:
    parts = [p.strip() for chunk in value.split("|") for p in chunk.split(",")]
    return [p for p in parts if p]


def _row_to_case(row: dict[str, Any], idx: int) -> EvalCase:
    norm = {(k or "").strip().lower(): (v if v is not None else "") for k, v in row.items()}
    question = str(norm.get("question", "")).strip()
    if not question:
        raise ValueError(f"Row {idx}: missing required 'question'")
    golden = str(norm.get("golden_answer", "")).strip() or None
    dims_raw = str(norm.get("dimensions", "")).strip()
    dimensions = _split_list(dims_raw) or None
    # build turns: parse prior_turns if present
    turns: list[Turn] = []
    prior_raw = str(norm.get("prior_turns", "")).strip()
    if prior_raw:
        try:
            prior = json.loads(prior_raw)
            if isinstance(prior, list):
                for t in prior:
                    msg = str(t).strip()
                    if msg:
                        turns.append(Turn(role="user", content=msg))
        except (json.JSONDecodeError, TypeError):
            pass
    turns.append(Turn(role="user", content=question))

    metadata: dict[str, Any] = {}
    for key, val in norm.items():
        if key in KNOWN or key == "":
            continue
        sval = str(val).strip()
        if not sval:
            continue
        metadata[key] = _split_list(sval) if key in LIST_META else sval
    return EvalCase(
        external_id=str(norm.get("external_id", "")).strip() or str(idx),
        turns=turns,
        golden_answer=golden,
        dimensions=dimensions,
        metadata=metadata,
    )


def _read_csv(path: Path) -> list[dict[str, Any]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _read_xlsx(path: Path) -> list[dict[str, Any]]:
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    out = []
    for r in rows[1:]:
        if all(c is None or str(c).strip() == "" for c in r):
            continue
        out.append({header[i]: r[i] for i in range(min(len(header), len(r)))})
    return out


def parse_eval_set(path: str | Path) -> list[EvalCase]:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".csv":
        raw = _read_csv(path)
    elif ext in (".xlsx", ".xlsm"):
        raw = _read_xlsx(path)
    else:
        raise ValueError(f"Unsupported eval set format: {ext}")
    return [_row_to_case(row, i + 1) for i, row in enumerate(raw)]
