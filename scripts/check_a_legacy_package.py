"""Read A's v000 YOLO/OCR export without treating it as a ds-r0 snapshot."""

import argparse
import hashlib
import json
import math
import sys
import zipfile
from pathlib import Path, PurePosixPath

import yaml
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import local_file, read_json, read_jsonl, sha256_file, write_json

EXPECTED_ARCHIVE = "052a21ab69c0f92c937418cc4fb23ef3c224fea395476eeb3f47e29047221ec7"


def check_package(package, archive_path):
    package, archive_path = Path(package).resolve(), Path(archive_path).resolve()
    archive_hash = sha256_file(archive_path)
    if archive_hash != EXPECTED_ARCHIVE:
        raise ValueError("Archive SHA256 differs from A's stated v000 handoff.")
    members = set()
    with zipfile.ZipFile(archive_path) as archive:
        for item in archive.infolist():
            if item.is_dir():
                continue
            member = PurePosixPath(item.filename)
            if member.is_absolute() or ".." in member.parts or "\\" in item.filename:
                raise ValueError("Unexpected archive member path.")
            relative = member.relative_to(package.name).as_posix()
            if relative in members:
                raise ValueError("Duplicate archive member.")
            members.add(relative)
            # Reading the entire member also performs ZIP CRC verification.
            content_hash = hashlib.sha256(archive.read(item)).hexdigest()
            if content_hash != sha256_file(local_file(package, relative)):
                raise ValueError("Unpacked file differs from the verified archive: " + relative)
    actual_files = {path.relative_to(package).as_posix() for path in package.rglob("*") if path.is_file()}
    if actual_files != members:
        raise ValueError("Unpacked package contains missing or additional files.")
    manifest = read_json(package / "manifest.json")
    dataset_yaml = yaml.safe_load((package / "data.yaml").read_text(encoding="utf-8-sig"))
    if dataset_yaml.get("names") != {0: "text_line"}:
        raise ValueError("Expected class 0=text_line.")
    ocr = {}
    for split in ("train", "val"):
        values = {}
        for entry in (package / "ocr" / (split + ".txt")).read_text(encoding="utf-8-sig").splitlines():
            relative, text = entry.split("\t", 1)
            if relative in values or not text:
                raise ValueError("Duplicate or empty OCR list record.")
            values[relative] = text
        ocr[split] = values
    records = read_jsonl(package / "annotations.jsonl")
    counts = {part: {"images": 0, "text_lines": 0, "ocr_crops": 0} for part in ("train", "val")}
    ids, image_hashes, seen_crops = set(), set(), set()
    max_length, non_ascii, over_length, max_yolo_error = 0, 0, 0, 0.0
    alphabet = set("".join((ROOT / "third_party/PaddleOCR/ppocr/utils/en_dict.txt").read_text(encoding="utf-8-sig").splitlines()) + " ")
    unsupported = set()
    for row in records:
        sample_id, split = row["image_id"], row["split"]
        if sample_id in ids or split not in counts:
            raise ValueError("Repeated sample ID or unexpected split.")
        ids.add(sample_id)
        image_path = local_file(package, "images/" + split + "/" + sample_id + ".png")
        image_hash = sha256_file(image_path)
        if image_hash != row["image_sha256"] or image_hash in image_hashes:
            raise ValueError("Image changed or duplicated: " + sample_id)
        image_hashes.add(image_hash)
        labels = (package / "labels" / split / (sample_id + ".txt")).read_text(encoding="utf-8-sig").splitlines()
        lines = row["text_lines"]
        if len(labels) != len(lines):
            raise ValueError("YOLO/annotation line count mismatch: " + sample_id)
        with Image.open(image_path) as image:
            width, height = image.size
            image.load()
            for index, (label, line) in enumerate(zip(labels, lines)):
                fields = label.split()
                if len(fields) != 5 or fields[0] != "0":
                    raise ValueError("YOLO row must be class 0 plus four coordinates.")
                values = [float(value) for value in fields[1:]]
                if not all(math.isfinite(value) for value in values):
                    raise ValueError("Nonfinite YOLO coordinate.")
                x1, y1, x2, y2 = line["box"]
                if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                    raise ValueError("Invalid pixel box: " + sample_id)
                expected = [(x1 + x2) / (2 * width), (y1 + y2) / (2 * height),
                            (x2 - x1) / width, (y2 - y1) / height]
                error = max(abs(left - right) for left, right in zip(values, expected))
                max_yolo_error = max(max_yolo_error, error)
                if error > 0.0000011:
                    raise ValueError("YOLO box differs from the reviewed pixel box: " + sample_id)
                relative = f"ocr/crops/{split}/{sample_id}_{index:03d}.png"
                text = line["text"]
                if ocr[split].get(relative) != text:
                    raise ValueError("OCR crop text/annotation mismatch: " + sample_id)
                with Image.open(local_file(package, relative)) as crop:
                    reference = image.crop((x1, y1, x2, y2)).convert("RGB")
                    if crop.size != reference.size or crop.convert("RGB").tobytes() != reference.tobytes():
                        raise ValueError("OCR crop pixels differ from the reviewed line box: " + sample_id)
                seen_crops.add(relative)
                max_length = max(max_length, len(text))
                non_ascii += not text.isascii()
                over_length += len(text) > 100
                unsupported.update(set(text) - alphabet)
            counts[split]["images"] += 1
            counts[split]["text_lines"] += len(lines)
            counts[split]["ocr_crops"] += len(lines)
    for split, expected_images in (("train", 24), ("val", 6)):
        if counts[split]["images"] != expected_images or counts[split]["ocr_crops"] != len(ocr[split]):
            raise ValueError("Unexpected split/crop count: " + split)
        for key in ("images", "text_lines"):
            if counts[split][key] != manifest["counts"][split][key]:
                raise ValueError("Manifest count differs from actual contents: " + split)
    if seen_crops != set(ocr["train"]) | set(ocr["val"]) or unsupported or over_length:
        raise ValueError("Unmatched OCR crops or text unsupported by the proposed OCR configuration.")
    return {"scope": "legacy-v000-file-readability-only", "status": "readability_checks_passed",
        "archive": {"sha256": archive_hash, "bytes": archive_path.stat().st_size,
                    "matches_A_sha256": True, "members_verified_against_unpacked_files": len(members)},
        "counts": counts, "total_text_lines": sum(value["text_lines"] for value in counts.values()),
        "non_ascii_lines": non_ascii, "lines_over_100_characters": over_length,
        "maximum_line_characters": max_length, "unsupported_ocr_characters": len(unsupported),
        "maximum_normalized_yolo_rounding_error": max_yolo_error,
        "all_crop_pixels_and_text_match_annotations": True,
        "legacy_yolo_path": dataset_yaml.get("path"),
        "ds_r0_validation": "not_run_as_requested_legacy_format",
        "formal_training": "not_started_pending_final_snapshot_and_experiment_freeze",
        "missing_for_final_snapshot": ["snapshot.json", "samples.jsonl", "per-image bbox/legible/total_amount annotations",
                                       "120 blind candidate images", "final test manifest hash only"],
        "manifest_sha256": sha256_file(package / "manifest.json")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", default="b_cold_start_v000/b_cold_start_v000")
    parser.add_argument("--archive", default="b_cold_start_v000.zip")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    result = check_package(args.package, args.archive)
    write_json(args.out, result)
    resolved = {"path": Path(args.package).resolve().as_posix(), "train": "images/train", "val": "images/val", "names": {0: "text_line"}}
    resolved_path = Path(args.out).parent / "legacy-data.resolved.yaml"
    with resolved_path.open("x", encoding="utf-8") as stream:
        yaml.safe_dump(resolved, stream, allow_unicode=True)
    print(json.dumps(result, ensure_ascii=False, indent=2))
