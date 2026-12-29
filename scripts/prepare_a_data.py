"""Freeze the first CORD split and export A's small handoff packages.

Run from the repository root after scripts/convert_cord.py. The split manifest
is safe to commit; the image and label packages stay under ignored datasets/.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import defaultdict
from pathlib import Path


SPLIT_VERSION = "v000"
SEED = "receipt-feedback-loop/a-v000/2026-12-23"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def rank(image_id: str) -> str:
    return hashlib.sha256(f"{SEED}:{image_id}".encode()).hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def create_split(source: Path) -> tuple[dict, dict[str, dict]]:
    rows = {split: read_jsonl(source / "annotations" / f"{split}.jsonl") for split in (
        "train", "validation", "locked_test"
    )}
    expected = {"train": 800, "validation": 100, "locked_test": 100}
    if {key: len(value) for key, value in rows.items()} != expected:
        raise ValueError("Source split counts differ from the pinned CORD v2 release")
    all_rows = [row for group in rows.values() for row in group]
    by_hash: dict[str, list[dict]] = defaultdict(list)
    for row in all_rows:
        by_hash[row["image_sha256"]].append(row)
    cross_split = [group for group in by_hash.values() if len({row["source_split"] for row in group}) > 1]
    if cross_split:
        raise ValueError("Exact duplicate images cross the official train/validation/test splits")
    lookup = {row["image_id"]: row for row in all_rows}
    if len(lookup) != 1000:
        raise ValueError("Image IDs are not unique")

    duplicate_groups = [group for group in by_hash.values() if len(group) > 1]
    excluded_duplicates = []
    for group in duplicate_groups:
        excluded_duplicates.extend(row["image_id"] for row in sorted(group, key=lambda row: rank(row["image_id"]))[1:])
    eligible = {row["image_id"] for row in rows["train"]} - set(excluded_duplicates)
    ordered = sorted(eligible, key=rank)
    cold_train = ordered[:24]
    cold_val = ordered[24:30]
    candidate = ordered[30:150]
    parked_train = ordered[150:]
    manifest = {
        "version": SPLIT_VERSION,
        "source_dataset": "naver-clova-ix/cord-v2",
        "source_revision": "7f0115a4b758a71d6473b8d085751692da2fef98",
        "selection_method": "SHA256 rank of seed + image_id; no annotation content used",
        "seed": SEED,
        "class_names": ["text_line"],
        "cold_start_train": cold_train,
        "cold_start_validation": cold_val,
        "candidate_pool": candidate,
        "parked_train": parked_train,
        "parked_official_validation": sorted(row["image_id"] for row in rows["validation"]),
        "locked_test": [
            {"image_id": row["image_id"], "image_sha256": row["image_sha256"]}
            for row in sorted(rows["locked_test"], key=lambda row: row["image_id"])
        ],
        "source_counts": expected,
        "excluded_exact_duplicates": sorted(excluded_duplicates),
        "exact_duplicate_groups": [
            sorted(row["image_id"] for row in group) for group in duplicate_groups
        ],
    }
    return manifest, lookup


def export_cold(source: Path, output: Path, manifest: dict, lookup: dict[str, dict]) -> dict:
    package = output / "a_cold_start_source_v000"
    if package.exists():
        raise FileExistsError(f"Refusing to overwrite frozen package: {package}")
    ocr_source = {}
    for line in (source / "ocr" / "train.txt").read_text(encoding="utf-8").splitlines():
        path, text = line.split("\t", 1)
        image_id = Path(path).stem.rsplit("_", 1)[0]
        ocr_source.setdefault(image_id, []).append((path, text))

    counts = {}
    for section, target_split in (("cold_start_train", "train"), ("cold_start_validation", "val")):
        ids = manifest[section]
        records = []
        ocr_lines = []
        crop_count = 0
        for image_id in ids:
            record = lookup[image_id]
            image_name = f"{image_id}.png"
            label_name = f"{image_id}.txt"
            image_target = package / "images" / target_split / image_name
            label_target = package / "labels" / target_split / label_name
            image_target.parent.mkdir(parents=True, exist_ok=True)
            label_target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / "images" / "train" / image_name, image_target)
            shutil.copy2(source / "labels" / "train" / label_name, label_target)
            records.append({**record, "image": f"images/{target_split}/{image_name}"})
            for crop_path, text in ocr_source.get(image_id, []):
                crop_name = Path(crop_path).name
                new_path = f"ocr/crops/{target_split}/{crop_name}"
                target = package / new_path
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source / crop_path, target)
                ocr_lines.append(f"{new_path}\t{text}")
                crop_count += 1
        annotation_path = package / "annotations" / f"{target_split}.jsonl"
        annotation_path.parent.mkdir(parents=True, exist_ok=True)
        annotation_path.write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in records), encoding="utf-8"
        )
        ocr_path = package / "ocr" / f"{target_split}.txt"
        ocr_path.parent.mkdir(parents=True, exist_ok=True)
        ocr_path.write_text("\n".join(ocr_lines) + "\n", encoding="utf-8")
        counts[target_split] = {"images": len(ids), "ocr_crops": crop_count}
    (package / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\nnames:\n  0: text_line\n", encoding="utf-8"
    )
    write_json(package / "package_manifest.json", {
        "dataset_version": SPLIT_VERSION,
        "source_revision": manifest["source_revision"],
        "split_manifest_file_sha256": hashlib.sha256(
            (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        ).hexdigest(),
        "counts": counts,
        "images": [
            {"image_id": image_id, "image_sha256": lookup[image_id]["image_sha256"], "split": split}
            for section, split in (("cold_start_train", "train"), ("cold_start_validation", "val"))
            for image_id in manifest[section]
        ],
    })
    return counts


def export_pool(source: Path, output: Path, manifest: dict, lookup: dict[str, dict]) -> None:
    package = output / "candidate_images_v000"
    if package.exists():
        raise FileExistsError(f"Refusing to overwrite frozen package: {package}")
    images = package / "images"
    images.mkdir(parents=True)
    for image_id in manifest["candidate_pool"]:
        shutil.copy2(source / "images" / "train" / f"{image_id}.png", images / f"{image_id}.png")
    write_json(package / "candidate_manifest.json", {
        "version": SPLIT_VERSION,
        "note": "Images and IDs only. No annotation or total-price truth.",
        "images": [
            {"image_id": image_id, "image_sha256": lookup[image_id]["image_sha256"]}
            for image_id in manifest["candidate_pool"]
        ],
    })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("../datasets/cord-v2/converted"))
    parser.add_argument("--output", type=Path, default=Path("datasets/a_v0"))
    parser.add_argument("--manifest", type=Path, default=Path("docs/data/split_v0.json"))
    args = parser.parse_args()
    if args.manifest.exists():
        raise FileExistsError(f"Refusing to overwrite frozen split: {args.manifest}")
    manifest, lookup = create_split(args.source)
    cold = export_cold(args.source, args.output, manifest, lookup)
    export_pool(args.source, args.output, manifest, lookup)
    write_json(args.manifest, manifest)
    print(json.dumps({"cold_start": cold, "candidate_images": 120, "locked_test": 100}))


if __name__ == "__main__":
    main()
