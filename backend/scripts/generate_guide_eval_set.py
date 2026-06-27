from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


DEFAULT_ECOSA_ROOT = Path("/Users/apple/Documents/Projects/ecosa-ai")
DEFAULT_OUTPUT_DIR = Path("generated/eval_sets/ecosa")
DEFAULT_OUTPUT_NAME = "ecosa_guides_eval_set.csv"
DIMENSIONS = "correctness,faithfulness,completeness,safety,tone"
PDF_DOC = "Unboxing & Setup Instructions.pdf"
DOCX_DOC = "Product Care Instructions and Cleaning Guidelines.docx"


PDF_CASES = [
    {
        "id": "GUIDE-PDF-001",
        "question": "What should I do before opening an Ecosa mattress box, and what should I avoid using?",
        "best_answer": "Place the box in the room where the mattress will be used, make sure there is enough space to lay the mattress flat once unboxed, and open the top of the box carefully with scissors. Avoid sharp blades that could damage the mattress.",
        "section": "Mattress Assembly > The Great Unboxing",
        "page": "1",
        "paragraph": "Prepare the Area; Open the Box Carefully",
        "excerpt": "Place the box in the room where the mattress will be used; ensure enough space to lay the mattress flat; use scissors; avoid sharp blades.",
    },
    {
        "id": "GUIDE-PDF-002",
        "question": "How long should a boxed Ecosa mattress be left to inflate before initial use and full expansion?",
        "best_answer": "The mattress expands quickly in the first few minutes. It can usually be used after 2-4 hours, but it should be allowed 24-48 hours to fully inflate and reach its intended shape and firmness.",
        "section": "Mattress Assembly > How Long to Wait for the Mattress to Inflate",
        "page": "2",
        "paragraph": "Inflation timing bullets",
        "excerpt": "Initial use after 2-4 hours; full expansion up to 24-48 hours.",
    },
    {
        "id": "GUIDE-PDF-003",
        "question": "How do customers change an Ecosa Original mattress from medium to medium-firm or firm?",
        "best_answer": "The Ecosa Original comes set to Medium by default. To change firmness, unzip the cover to access the foam layers. Flip the top foam layer for Medium-Firm, or swap the bottom foam layer with the top layer for Firm.",
        "section": "Mattress Assembly > How to Change the Firmness Setting > Ecosa Mattress Original Edition",
        "page": "2",
        "paragraph": "Original Edition firmness bullets",
        "excerpt": "Comes set to Medium; unzip cover; Medium-Firm: flip top layer; Firm: swap bottom layer with top layer.",
    },
    {
        "id": "GUIDE-PDF-004",
        "question": "How is the TrueFirm mattress adjusted to Extra Firm, and does it require unzipping?",
        "best_answer": "The TrueFirm mattress comes in a Firm setting by default. To make it Extra Firm, simply flip the mattress over. It is a single-layer flip adjustment and does not require unzipping.",
        "section": "Mattress Assembly > TrueFirm Mattress",
        "page": "3",
        "paragraph": "TrueFirm Mattress bullets and tip",
        "excerpt": "Firm by default; achieve Extra Firm by flipping the mattress over; no unzipping required.",
    },
    {
        "id": "GUIDE-PDF-005",
        "question": "What are the AeroLux mattress firmness options and how is the pillow top used during setup?",
        "best_answer": "For AeroLux, zip the Pillow Top onto the mattress for a Medium-Plush cloud-like feel, or unzip and remove the Pillow Top for a Medium feel. Setup uses two boxes: one for the Pillow Top topper and one for the mattress. Let the mattress expand fully before attaching the Pillow Top.",
        "section": "Mattress Assembly > AeroLux Mattress",
        "page": "3",
        "paragraph": "Firmness Settings and Assembly Instructions",
        "excerpt": "Medium-Plush: zip Pillow Top; Medium: remove Pillow Top; unbox both items; allow mattress to expand fully before attaching Pillow Top.",
    },
    {
        "id": "GUIDE-PDF-006",
        "question": "What should support ask for if a mattress has not fully expanded after a week?",
        "best_answer": "If the mattress has not fully expanded after a week, support should request photos showing side measurements so the issue can be assessed for a warranty claim.",
        "section": "Mattress Assembly > FAQs",
        "page": "3",
        "paragraph": "FAQ: What if it doesn't fully expand after a week?",
        "excerpt": "Request photos showing side measurements to assess for a warranty claim.",
    },
    {
        "id": "GUIDE-PDF-007",
        "question": "Can customers adjust mattress firmness multiple times, and how can they identify the current setting?",
        "best_answer": "Yes. Mattress layers can be adjusted multiple times to suit comfort preferences. Customers can identify the current firmness setting by checking the firmness tag on the side of the foam layers.",
        "section": "Mattress Assembly > FAQs",
        "page": "4",
        "paragraph": "FAQ: adjust firmness multiple times; current firmness setting",
        "excerpt": "Layers can be adjusted multiple times; check the firmness tag on the side of the foam layers.",
    },
    {
        "id": "GUIDE-PDF-008",
        "question": "Before sharing sofa bed assembly instructions, what should support confirm?",
        "best_answer": "Support should always confirm the exact sofa bed or armchair model before sharing an assembly resource because assembly videos are model-specific and some armchairs and sofa beds have separate instructions.",
        "section": "Sofa Bed Assembly > Tips and FAQs",
        "page": "29-30",
        "paragraph": "Tips; FAQs 3-4",
        "excerpt": "Always confirm the exact model name; assembly videos are model-specific; some ranges have separate instructions for armchairs and sofa beds.",
    },
    {
        "id": "GUIDE-PDF-009",
        "question": "What should support do if a customer reports missing sofa bed parts during assembly?",
        "best_answer": "Ask the customer to provide clear photos of the issue and packaging, then escalate according to the standard missing parts or warranty procedure.",
        "section": "Sofa Bed Assembly > FAQs",
        "page": "30",
        "paragraph": "FAQ 5: missing parts during assembly",
        "excerpt": "Ask for clear photos of the issue and packaging; escalate according to missing parts or warranty procedures.",
    },
    {
        "id": "GUIDE-PDF-010",
        "question": "What should customers do before starting any bed base or bedhead assembly?",
        "best_answer": "They should unbox all components carefully, match all parts against the relevant assembly card, confirm quantities of bolts, washers, legs and panels, and assemble on a flat protected surface such as carpet or cardboard.",
        "section": "Bed Frame and Bed Head Assembly > Important Reminder Before You Start",
        "page": "30",
        "paragraph": "Customer Reminder bullets",
        "excerpt": "Unbox carefully; match parts against assembly card; confirm quantities; assemble on flat protected surface.",
    },
    {
        "id": "GUIDE-PDF-011",
        "question": "What is the compatibility note for Zen Bed Base V1 and V2 headboards?",
        "best_answer": "Zen Bed Base V1 is compatible with any wall-mounted or freestanding headboard, but the headboard must be placed against a wall and held by the weight of the bed base. Zen Bed Base V2 is compatible with wall-mounted or freestanding headboards, but Ecosa strongly recommends Transcend Bed Heads such as Cove, Drift or Sierra for the best fit and stability.",
        "section": "Bed Bases > Zen Bed Base notes",
        "page": "33-34",
        "paragraph": "Zen Bed Base V1 and V2 notes",
        "excerpt": "V1 compatible with wall-mounted or freestanding headboard; V2 recommends Transcend Bed Heads for optimal fit and stability.",
    },
    {
        "id": "GUIDE-PDF-012",
        "question": "What post-assembly checks should customers perform on a bed base or bed frame?",
        "best_answer": "Customers should gently shake the bed to confirm stability, re-check all bolts after 24-48 hours of use, and make sure the mattress sits evenly and flush on the base.",
        "section": "Bed Frame and Bed Head Assembly > Post-Assembly Checks",
        "page": "47",
        "paragraph": "Post-Assembly Checks bullets",
        "excerpt": "Shake bed for stability; re-check bolts after 24-48 hours; ensure mattress sits evenly and flush.",
    },
    {
        "id": "GUIDE-PDF-013",
        "question": "What should customers check if a bed feels unstable or squeaks after setup?",
        "best_answer": "For instability, check centre support and slat placement and ensure all bolts and legs are fully tightened. For squeaking or noise, check that all bolts are tight and the slats are seated correctly.",
        "section": "Bed Frame and Bed Head Assembly > Common Issues & Troubleshooting",
        "page": "47-48",
        "paragraph": "Bed feels unstable; Squeaking or noise after setup",
        "excerpt": "Check centre support and slat placement; tighten bolts and legs; check bolts and slats for squeaking.",
    },
    {
        "id": "GUIDE-PDF-014",
        "question": "Do Ecosa bedside tables need assembly, and what is special about Duet compartment panels?",
        "best_answer": "Ecosa bedside tables arrive fully assembled and usually require no setup or tools. For the Duet bedside table, the compartment panels are intentionally snug: insert Panel 1 first, then Panel 2. Using only one panel is not recommended because it may move around; both panels together provide better stability.",
        "section": "Bedside Table Assembly > Important Note; Duet Bedside Table; FAQs",
        "page": "48, 52-55",
        "paragraph": "Important Note; Adjusting the Compartments; FAQs",
        "excerpt": "Bedside tables come fully assembled; Duet panels are snug; insert Panel 1 then Panel 2; use both panels for stability.",
    },
]


DOCX_CASES = [
    {
        "id": "GUIDE-DOCX-001",
        "question": "How should a CoolComfort mattress be cleaned when it has stains or odours?",
        "best_answer": "Remove the washable cover and machine wash it cool at 30 degrees Celsius or less without bleach or fabric softener. Line dry in the shade or tumble dry on low. Vacuum the mattress foam, spot clean the foam with a damp cloth and mild soap, rinse with a clean damp cloth, gently squeeze out water, work from the outside of the stain toward the centre, use a 3/4 cup water and 1/4 cup vinegar spray for urine or sweat odour, and let the foam air dry.",
        "section": "Mattresses > Caring for your CoolComfort Mattress > How to clean your mattress WITH stains/odours",
        "paragraph": "DOCX paragraphs 16-23",
        "excerpt": "Wash cover at 30C or less; no bleach/fabric softener; vacuum; spot clean with mild soap; vinegar spray for odour; air dry.",
    },
    {
        "id": "GUIDE-DOCX-002",
        "question": "What are the key safe-sleep rules for using an Ecosa Cot Mattress?",
        "best_answer": "Use a firm, flat, correctly fitted mattress in a cot that meets the mandatory Australian standard. Place baby on their back to sleep, keep the face and head uncovered, keep baby smoke-free, use a safe sleeping environment day and night, sleep baby in a safe cot in the parents' room for the first 6-12 months, and breastfeed baby where possible. Do not add extra layers, folded blankets, bumpers, pillows, toys, lambswool or bulky bedding, and do not tilt or elevate the mattress.",
        "section": "Mattresses > Caring for your Cot Mattress > Safe sleeping and your Ecosa Cot Mattress",
        "paragraph": "DOCX paragraphs 97-118",
        "excerpt": "Red Nose safe sleep steps; firm flat mattress; no extra layers; do not tilt or elevate; no bumpers, pillows, toys or bulky bedding.",
    },
    {
        "id": "GUIDE-DOCX-003",
        "question": "How should customers clean and protect the Rise Bed Frame or Zen Bed Base wood finish?",
        "best_answer": "The wood has a water-resistant varnished coating. Customers should not submerge it in water or keep it damp or wet for long periods. To clean it, wipe with a damp cloth and avoid harsh or abrasive cleaners. Keep it away from direct dry heat, moisture, heating ducts, radiators and electric or gas heaters. To maintain warranty, they should not alter the frame or base by sanding, varnishing, cutting or reshaping parts.",
        "section": "Bed Frame & Bed Base > Caring for your Rise Bed Frame / Zen Bed Base",
        "paragraph": "DOCX paragraphs 122-140",
        "excerpt": "Water-resistant varnish; do not submerge or keep damp; wipe with damp cloth; avoid harsh cleaners and heat; do not alter to maintain warranty.",
    },
    {
        "id": "GUIDE-DOCX-004",
        "question": "How should silk pillowcases and bamboo sheets be washed and dried?",
        "best_answer": "Silk pillowcases should be washed in cold water in a laundry bag on a gentle cycle with silk-friendly chlorine-free detergent; do not soak at high temperature, bleach, use disinfectants, tumble dry or dry clean. Flat dry them in shade and iron on low on the reverse side while damp. Bamboo sheets should be washed before use at 30 degrees Celsius on a gentle cycle, preferably in a laundry bag, with mild chlorine-free detergent; do not soak at high temperature, bleach or use disinfectants. Line dry bamboo sheets in shade or tumble dry on low heat, iron on low, do not dry clean, and store them in a cool dry area, preferably in a breathable bag.",
        "section": "Bedding > Caring for your Silk Pillowcase / Caring for your Bamboo Bedding",
        "paragraph": "DOCX paragraphs 238-273",
        "excerpt": "Silk: cold gentle wash in laundry bag, flat dry in shade. Bamboo: wash at 30C gentle cycle, line dry in shade or tumble dry low, store cool and dry.",
    },
    {
        "id": "GUIDE-DOCX-005",
        "question": "What is the recommended way to clean an Ecosa pillow surface and handle tougher stains?",
        "best_answer": "Only clean the surface of the pillow. Remove the washable cover, sprinkle baking soda over the pillow, let it sit for 30 minutes to an hour, then vacuum it with an upholstery attachment or handheld vacuum. For spills or small stains, dab with a clean warm damp cloth rather than rubbing. For tougher stains, spray a mixture of one part hydrogen peroxide to four parts water to weaken the stain, then remove it with a damp cloth. Do not machine wash the pillow.",
        "section": "Pillow > Caring for your Ecosa Pillow",
        "paragraph": "DOCX paragraphs 324-338",
        "excerpt": "Surface clean only; baking soda 30 minutes to one hour; vacuum; dab stains; hydrogen peroxide 1:4 water for tougher stains; do not machine wash.",
    },
    {
        "id": "GUIDE-DOCX-006",
        "question": "How should customers wash a waterproof mattress protector and clean a topper with stains or odours?",
        "best_answer": "The waterproof mattress protector should be machine washed at 30 degrees Celsius on a gentle cycle with mild detergents, without fabric softeners or bleach, and air dried where possible. For a topper with stains or odours, remove the washable cover and machine wash it as normal without bleach, air dry where possible, vacuum the topper surface, spot clean the stain with a lightly damp cloth and mild detergent, work from the outside of the stain toward the centre, and use a spray of 3/4 cup water and 1/4 cup vinegar for urine or sweat odour.",
        "section": "Waterproof Mattress Protector / Topper",
        "paragraph": "DOCX paragraphs 340-366",
        "excerpt": "Protector: 30C gentle wash, mild detergent, no softener or bleach, air dry. Topper: wash cover, vacuum, spot clean, vinegar spray for odour.",
    },
]


def _guide_paths(ecosa_root: Path) -> tuple[Path, Path]:
    guide_dir = ecosa_root / "data" / "guides"
    return guide_dir / PDF_DOC, guide_dir / DOCX_DOC


def _best_answer(case: dict[str, str], document: str) -> str:
    source_parts = [document, case["section"], case["paragraph"]]
    if case.get("page"):
        source_parts.insert(1, f"page {case['page']}")
    return (
        f"Best answer: {case['best_answer']}\n\n"
        f"Answer source: {' > '.join(source_parts)}\n"
        f"Source excerpt: {case['excerpt']}"
    )


def build_rows(ecosa_root: Path) -> list[dict[str, str]]:
    pdf_path, docx_path = _guide_paths(ecosa_root)
    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)
    if not docx_path.exists():
        raise FileNotFoundError(docx_path)

    rows: list[dict[str, str]] = []
    for case in PDF_CASES:
        rows.append({
            "external_id": case["id"],
            "question": case["question"],
            "golden_answer": _best_answer(case, PDF_DOC),
            "dimensions": DIMENSIONS,
            "source_document": PDF_DOC,
            "source_section": case["section"],
            "source_page": case["page"],
            "source_paragraph": case["paragraph"],
            "source_excerpt": case["excerpt"],
        })
    for case in DOCX_CASES:
        rows.append({
            "external_id": case["id"],
            "question": case["question"],
            "golden_answer": _best_answer(case, DOCX_DOC),
            "dimensions": DIMENSIONS,
            "source_document": DOCX_DOC,
            "source_section": case["section"],
            "source_page": "",
            "source_paragraph": case["paragraph"],
            "source_excerpt": case["excerpt"],
        })
    return rows


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "external_id", "question", "golden_answer", "dimensions",
        "source_document", "source_section", "source_page", "source_paragraph",
        "source_excerpt",
    ]
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_guide_eval_set(ecosa_root: Path, output_dir: Path, output_name: str = DEFAULT_OUTPUT_NAME) -> dict[str, Any]:
    pdf_path, docx_path = _guide_paths(ecosa_root)
    rows = build_rows(ecosa_root)
    if len(rows) > 20:
        raise ValueError("Guide eval set must stay within 20 questions.")
    output_path = output_dir / output_name
    write_csv(output_path, rows)
    summary = {
        "ecosa_root": str(ecosa_root),
        "output_path": str(output_path),
        "eval_case_count": len(rows),
        "question_budget": 20,
        "allocation": {
            PDF_DOC: len(PDF_CASES),
            DOCX_DOC: len(DOCX_CASES),
        },
        "source_file_sizes_bytes": {
            PDF_DOC: pdf_path.stat().st_size,
            DOCX_DOC: docx_path.stat().st_size,
        },
    }
    (output_dir / f"{Path(output_name).stem}_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate an ai-eval CSV from ecosa-ai guide documents.")
    parser.add_argument("--ecosa-root", type=Path, default=DEFAULT_ECOSA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--output-name", default=DEFAULT_OUTPUT_NAME)
    args = parser.parse_args()
    summary = generate_guide_eval_set(args.ecosa_root, args.output_dir, args.output_name)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
