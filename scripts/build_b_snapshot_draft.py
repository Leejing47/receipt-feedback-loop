"""Prepare B's ds-r0 layout without inventing unsettled contract fields.

This is a draft, not a receipt_b-validatable frozen snapshot. It uses only
Label Studio reviewed lines for train/val and images only for pool. B must
confirm amount, unreadable-line and locked-test rules before final freezing.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
REVIEWED = ROOT / "datasets" / "a_v0" / "b_cold_start_v000"
POOL = ROOT / "datasets" / "a_v0" / "candidate_images_v001"
SPLIT = ROOT / "docs" / "data" / "split_v1.json"
OUTPUT = ROOT / "data" / "snapshots" / "ds-r0-draft-v1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Refusing to overwrite {OUTPUT}")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    reviewed_rows = {
        row["image_id"]: row
        for row in (json.loads(line) for line in (REVIEWED / "annotations.jsonl").read_text(encoding="utf-8").splitlines())
    }
    pool_rows = {
        row["image_id"]: row
        for row in json.loads((POOL / "candidate_manifest.json").read_text(encoding="utf-8"))["images"]
    }
    expected = {
        "train": split["cold_start_train"],
        "val": split["cold_start_validation"],
        "pool": split["candidate_pool"],
    }
    if len(reviewed_rows) != 30 or set(reviewed_rows) != set(expected["train"] + expected["val"]):
        raise ValueError("Reviewed IDs differ from the frozen cold-start split")
    if len(pool_rows) != 120 or set(pool_rows) != set(expected["pool"]):
        raise ValueError("Pool IDs differ from the frozen candidate split")
    OUTPUT.mkdir(parents=True)
    samples = []
    for usage, ids in expected.items():
        for image_id in ids:
            source_image = (POOL / "images" / f"{image_id}.png" if usage == "pool" else
                            REVIEWED / "images" / usage / f"{image_id}.png")
            image_rel = f"images/{image_id}.png"
            target_image = OUTPUT / image_rel
            target_image.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source_image, target_image)
            image_digest = sha256(target_image)
            expected_digest = (pool_rows[image_id]["image_sha256"] if usage == "pool" else
                               reviewed_rows[image_id]["image_sha256"])
            if image_digest != expected_digest:
                raise ValueError(f"Image SHA256 mismatch: {image_id}")
            sample = {
                "sample_id": image_id,
                "source": split["source_dataset"],
                "original_split": "train",
                "group_id": f"receipt-{image_id}",
                "usage": usage,
                "image_path": image_rel,
                "image_sha256": image_digest,
            }
            if usage != "pool":
                with Image.open(target_image) as image:
                    width, height = image.size
                lines = []
                for index, source_line in enumerate(reviewed_rows[image_id]["text_lines"], start=1):
                    x1, y1, x2, y2 = source_line["box"]
                    value = source_line["text"]
                    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                        raise ValueError(f"Invalid reviewed box: {image_id} line {index}")
                    if not value or value != value.strip() or "\n" in value or "\t" in value:
                        raise ValueError(f"Invalid reviewed text: {image_id} line {index}")
                    lines.append({"line_id": f"line-{index:04d}", "bbox": [x1, y1, x2, y2],
                                  "text": value, "legible": True})
                annotation_rel = f"annotations/{image_id}.json"
                # total_amount is deliberately absent until its mapping is confirmed.
                write_json(OUTPUT / annotation_rel, {"lines": lines})
                sample["annotation_path"] = annotation_rel
                sample["annotation_sha256"] = sha256(OUTPUT / annotation_rel)
            samples.append(sample)
    (OUTPUT / "samples.jsonl").write_bytes(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in samples).encode("utf-8")
    )
    write_json(OUTPUT / "DRAFT_STATUS.json", {
        "status": "not_final_do_not_run_receipt_b_validate",
        "counts": {usage: len(ids) for usage, ids in expected.items()},
        "source_revision": split["source_revision"],
        "samples_sha256": sha256(OUTPUT / "samples.jsonl"),
        "pending_contract": ["total_amount mapping", "unreadable-line policy",
                             "final locked-test samples.jsonl SHA256"],
    })
    print(json.dumps({"draft": str(OUTPUT), "train": 24, "val": 6, "pool": 120,
                      "samples_sha256": sha256(OUTPUT / "samples.jsonl")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
