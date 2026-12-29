"""Summarize the timing comparison without overwriting recorded lead_time."""

from __future__ import annotations

import csv
import json
import statistics

from local_label_studio import ROOT


SHEET = ROOT / "小票闭环_三人协作包/表格/预标注效率原始表.csv"
OUT = ROOT / "docs/evidence/A_annotation_timing_summary_v1.json"
FIRST_PAIR = {"cord_train_0047", "cord_train_0100"}


def aggregate(rows: list[dict]) -> dict:
    values = [float(row["manual_seconds"]) for row in rows]
    return {"n": len(values), "mean_seconds": round(statistics.mean(values), 3),
            "median_seconds": round(statistics.median(values), 3),
            "min_seconds": round(min(values), 3), "max_seconds": round(max(values), 3)}


def main() -> None:
    with SHEET.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 12 or any(not row["manual_seconds"] for row in rows):
        raise ValueError("All twelve raw lead_time values must be present")
    raw = {mode: aggregate([row for row in rows if row["mode"] == mode])
           for mode in ("manual", "prelabel")}
    later = {mode: aggregate([row for row in rows if row["mode"] == mode and
                              row["sample_id"] not in FIRST_PAIR])
             for mode in ("manual", "prelabel")}
    result = {
        "status": "descriptive_only_operator_line_review_completed",
        "source": "Label Studio annotation lead_time, page-open-to-submit seconds",
        "user_explanation": "Tasks 162 and 168 were likely opened at the same time; only one could be worked on first.",
        "raw_all_submitted": raw,
        "posthoc_sensitivity_excluding_first_task_per_arm": {
            "excluded_sample_ids": sorted(FIRST_PAIR),
            "reason": "Concurrent first tab opening and setup/warmup; symmetric post-hoc exclusion, not a prespecified validity rule",
            "manual": later["manual"], "prelabel": later["prelabel"],
            "median_reduction_percent": round(100 * (1 - later["prelabel"]["median_seconds"] /
                                                    later["manual"]["median_seconds"]), 2),
        },
        "limitations": ["Operator previously saw these cold-start images",
                        "Manual six completed before prelabel six; order/learning effect",
                        "Different images and small samples",
                        "lead_time includes page idle/loading; first prelabel task is contaminated by parallel tab open",
                        "Operator line-by-line review completed 2026-12-26 by the same operator who annotated; not an independent second reviewer"],
        "quality_review": {
            "file": "docs/evidence/A_annotation_timing_review_summary_v1.json",
            "reviewer": "陈泳锟",
            "reviewed_at": "2026-12-26",
            "independent_second_reviewer": False,
        },
    }
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
