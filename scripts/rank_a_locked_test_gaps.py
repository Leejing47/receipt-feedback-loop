"""Rank OCR detections poorly covered by CORD boxes for visual inspection.

This is a triage list only: low overlap is not proof that CORD is wrong, and
high overlap does not prove that a transcription or line grouping is correct.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEST = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1"
SOURCE = ROOT.parent / "datasets" / "cord-v2" / "converted" / "annotations" / "locked_test.jsonl"
OUTPUT = TEST / "ocr_gap_candidates.csv"


def coverage(box: list[float], source: list[float]) -> float:
    x1 = max(box[0], source[0])
    y1 = max(box[1], source[1])
    x2 = min(box[2], source[2])
    y2 = min(box[3], source[3])
    intersection = max(0, x2 - x1) * max(0, y2 - y1)
    area = (box[2] - box[0]) * (box[3] - box[1])
    return intersection / area if area > 0 else 0.0


def main() -> None:
    records = [json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines()]
    if len(records) != 100:
        raise ValueError("Fixed test record count changed")
    rows = []
    for record in records:
        sample_id = record["image_id"]
        candidate = TEST / "paddleocr_candidates" / f"{sample_id}.json"
        if not candidate.exists():
            raise FileNotFoundError(f"OCR audit incomplete: {sample_id}")
        result = json.loads(candidate.read_text(encoding="utf-8")).get("res", {})
        boxes, texts, scores = (result.get(key, []) for key in ("rec_boxes", "rec_texts", "rec_scores"))
        if not (len(boxes) == len(texts) == len(scores)):
            raise ValueError(f"OCR fields differ: {sample_id}")
        originals = [line["box"] for line in record["text_lines"]]
        for index, (box, text, score) in enumerate(zip(boxes, texts, scores), start=1):
            if score < 0.75 or not str(text).strip():
                continue
            covered = max((coverage(box, original) for original in originals), default=0.0)
            if covered < 0.5:
                rows.append({"sample_id": sample_id, "ocr_index": index,
                             "ocr_text": text, "ocr_score": f"{score:.4f}",
                             "ocr_box": json.dumps(box), "max_source_coverage": f"{covered:.4f}",
                             "review_status": "needs_visual_check"})
    with OUTPUT.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["sample_id", "ocr_index", "ocr_text",
                                                    "ocr_score", "ocr_box", "max_source_coverage",
                                                    "review_status"])
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"images": len(records), "gap_candidates": len(rows),
                      "affected_images": len({row['sample_id'] for row in rows})}))


if __name__ == "__main__":
    main()
