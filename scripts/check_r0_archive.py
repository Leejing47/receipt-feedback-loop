"""Verify an R0 ZIP and compare every member with an already validated directory.

No extraction is performed. Only an exact train/val/pool file set is read.
"""

import argparse
import hashlib
import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import read_jsonl, sha256_file, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--snapshot-dir", required=True)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--expected-bytes", required=True, type=int)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    archive, directory = Path(args.archive), Path(args.snapshot_dir).resolve()
    actual_hash = sha256_file(archive)
    if archive.stat().st_size != args.expected_bytes or actual_hash != args.expected_sha256:
        raise ValueError("Archive size or SHA256 differs from the A handoff.")
    expected = {"snapshot.json", "samples.jsonl"}
    rows = read_jsonl(directory / "samples.jsonl")
    if len(rows) != 150 or any(row["usage"] not in {"train", "val", "pool"} for row in rows):
        raise ValueError("Only the 150-image R0 handoff is authorized here.")
    for row in rows:
        expected.add(row["image_path"])
        if row["usage"] != "pool":
            expected.add(row["annotation_path"])
    with zipfile.ZipFile(archive) as opened:
        members = [entry for entry in opened.infolist() if not entry.is_dir()]
        anchors = [entry.filename for entry in members if entry.filename.split("/")[-1] == "snapshot.json"]
        if len(anchors) != 1:
            raise ValueError("ZIP must contain exactly one snapshot.json.")
        prefix = anchors[0][:-len("snapshot.json")]
        if any(not entry.filename.startswith(prefix) for entry in members):
            raise ValueError("ZIP has files outside its snapshot directory.")
        normalized = [entry.filename[len(prefix):] for entry in members]
        if len(normalized) != len(set(normalized)) or set(normalized) != expected:
            raise ValueError("ZIP file set differs from the authorized R0 manifest; no member data opened.")
        for relative, entry in zip(normalized, members):
            local = (directory / relative).resolve()
            if directory not in local.parents or not local.is_file():
                raise ValueError("Invalid local snapshot path.")
            digest = hashlib.sha256()
            with opened.open(entry) as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != sha256_file(local):
                raise ValueError("ZIP member differs from the validated directory: " + relative)
    result = {"status": "archive_and_all_members_match", "archive_bytes": archive.stat().st_size,
              "archive_sha256": actual_hash, "expected_sha256_matches": True,
              "files_compared": len(expected), "manifest_sha256": sha256_file(directory / "samples.jsonl"),
              "scope": "R0 train/val/pool only; no test images, labels, manifest or amount table received/read"}
    write_json(args.out, result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
