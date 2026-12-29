"""Export and validate the isolated Label Studio test reviews before locking.

The export contains test truth and stays in the ignored local review folder.
This script performs structural checks only; visual and amount decisions are
recorded separately and must be settled before the final lock is built.
"""

from __future__ import annotations

import json
from collections import Counter

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT, api, local_env


BASE = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1"
EXPORT = BASE / "reviewed_export_ai_v1.json"


def main() -> None:
    settings = local_env()
    tasks = api(settings, "GET", "/api/projects/3/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(tasks, list) or len(tasks) != 100:
        raise ValueError("Expected exactly 100 fixed test tasks")
    by_sample = {task["data"]["sample_id"]: task for task in tasks}
    expected = {f"cord_test_{index:04d}" for index in range(100)}
    if len(by_sample) != 100 or set(by_sample) != expected:
        raise ValueError("Fixed test identities changed")
    counts: Counter[str] = Counter()
    pending = []
    invalid_text = []
    duplicate_boxes = []
    longest = 0
    for sample_id in sorted(by_sample):
        task = by_sample[sample_id]
        if not task.get("annotations"):
            pending.append(sample_id)
            continue
        image_path = BASE / "images" / f"{sample_id}.png"
        with Image.open(image_path) as image:
            lines = reviewed_lines(task, *image.size)
        boxes = [tuple(line["bbox"]) for line in lines]
        if len(boxes) != len(set(boxes)):
            duplicate_boxes.append(sample_id)
        for line in lines:
            if line["legible"]:
                value = line["text"]
                longest = max(longest, len(value))
                if not value.isascii() or len(value) > 100:
                    invalid_text.append([sample_id, line["line_id"]])
        counts["images"] += 1
        counts["boxes"] += len(lines)
        counts["legible"] += sum(line["legible"] for line in lines)
        counts["unreadable"] += sum(not line["legible"] for line in lines)
    EXPORT.write_bytes((json.dumps(tasks, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"counts": dict(counts), "pending": pending,
                      "invalid_text": invalid_text, "duplicate_boxes": duplicate_boxes,
                      "longest_text": longest,
                      "export": str(EXPORT)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
