"""Accept A's reviewed snapshots; never open candidate annotations."""

import re
from collections import Counter
from pathlib import Path

from PIL import Image

from .io import digest, finite_number, local_file, read_json, read_jsonl, sha256_file

HASH = re.compile(r"^[0-9a-f]{64}$")
POOL_FORBIDDEN = {"annotation_path", "annotation_sha256", "lines", "labels",
                  "text", "total_amount", "ground_truth"}


def validate_annotation(annotation, width, height, sample_id="single-sample"):
    if not isinstance(annotation, dict):
        raise ValueError("Reviewed annotation must be a JSON object: " + sample_id)
    lines = annotation.get("lines")
    if not isinstance(lines, list) or not lines:
        raise ValueError("Reviewed receipt must contain text_line boxes: " + sample_id)
    line_ids = set()
    for line in lines:
        if not isinstance(line, dict):
            raise ValueError("Each text line must be a JSON object.")
        line_id = line.get("line_id")
        if not isinstance(line_id, str) or not line_id or line_id in line_ids:
            raise ValueError("Missing/duplicate line_id: " + sample_id)
        line_ids.add(line_id)
        box = line.get("bbox")
        if not isinstance(box, list) or len(box) != 4:
            raise ValueError("bbox must be pixel [x1,y1,x2,y2].")
        x1, y1, x2, y2 = [finite_number(v, "bbox") for v in box]
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Out-of-bounds or zero-area box: " + sample_id)
        if not isinstance(line.get("legible"), bool):
            raise ValueError("legible must be an explicit boolean.")
        if not isinstance(line.get("text"), str):
            raise ValueError("line text must be a string.")
        if line["legible"] and not line["text"]:
            raise ValueError("Legible line has empty text: " + sample_id)
        if any(character in line["text"] for character in "\n\r\t"):
            raise ValueError("One line must not contain tab/newline characters.")
    if "total_amount" not in annotation:
        raise ValueError("Explicit total_amount is required; use null for genuinely unknown truth.")
    amount = annotation["total_amount"]
    if amount is not None and (not isinstance(amount, str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", amount)):
        raise ValueError("total_amount truth must be an ungrouped decimal string or null, never a float.")
    legible = sum(line["legible"] for line in lines)
    return {"detection_boxes": len(lines), "legible_lines": legible,
            "unreadable_lines": len(lines) - legible, "amount_truth_available": amount is not None}


def validate_reviewed_sample(image_path, annotation_path):
    with Image.open(image_path) as image:
        width, height = image.size
        image.verify()
    stats = validate_annotation(read_json(annotation_path), width, height)
    return {"scope": "single-reviewed-sample-format-only", "status": "format_valid",
            "width": width, "height": height, "image_sha256": sha256_file(image_path),
            "annotation_sha256": sha256_file(annotation_path), **stats}


def validate_snapshot(snapshot_path, allow_test=False):
    snapshot_path = Path(snapshot_path).resolve()
    metadata = read_json(snapshot_path)
    if metadata.get("schema_version") != "receipt-dataset-v1":
        raise ValueError("Snapshot schema_version must be receipt-dataset-v1.")
    for key in ("dataset_version", "source_revision", "label_schema_version",
                "locked_test_sha256", "samples_file"):
        if not isinstance(metadata.get(key), str) or not metadata[key]:
            raise ValueError("Missing snapshot metadata: " + key)
    if not re.fullmatch(r"[0-9a-f]{40}", metadata["source_revision"]):
        raise ValueError("source_revision must be a fixed dataset commit, not main/latest.")
    if metadata["label_schema_version"] != "text_line-v1":
        raise ValueError("Only the frozen single-class text_line-v1 schema is supported.")
    if not HASH.fullmatch(metadata["locked_test_sha256"]):
        raise ValueError("Invalid locked_test_sha256 supplied by A.")
    manifest = local_file(snapshot_path.parent, metadata["samples_file"])
    rows = read_jsonl(manifest)
    if not rows:
        raise ValueError("Empty sample manifest.")
    ids, image_hashes, groups = set(), set(), {}
    for row in rows:
        sample_id = row.get("sample_id")
        if not isinstance(sample_id, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", sample_id):
            raise ValueError("sample_id must be a portable nonempty ID.")
        if sample_id in ids:
            raise ValueError("Duplicate sample_id: " + sample_id)
        ids.add(sample_id)
        usage = row.get("usage")
        if usage not in ({"test"} if allow_test else {"train", "val", "pool"}):
            raise ValueError("Disallowed split, including premature test access: " + str(usage))
        if row.get("original_split") != ("test" if allow_test else "train"):
            raise ValueError("Unexpected original split: " + sample_id)
        if not row.get("source") or not row.get("group_id"):
            raise ValueError("source and group_id are required: " + sample_id)
        previous_usage = groups.setdefault(row["group_id"], usage)
        if previous_usage != usage:
            raise ValueError("Same receipt group crosses splits: " + row["group_id"])
        if usage == "pool" and POOL_FORBIDDEN.intersection(row):
            raise ValueError("Candidate manifest exposes truth fields: " + sample_id)
        image_path = local_file(snapshot_path.parent, row.get("image_path"))
        image_hash = sha256_file(image_path)
        if row.get("image_sha256") != image_hash:
            raise ValueError("Image hash mismatch: " + sample_id)
        if image_hash in image_hashes:
            raise ValueError("Duplicate image content: " + sample_id)
        image_hashes.add(image_hash)
        with Image.open(image_path) as image:
            width, height = image.size
            image.verify()
        if usage != "pool":
            annotation_path = local_file(snapshot_path.parent, row.get("annotation_path"))
            if row.get("annotation_sha256") != sha256_file(annotation_path):
                raise ValueError("Annotation hash mismatch: " + sample_id)
            validate_annotation(read_json(annotation_path), width, height, sample_id)
    return metadata, rows


def row_fingerprint(row):
    return {key: row.get(key) for key in
            ("sample_id", "group_id", "source", "original_split", "image_sha256", "annotation_sha256")}


def split_fingerprint(rows, split):
    return digest(sorted((row_fingerprint(row) for row in rows if row["usage"] == split),
                         key=lambda row: row["sample_id"]))


def snapshot_summary(snapshot_path):
    metadata, rows = validate_snapshot(snapshot_path)
    return {"dataset_version": metadata["dataset_version"], "counts": dict(Counter(r["usage"] for r in rows)),
            "validation_sha256": split_fingerprint(rows, "val"),
            "locked_test_sha256": metadata["locked_test_sha256"], "status": "validated"}
