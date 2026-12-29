"""Compare timing-task submissions to frozen cold-start reference labels.

This is an automated reference comparison, not an independent human review.
The result stays in ignored data/handoffs until checked for reporting.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from local_label_studio import ROOT, api, local_env


PLAN = ROOT / "data/handoffs/a_annotation_timing_v1_plan.json"
REFERENCE = ROOT / "data/snapshots/ds-r0-v1/annotations"
OUT = ROOT / "data/handoffs/a_annotation_timing_v1_audit.json"


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).casefold()


def iou(left: tuple[float, ...], right: tuple[float, ...]) -> float:
    x1, y1, x2, y2 = left
    a1, b1, a2, b2 = right
    area = max(0, min(x2, a2) - max(x1, a1)) * max(0, min(y2, b2) - max(y1, b1))
    union = (x2 - x1) * (y2 - y1) + (a2 - a1) * (b2 - b1) - area
    return area / union if union > 0 else 0.0


def regions(results: list[dict]) -> list[dict]:
    found: dict[str, dict] = {}
    for result in results:
        region_id = result.get("id")
        if not region_id:
            continue
        item = found.setdefault(region_id, {})
        value = result.get("value") or {}
        if result.get("from_name") == "label" and result.get("type") == "rectanglelabels":
            width, height = result["original_width"], result["original_height"]
            x, y = value["x"] * width / 100, value["y"] * height / 100
            item["bbox"] = (x, y, x + value["width"] * width / 100,
                            y + value["height"] * height / 100)
        elif result.get("from_name") == "transcription" and result.get("type") == "textarea":
            item["text"] = (value.get("text") or [""])[0]
    return [item for item in found.values() if "bbox" in item]


def match_counts(truth: list[dict], observed: list[dict], threshold: float) -> tuple[int, int, int]:
    candidates = sorted(((iou(tuple(gt["bbox"]), tuple(pred["bbox"])), gi, pi)
                         for gi, gt in enumerate(truth) for pi, pred in enumerate(observed)), reverse=True)
    matched_gt, matched_pred = set(), set()
    wrong_text = 0
    for overlap, gi, pi in candidates:
        if overlap < threshold:
            break
        if gi in matched_gt or pi in matched_pred:
            continue
        matched_gt.add(gi)
        matched_pred.add(pi)
        if truth[gi].get("legible", True) and norm(truth[gi].get("text", "")) != norm(observed[pi].get("text", "")):
            wrong_text += 1
    return len(truth) - len(matched_gt), len(observed) - len(matched_pred), wrong_text


def main() -> None:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    settings = local_env()
    output = {"method": "one-to-one greedy IoU>=0.5; whitespace-collapsed casefold text; old frozen cold-start reference, not independent human audit",
              "rows": []}
    for mode, arm in plan["arms"].items():
        for sample in arm["samples"]:
            sample_id, task_id = sample["sample_id"], sample["task_id"]
            reference = json.loads((REFERENCE / f"{sample_id}.json").read_text(encoding="utf-8"))
            task = api(settings, "GET", f"/api/tasks/{task_id}/")
            annotations = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
            if len(annotations) != 1:
                raise ValueError(f"Expected one submitted annotation: {task_id}")
            observed = regions(annotations[0]["result"])
            truth = reference["lines"]
            missed_50, extra_50, wrong_text = match_counts(truth, observed, 0.5)
            missed_30, _, _ = match_counts(truth, observed, 0.3)
            missed_10, _, _ = match_counts(truth, observed, 0.1)
            output["rows"].append({"sample_id": sample_id, "mode": mode, "task_id": task_id,
                                   "reference_boxes": len(truth), "submitted_boxes": len(observed),
                                   "matched_boxes_iou50": len(truth) - missed_50,
                                   "reference_unmatched": missed_50,
                                   "reference_unmatched_iou30": missed_30,
                                   "reference_unmatched_iou10": missed_10,
                                   "submitted_unmatched": extra_50,
                                   "wrong_text_among_matched": wrong_text})
    OUT.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for mode in plan["arms"]:
        rows = [row for row in output["rows"] if row["mode"] == mode]
        print(mode, "images", len(rows), "reference_boxes", sum(r["reference_boxes"] for r in rows),
              "unmatched_reference", sum(r["reference_unmatched"] for r in rows),
              "wrong_text_among_matched", sum(r["wrong_text_among_matched"] for r in rows))


if __name__ == "__main__":
    main()
