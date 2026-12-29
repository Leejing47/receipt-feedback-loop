"""Build A's reviewed R0 release candidate from Label Studio's public export.

The test hash is intentionally absent until the independent locked test set is
frozen. The candidate must not be passed off as B's final ds-r0 snapshot.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
from collections import Counter
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "snapshots" / "ds-r0-draft-v1"
EXPORT = ROOT / "data" / "audits" / "a_review_project_v1_export.json"
AMOUNTS = ROOT / "data" / "audits" / "a_amount_review_blind_v1.csv"
SPLIT = ROOT / "docs" / "data" / "split_v1.json"
TARGET = ROOT / "data" / "snapshots" / "ds-r0-v1-pending-test-lock"
AMOUNT_PATTERN = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?\Z")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def reviewed_lines(task: dict, width: int, height: int) -> list[dict]:
    annotations = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
    if len(annotations) != 1:
        raise ValueError(f"Expected one submitted annotation in task {task['id']}")
    regions: dict[str, dict] = {}
    for result in annotations[0]["result"]:
        region_id = result.get("id")
        if not region_id:
            raise ValueError(f"Missing region ID in task {task['id']}")
        field = {"rectanglelabels": "box", "textarea": "text", "choices": "choice"}.get(result["type"])
        if field is None:
            raise ValueError(f"Unexpected result type in task {task['id']}: {result['type']}")
        region = regions.setdefault(region_id, {})
        if field in region:
            raise ValueError(f"Duplicate {field} for region {region_id}")
        region[field] = result["value"]
    if not regions:
        raise ValueError(f"No regions in task {task['id']}")
    lines = []
    for region_id, region in regions.items():
        if set(region) != {"box", "text", "choice"}:
            raise ValueError(f"Incomplete region {region_id} in task {task['id']}")
        if region["box"].get("rectanglelabels") != ["text_line"]:
            raise ValueError(f"Invalid label in task {task['id']}")
        choices = region["choice"].get("choices")
        if choices == ["可读"]:
            legible = True
        elif choices == ["不可读"]:
            legible = False
        else:
            raise ValueError(f"Invalid legibility choice {choices!r} in task {task['id']}")
        values = region["text"].get("text", [])
        if len(values) != 1:
            raise ValueError(f"Invalid transcription in task {task['id']}")
        value = values[0].strip()
        if (legible and not value) or (not legible and value) or "\t" in value or "\n" in value:
            raise ValueError(f"Text/legibility mismatch in task {task['id']} region {region_id}")
        box = region["box"]
        if box.get("rotation", 0) != 0:
            raise ValueError(f"Rotated box needs explicit conversion in task {task['id']}")
        x1 = round(box["x"] * width / 100)
        y1 = round(box["y"] * height / 100)
        x2 = round((box["x"] + box["width"]) * width / 100)
        y2 = round((box["y"] + box["height"]) * height / 100)
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError(f"Out-of-bounds box in task {task['id']} region {region_id}")
        lines.append({"line_id": region_id, "bbox": [x1, y1, x2, y2],
                      "text": value, "legible": legible})
    return lines


def main() -> None:
    if TARGET.exists():
        raise FileExistsError(f"Refusing to overwrite {TARGET}")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    planned = {image_id: usage for usage, ids in (("train", split["cold_start_train"]),
                                                  ("val", split["cold_start_validation"])) for image_id in ids}
    tasks = json.loads(EXPORT.read_text(encoding="utf-8"))
    task_by_id = {task["data"]["sample_id"]: task for task in tasks}
    if len(tasks) != 30 or set(task_by_id) != set(planned):
        raise ValueError("Label Studio tasks differ from the frozen train/val split")
    with AMOUNTS.open(encoding="utf-8-sig", newline="") as stream:
        audit_rows = list(csv.DictReader(stream))
    amounts = {row["sample_id"]: row for row in audit_rows}
    if len(audit_rows) != 30 or set(amounts) != set(planned):
        raise ValueError("Amount audit differs from the frozen train/val split")
    for image_id, row in amounts.items():
        amount = row["visual_total_amount"]
        if amount != "null" and not AMOUNT_PATTERN.fullmatch(amount):
            raise ValueError(f"Invalid amount for {image_id}: {amount!r}")
        if not row["reviewer"] or not row["reviewed_at"] or not row["review_note"]:
            raise ValueError(f"Incomplete amount audit for {image_id}")
        if row["split"] != planned[image_id]:
            raise ValueError(f"Amount audit split mismatch for {image_id}")
    source_rows = [json.loads(line) for line in (SOURCE / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(source_rows) != 150 or len({row["sample_id"] for row in source_rows}) != 150:
        raise ValueError("Draft source sample count or IDs changed")
    counts: Counter[str] = Counter()
    staged = []
    for source_row in source_rows:
        row = dict(source_row)
        image_id, usage = row["sample_id"], row["usage"]
        image_path = SOURCE / row["image_path"]
        if sha256(image_path) != row["image_sha256"]:
            raise ValueError(f"Source image digest changed: {image_id}")
        annotation = None
        if usage != "pool":
            if planned.get(image_id) != usage:
                raise ValueError(f"Unexpected train/val sample: {image_id}")
            with Image.open(image_path) as image:
                width, height = image.size
            lines = reviewed_lines(task_by_id[image_id], width, height)
            amount = amounts[image_id]["visual_total_amount"]
            annotation = {"lines": lines, "total_amount": None if amount == "null" else amount}
            counts[f"{usage}_boxes"] += len(lines)
            counts[f"{usage}_legible"] += sum(line["legible"] for line in lines)
            counts[f"{usage}_unreadable"] += sum(not line["legible"] for line in lines)
        counts[usage] += 1
        staged.append((row, image_path, annotation))
    if (counts["train"], counts["val"], counts["pool"]) != (24, 6, 120):
        raise ValueError(f"Unexpected usage counts: {counts}")
    TARGET.mkdir(parents=True)
    output_rows = []
    for row, source_image, annotation in staged:
        image_target = TARGET / row["image_path"]
        image_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_image, image_target)
        if annotation is not None:
            annotation_target = TARGET / row["annotation_path"]
            write_json(annotation_target, annotation)
            row["annotation_sha256"] = sha256(annotation_target)
        output_rows.append(row)
    (TARGET / "samples.jsonl").write_bytes(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in output_rows).encode("utf-8"))
    write_json(TARGET / "BUILD_STATUS.json", {
        "status": "pending_locked_test_hash_not_final",
        "dataset_version": "ds-r0-v1", "source_revision": split["source_revision"],
        "counts": dict(counts), "samples_sha256": sha256(TARGET / "samples.jsonl"),
        "label_studio_export_sha256": sha256(EXPORT), "amount_audit_sha256": sha256(AMOUNTS),
    })
    print(json.dumps({"output": str(TARGET), "counts": dict(counts)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
