"""Freeze A's isolated, fully reviewed 100-image test truth exactly once.

Requires a fresh Label Studio export and an independently checked amount sheet.
The output is ignored and must remain private until B freezes all seven models
and the evaluation protocol. Never revise the frozen bytes after test results.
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

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT


BASE = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1"
EXPORT = BASE / "reviewed_export_ai_v1.json"
AMOUNTS = BASE / "test_amount_candidates_ai_v1.csv"
SPLIT = ROOT / "docs" / "data" / "split_v1.json"
TARGET = ROOT / "data" / "snapshots" / "locked-test-v1"
AMOUNT_PATTERN = re.compile(r"(?:0|[1-9][0-9]*)(?:\.[0-9]{1,2})?\Z")


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main() -> None:
    if TARGET.exists():
        raise FileExistsError(f"Refusing to overwrite frozen test: {TARGET}")
    tasks = json.loads(EXPORT.read_text(encoding="utf-8"))
    if len(tasks) != 100:
        raise ValueError("Expected 100 exported test tasks")
    by_sample = {task["data"]["sample_id"]: task for task in tasks}
    expected = [f"cord_test_{index:04d}" for index in range(100)]
    if len(by_sample) != 100 or set(by_sample) != set(expected):
        raise ValueError("Test identity or duplicate task mismatch")
    with AMOUNTS.open(encoding="utf-8", newline="") as handle:
        amount_rows = list(csv.DictReader(handle))
    amounts = {row["sample_id"]: row for row in amount_rows}
    if len(amount_rows) != 100 or len(amounts) != 100 or set(amounts) != set(expected):
        raise ValueError("Amount sheet identity mismatch")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    staged = []
    counts: Counter[str] = Counter()
    for sample_id in expected:
        row = amounts[sample_id]
        if row["review_status"] != "ai_visual_candidate" or not row["reviewer"] or not row["review_note"]:
            raise ValueError(f"Unfinished amount decision: {sample_id}")
        amount = row["visual_total_amount"]
        if amount != "null" and not AMOUNT_PATTERN.fullmatch(amount):
            raise ValueError(f"Invalid amount: {sample_id} {amount!r}")
        source_image = BASE / "images" / f"{sample_id}.png"
        with Image.open(source_image) as image:
            lines = reviewed_lines(by_sample[sample_id], *image.size)
        annotation = {"lines": lines, "total_amount": None if amount == "null" else amount}
        counts["images"] += 1
        counts["boxes"] += len(lines)
        counts["legible"] += sum(line["legible"] for line in lines)
        counts["unreadable"] += sum(not line["legible"] for line in lines)
        counts["amount_known"] += amount != "null"
        staged.append((sample_id, source_image, annotation))
    TARGET.mkdir(parents=True)
    sample_rows = []
    for sample_id, source_image, annotation in staged:
        image_rel = f"images/{sample_id}.png"
        image_target = TARGET / image_rel
        image_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_image, image_target)
        annotation_rel = f"annotations/{sample_id}.json"
        annotation_target = TARGET / annotation_rel
        write_json(annotation_target, annotation)
        sample_rows.append({
            "sample_id": sample_id,
            "source": split["source_dataset"],
            "original_split": "test",
            "group_id": f"receipt-{sample_id}",
            "usage": "test",
            "image_path": image_rel,
            "image_sha256": digest(image_target),
            "annotation_path": annotation_rel,
            "annotation_sha256": digest(annotation_target),
        })
    samples = TARGET / "samples.jsonl"
    samples.write_bytes("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in sample_rows).encode("utf-8"))
    locked_hash = digest(samples)
    write_json(TARGET / "snapshot.json", {
        "schema_version": "receipt-dataset-v1",
        "dataset_version": "locked-test-v1",
        "parent_version": None,
        "source_revision": split["source_revision"],
        "label_schema_version": "text_line-v1",
        "locked_test_sha256": locked_hash,
        "samples_file": "samples.jsonl",
    })
    write_json(TARGET / "A_PRIVATE_LOCK_AUDIT.json", {
        "status": "frozen_before_model_evaluation",
        "counts": dict(counts),
        "locked_test_sha256": locked_hash,
        "label_studio_export_sha256": digest(EXPORT),
        "amount_review_sha256": digest(AMOUNTS),
        "review_provenance": "AI-assisted original-image review; see local decision log",
    })
    print(json.dumps({"locked_test_sha256": locked_hash, "counts": dict(counts)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
