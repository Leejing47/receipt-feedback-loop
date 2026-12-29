"""Package only the frozen R0 candidate images for C's feedback collection.

The public script contains no receipt truth. Its output stays under ignored
data/handoffs/ and must be transferred privately by the project members.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from local_label_studio import ROOT


SNAPSHOT = ROOT / "data" / "snapshots" / "ds-r0-v1"
SPLIT = ROOT / "docs" / "data" / "split_v1.json"
TARGET = ROOT / "data" / "handoffs" / "a_to_c_pool_v1"
ZIP = TARGET.with_suffix(".zip")
AUDIT = TARGET.with_suffix(".audit.json")
FORBIDDEN = {"annotation_path", "annotation_sha256", "lines", "labels",
             "text", "total_amount", "ground_truth"}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    if TARGET.exists() or ZIP.exists() or AUDIT.exists():
        raise FileExistsError("Refusing to overwrite an A-to-C pool handoff")
    snapshot_meta = json.loads((SNAPSHOT / "snapshot.json").read_text(encoding="utf-8"))
    if snapshot_meta["dataset_version"] != "ds-r0-v1":
        raise ValueError("Wrong source snapshot")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (SNAPSHOT / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    pool = [row for row in rows if row["usage"] == "pool"]
    planned = set(split["candidate_pool"])
    if (len(rows) != 150 or len(pool) != 120 or len(planned) != 120 or
            {row["sample_id"] for row in pool} != planned):
        raise ValueError("The frozen R0 pool identity/count changed")
    manifest = []
    staged = []
    for row in sorted(pool, key=lambda item: item["sample_id"]):
        sample_id = row["sample_id"]
        image_rel = f"images/{sample_id}.png"
        if row["image_path"] != image_rel or FORBIDDEN & row.keys():
            raise ValueError(f"Unsafe pool entry: {sample_id}")
        image_source = SNAPSHOT / image_rel
        if sha256(image_source) != row["image_sha256"]:
            raise ValueError(f"Pool image changed: {sample_id}")
        manifest.append({"sample_id": sample_id, "image_path": image_rel,
                         "image_sha256": row["image_sha256"]})
        staged.append((image_source, image_rel))
    TARGET.mkdir(parents=True)
    for source, relative in staged:
        destination = TARGET / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        if sha256(destination) != sha256(source):
            raise ValueError(f"Copied image changed: {relative}")
    manifest_file = TARGET / "pool_images.jsonl"
    manifest_file.write_bytes("".join(json.dumps(row, ensure_ascii=False) + "\n"
                                      for row in manifest).encode("utf-8"))
    files = [manifest_file, *(TARGET / relative for _, relative in staged)]
    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(files):
            info = zipfile.ZipInfo(path.relative_to(TARGET).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    with zipfile.ZipFile(ZIP) as archive:
        expected_files = {path.relative_to(TARGET).as_posix() for path in files}
        if set(archive.namelist()) != expected_files or archive.testzip() is not None:
            raise ValueError("ZIP contents or CRC check failed")
    audit = {"source_dataset_version": "ds-r0-v1", "count": len(manifest),
             "source_samples_sha256": sha256(SNAPSHOT / "samples.jsonl"),
             "manifest_sha256": sha256(manifest_file), "zip_sha256": sha256(ZIP),
             "zip_bytes": ZIP.stat().st_size, "zip_entries": len(files),
             "scope": "pool images plus sample_id/image_path/image_sha256 only"}
    AUDIT.write_bytes((json.dumps(audit, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(audit, ensure_ascii=False))


if __name__ == "__main__":
    main()
