"""Synchronize A's local test progress log with explicit review decisions.

Both input decisions and output log are ignored test-only files. No labels or
per-image outcomes are published to the model team before the evaluation lock.
"""

from __future__ import annotations

import csv
import json

from local_label_studio import ROOT


BASE = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1"
DECISIONS = BASE / "test_ai_review_decisions.json"
LOG = BASE / "test_visual_review_log_v1.csv"


def main() -> None:
    decisions = json.loads(DECISIONS.read_text(encoding="utf-8"))
    with LOG.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)
    if len(rows) != 100 or not fields:
        raise ValueError("Expected the fixed 100-image review log")
    for row in rows:
        decision = decisions.get(row["sample_id"])
        if decision:
            row["visual_review_status"] = decision["status"]
            row["review_note"] = decision["note"]
    with LOG.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"reviewed": sum(row["visual_review_status"] == "ai_visual_confirmed"
                                      for row in rows),
                      "pending": sum(row["visual_review_status"] == "pending" for row in rows)}))


if __name__ == "__main__":
    main()
