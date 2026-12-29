"""Create an amount review queue; never infer final truth from OCR alone."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parent / "datasets" / "cord-v2" / "converted" / "annotations" / "train.jsonl"
REVIEWED = ROOT / "datasets" / "a_v0" / "b_cold_start_v000" / "annotations.jsonl"
OUT = ROOT / "data" / "audits" / "a_amount_review_v1.csv"


def digits(value: str | None) -> str:
    if not value:
        return ""
    match = re.search(r"\d[\d.,]*", value)
    return re.sub(r"[.,]", "", match.group()) if match else ""


def main() -> None:
    source = {row["image_id"]: row for row in (json.loads(line) for line in SOURCE.read_text(encoding="utf-8").splitlines())}
    reviewed = [json.loads(line) for line in REVIEWED.read_text(encoding="utf-8").splitlines()]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fields = ["image_id", "split", "cord_total_price", "cord_amount_digits", "matching_reviewed_lines",
              "status", "visual_total_amount", "reviewer", "reviewed_at", "review_note"]
    with OUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        counts = {}
        for row in reviewed:
            image_id = row["image_id"]
            source_total = source[image_id].get("total_price")
            expected = digits(source_total)
            matches = [line["text"] for line in row["text_lines"] if expected and digits(line["text"]) == expected]
            status = "candidate_match_needs_visual_review" if matches else "no_line_match_needs_visual_review"
            if not expected:
                status = "source_amount_missing_needs_visual_review"
            counts[status] = counts.get(status, 0) + 1
            writer.writerow({"image_id": image_id, "split": row["split"],
                             "cord_total_price": source_total or "", "cord_amount_digits": expected,
                             "matching_reviewed_lines": " | ".join(matches), "status": status,
                             "visual_total_amount": "", "reviewer": "", "reviewed_at": "", "review_note": ""})
    print(json.dumps({"images": len(reviewed), "status_counts": counts, "review_queue": str(OUT)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
