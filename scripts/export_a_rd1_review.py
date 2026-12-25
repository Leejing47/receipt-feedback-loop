"""Export the frozen 20 RD1 reviews through Label Studio's public API.

This validates structure and identities; it does not certify visual accuracy or
amounts. The exported annotations remain in the ignored local handoff folder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT, api, local_env


SELECTION = ROOT / "docs/data/RD1_selection.json"
PLAN = ROOT / "data/handoffs/a_rd1_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
AUDIT = ROOT / "data/audits/a_rd1_text_confirm_applied_v1.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="", help="output suffix, e.g. v2 -> ..._v2.json")
    args = parser.parse_args()
    suffix = f"_{args.tag}" if args.tag else ""
    OUT = ROOT / "data/handoffs" / f"a_rd1_review_export_final{suffix}.json"
    SUMMARY = ROOT / "docs/evidence" / f"A_rd1_review_export_summary{suffix}.json"
    if OUT.exists():
        raise FileExistsError(f"Refusing to replace frozen export: {OUT}")
    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    expected = {item["sample_id"]: item["task_id"] for item in plan["tasks"]}
    if (len(expected) != 20 or set(expected) != set(selection["selected_ids"])
            or plan["selection_sha256"] != hashlib.sha256(SELECTION.read_bytes()).hexdigest()):
        raise ValueError("RD1 selection/plan mismatch")
    tasks = api(local_env(), "GET", f"/api/projects/{plan['project_id']}/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(tasks, list) or len(tasks) != 20:
        raise ValueError("Expected exactly 20 exported tasks")
    by_sample = {task["data"].get("sample_id"): task for task in tasks}
    if len(by_sample) != 20 or set(by_sample) != set(expected):
        raise ValueError("Exported sample identities differ from frozen RD1")
    counts: Counter[str] = Counter()
    review_seconds = 0.0
    for sample_id in selection["selected_ids"]:
        task = by_sample[sample_id]
        if task["id"] != expected[sample_id]:
            raise ValueError(f"Task ID changed: {sample_id}")
        if task["data"].get("selection_branch") != "RD" or task["data"].get("selection_round") != 1:
            raise ValueError(f"Task branch metadata changed: {sample_id}")
        image_path = IMAGES / f"{sample_id}.png"
        with Image.open(image_path) as image:
            lines = reviewed_lines(task, *image.size)
        if len({tuple(line["bbox"]) for line in lines}) != len(lines):
            raise ValueError(f"Duplicate text boxes: {sample_id}")
        counts["images"] += 1
        counts["boxes"] += len(lines)
        counts["legible"] += sum(line["legible"] for line in lines)
        counts["unreadable"] += sum(not line["legible"] for line in lines)
        review_seconds += float(task["annotations"][0].get("lead_time") or 0)
    payload = (json.dumps(tasks, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(payload)
    summary = {
        "dataset_branch": "RD", "round": 1, "project_id": plan["project_id"],
        "selection_sha256": plan["selection_sha256"],
        "export_sha256": hashlib.sha256(payload).hexdigest(),
        "counts": dict(counts),
        "sum_label_studio_lead_time_seconds": round(review_seconds, 3),
        "lead_time_note": "页面累计停留时间；未经中断/闲置核查，不是人工秒表耗时",
        "visual_text_accuracy_certified": False,
        "amount_review_complete": False,
    }
    if AUDIT.exists():
        audit = json.loads(AUDIT.read_text(encoding="utf-8"))
        summary["text_review"] = {
            "scope": "45 条低置信未改行 + 3 条不可读框，逐条放大裁片对照原图确认；其余高置信未改行未逐字人工复读",
            "flagged_rows_confirmed": len(audit["rows"]),
            "method": audit["review_method"],
            "audit_sha256": hashlib.sha256(AUDIT.read_bytes()).hexdigest(),
        }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
