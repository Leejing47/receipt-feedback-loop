"""Release A's R0 train/val/pool package with the already frozen test lock.

The test contents stay in A's ignored local folder and are not copied into
this package. B receives only its locked-test digest until final evaluation.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from local_label_studio import ROOT


CANDIDATE = ROOT / "data" / "snapshots" / "ds-r0-v1-pending-test-lock"
TEST = ROOT / "data" / "snapshots" / "locked-test-v1"
TARGET = ROOT / "data" / "snapshots" / "ds-r0-v1"
ZIP = ROOT / "data" / "snapshots" / "ds-r0-v1.zip"


def digest(path: Path) -> str:
    sha = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def main() -> None:
    if TARGET.exists() or ZIP.exists():
        raise FileExistsError("Refusing to overwrite an R0 release")
    candidate_status = json.loads((CANDIDATE / "BUILD_STATUS.json").read_text(encoding="utf-8"))
    if candidate_status["status"] != "pending_locked_test_hash_not_final":
        raise ValueError("Unexpected candidate status")
    if digest(CANDIDATE / "samples.jsonl") != candidate_status["samples_sha256"]:
        raise ValueError("Candidate manifest changed")
    locked_hash = digest(TEST / "samples.jsonl")
    test_metadata = json.loads((TEST / "snapshot.json").read_text(encoding="utf-8"))
    if test_metadata["locked_test_sha256"] != locked_hash:
        raise ValueError("Frozen test lock changed")
    source_rows = [json.loads(line) for line in (CANDIDATE / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    if len(source_rows) != 150 or {
        usage: sum(row["usage"] == usage for row in source_rows)
        for usage in ("train", "val", "pool")
    } != {"train": 24, "val": 6, "pool": 120}:
        raise ValueError("Unexpected R0 sample counts")
    if len({row["sample_id"] for row in source_rows}) != 150:
        raise ValueError("Duplicate R0 sample ID")
    for row in source_rows:
        image_path = CANDIDATE / row["image_path"]
        if digest(image_path) != row["image_sha256"]:
            raise ValueError(f"Changed R0 image: {row['sample_id']}")
        if row["usage"] == "pool":
            if any(key in row for key in ("annotation_path", "annotation_sha256", "lines", "text", "total_amount")):
                raise ValueError(f"Pool truth leaked: {row['sample_id']}")
        else:
            annotation_path = CANDIDATE / row["annotation_path"]
            if digest(annotation_path) != row["annotation_sha256"]:
                raise ValueError(f"Changed R0 annotation: {row['sample_id']}")
    shutil.copytree(CANDIDATE, TARGET)
    (TARGET / "BUILD_STATUS.json").unlink()
    snapshot = {
        "schema_version": "receipt-dataset-v1",
        "dataset_version": "ds-r0-v1",
        "parent_version": None,
        "source_revision": candidate_status["source_revision"],
        "label_schema_version": "text_line-v1",
        "locked_test_sha256": locked_hash,
        "samples_file": "samples.jsonl",
    }
    (TARGET / "snapshot.json").write_bytes((json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    # ZIP entries use stable relative paths and timestamps for repeatable digest.
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(path for path in TARGET.rglob("*") if path.is_file()):
            info = zipfile.ZipInfo(path.relative_to(TARGET).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    print(json.dumps({"snapshot": str(TARGET), "samples_sha256": digest(TARGET / "samples.jsonl"),
                      "locked_test_sha256": locked_hash, "zip": str(ZIP),
                      "zip_sha256": digest(ZIP), "zip_bytes": ZIP.stat().st_size}, ensure_ascii=False))


if __name__ == "__main__":
    main()
