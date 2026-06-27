from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


DEFAULT_ECOSA_ROOT = Path("/Users/apple/Documents/Projects/ecosa-ai")
DEFAULT_OUTPUT_DIR = Path("generated/eval_sets/ecosa")
DEFAULT_OUTPUT_NAME = "ecosa_faq_paraphrases.csv"
DIMENSIONS = "correctness,faithfulness,completeness,tone"


def _compact(text: Any) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _lower_first(text: str) -> str:
    text = text.strip()
    if not text:
        return text
    if text.startswith(("I ", "I'm ", "I’m ", "I'd ", "I’d ", "I've ", "I’ve ")):
        return text
    return text[0].lower() + text[1:]


def _customerize(text: str) -> str:
    value = text.strip()
    value = re.sub(r"\bmy\b", "their", value, flags=re.IGNORECASE)
    value = re.sub(r"\bme\b", "them", value, flags=re.IGNORECASE)
    value = re.sub(r"\bI\b", "they", value)
    return _lower_first(value)


def _normalize_do_you_rest(text: str) -> str:
    value = _lower_first(text)
    if value.lower().startswith("delivery "):
        return "deliver " + value[9:]
    return value


def _third_person_rest(text: str) -> str:
    value = _normalize_do_you_rest(text)
    words = value.split(" ", 1)
    verb = words[0].lower() if words else ""
    rest = f" {words[1]}" if len(words) > 1 else ""
    irregular = {"have": "has", "do": "does", "go": "goes"}
    if verb in irregular:
        return irregular[verb] + rest
    if verb.endswith("y") and len(verb) > 1 and verb[-2] not in "aeiou":
        return verb[:-1] + "ies" + rest
    if verb.endswith(("s", "x", "z", "ch", "sh")):
        return verb + "es" + rest
    if verb:
        return verb + "s" + rest
    return value


def _dedupe_preserve_order(values: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for value in values:
        clean = _compact(value)
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


def paraphrase_question(question: str) -> list[str]:
    clean = _compact(question).rstrip(" ?")
    lower = clean.lower()
    variants: list[str] = []

    if lower.startswith("what if "):
        rest = _lower_first(clean[8:])
        variants.extend([
            f"What should I do if {rest}?",
            f"If {rest}, what are my options?",
            f"Can you help me understand what happens if {rest}?",
        ])
    elif lower.startswith("what should i do when "):
        rest = _lower_first(clean[22:])
        variants.extend([
            f"When {rest}, what should I do?",
            f"What do you recommend if {rest}?",
            f"Can you advise me on what to do when {rest}?",
        ])
    elif lower.startswith("what should i do if "):
        rest = _lower_first(clean[20:])
        variants.extend([
            f"If {rest}, what should I do?",
            f"What do you recommend when {rest}?",
            f"Can you help me understand what to do if {rest}?",
        ])
    elif lower.startswith("how do i "):
        rest = _lower_first(clean[9:])
        variants.extend([
            f"What is the best way to {rest}?",
            f"Can you walk me through how to {rest}?",
            f"How can I {rest}?",
        ])
    elif lower.startswith("how does "):
        rest = _lower_first(clean[9:])
        variants.extend([
            f"Can you explain how {rest}?",
            f"What should I know about how {rest}?",
            f"How exactly does {rest}?",
        ])
    elif lower.startswith("how long "):
        rest = _lower_first(clean[9:])
        variants.extend([
            f"Can you tell me how long {rest}?",
            f"I'd like to know how long {rest}.",
            f"What is the timeframe for {rest}?",
        ])
    elif lower.startswith("where can i "):
        rest = _lower_first(clean[12:])
        variants.extend([
            f"Where am I able to {rest}?",
            f"Can you tell me where I can {rest}?",
            f"What options do I have if I want to {rest}?",
        ])
    elif lower.startswith("when can i "):
        rest = _lower_first(clean[11:])
        variants.extend([
            f"When am I able to {rest}?",
            f"Can you tell me when I can {rest}?",
            f"What timing applies if I want to {rest}?",
        ])
    elif lower.startswith("can i "):
        rest = _lower_first(clean[6:])
        variants.extend([
            f"Am I able to {rest}?",
            f"Is it possible for me to {rest}?",
            f"Can customers {_customerize(clean[6:])}?",
        ])
    elif lower.startswith("can the "):
        original = question.rstrip()
        variants.extend([
            f"Could you tell me whether this is possible: {original}",
            f"I need to know if this can be arranged: {original}",
            f"Can you clarify this for me: {original}",
        ])
    elif lower.startswith("do you "):
        rest = _normalize_do_you_rest(clean[7:])
        third_person = _third_person_rest(clean[7:])
        variants.extend([
            f"Does Ecosa {rest}?",
            f"Can you tell me whether Ecosa {third_person}?",
            f"I'd like to know if Ecosa {third_person}.",
        ])
    elif lower.startswith("does "):
        rest = _lower_first(clean[5:])
        variants.extend([
            f"Can you confirm whether {rest}?",
            f"I'd like to know if {rest}.",
            f"Is it true that {rest}?",
        ])
    elif lower.startswith("is there "):
        rest = _lower_first(clean[9:])
        variants.extend([
            f"Can you tell me whether there is {rest}?",
            f"Do you have {rest}?",
            f"I'd like to know if there is {rest}.",
        ])
    elif lower.startswith("are there "):
        rest = _lower_first(clean[10:])
        variants.extend([
            f"Can you tell me whether there are {rest}?",
            f"Do you have {rest}?",
            f"I'd like to know if there are {rest}.",
        ])
    elif lower.startswith("if ") and ", will " in lower:
        condition, outcome = clean.split(",", 1)
        variants.extend([
            f"Will {_lower_first(outcome.strip()[5:])} if {_lower_first(condition[3:])}?",
            f"When {_lower_first(condition[3:])}, will {_lower_first(outcome.strip()[5:])}?",
            f"Can you tell me whether {_lower_first(outcome.strip()[5:])} if {_lower_first(condition[3:])}?",
        ])
    else:
        variants.extend([
            f"Could you help me with this question: {question.rstrip()}",
            f"I'd like to know the answer to: {question.rstrip()}",
            f"Can you explain this for me: {question.rstrip()}",
        ])

    variants = _dedupe_preserve_order(variants)
    while len(variants) < 3:
        variants.append(f"Can you answer this for me: {question.rstrip()} ({len(variants) + 1})")
    return variants[:3]


def _candidate_files(data_dir: Path) -> list[Path]:
    names = ["FAQ.xlsx", "All_Official_FAQ.xlsx", "All_Official_FAQs.xlsx"]
    return [data_dir / name for name in names if (data_dir / name).exists()]


def load_faq_rows(ecosa_root: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    data_dir = ecosa_root / "data"
    for path in _candidate_files(data_dir):
        if path.name.startswith(".~"):
            continue
        wb = load_workbook(path, read_only=True, data_only=True)
        for ws in wb.worksheets:
            for excel_row, row in enumerate(ws.iter_rows(values_only=True), start=1):
                if excel_row == 1:
                    continue
                question = _compact(row[0] if len(row) > 0 else "")
                answer = _compact(row[1] if len(row) > 1 else "")
                if not question or not answer:
                    continue
                source_reference = f"{path.name}#{ws.title}!A{excel_row}:B{excel_row}"
                rows.append({
                    "source_file": path.name,
                    "source_sheet": ws.title,
                    "source_row": str(excel_row),
                    "source_reference": source_reference,
                    "original_question": question,
                    "answer": answer,
                })
    return rows


def _source_prefix(source_file: str) -> str:
    name = source_file.lower()
    if name == "faq.xlsx":
        return "FAQ"
    return "OFFICIAL"


def build_eval_rows(faq_rows: list[dict[str, str]]) -> list[dict[str, str]]:
    eval_rows: list[dict[str, str]] = []
    counters: dict[str, int] = {}
    for faq in faq_rows:
        prefix = _source_prefix(faq["source_file"])
        counters[prefix] = counters.get(prefix, 0) + 1
        faq_index = counters[prefix]
        for idx, paraphrase in enumerate(paraphrase_question(faq["original_question"]), start=1):
            external_id = f"{prefix}-{faq_index:04d}-P{idx}"
            eval_rows.append({
                "external_id": external_id,
                "question": paraphrase,
                "golden_answer": (
                    f"{faq['answer']}\n\n"
                    f"Answer source: {faq['source_reference']}\n"
                    f"Original FAQ question: {faq['original_question']}"
                ),
                "dimensions": DIMENSIONS,
                "source_file": faq["source_file"],
                "source_sheet": faq["source_sheet"],
                "source_row": faq["source_row"],
                "source_reference": faq["source_reference"],
                "original_question": faq["original_question"],
                "paraphrase_index": str(idx),
            })
    return eval_rows


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "external_id", "question", "golden_answer", "dimensions", "source_file",
        "source_sheet", "source_row", "source_reference", "original_question",
        "paraphrase_index",
    ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_faq_paraphrase_eval_set(ecosa_root: Path, output_dir: Path, output_name: str = DEFAULT_OUTPUT_NAME) -> dict[str, Any]:
    faq_rows = load_faq_rows(ecosa_root)
    eval_rows = build_eval_rows(faq_rows)
    output_path = output_dir / output_name
    write_csv(output_path, eval_rows)

    by_file: dict[str, int] = {}
    for row in faq_rows:
        by_file[row["source_file"]] = by_file.get(row["source_file"], 0) + 1
    summary = {
        "ecosa_root": str(ecosa_root),
        "output_path": str(output_path),
        "source_faq_count": len(faq_rows),
        "eval_case_count": len(eval_rows),
        "paraphrases_per_faq": 3,
        "source_files": by_file,
    }
    (output_dir / f"{Path(output_name).stem}_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate ai-eval FAQ paraphrase CSV from ecosa-ai data FAQ workbooks.")
    parser.add_argument("--ecosa-root", type=Path, default=DEFAULT_ECOSA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--output-name", default=DEFAULT_OUTPUT_NAME)
    args = parser.parse_args()
    summary = generate_faq_paraphrase_eval_set(args.ecosa_root, args.output_dir, args.output_name)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
