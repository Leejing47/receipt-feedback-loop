"""Apply A's explicitly confirmed one-character RD1 revision to a new snapshot."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import read_json, read_jsonl, sha256_file, utc_now, write_json
from receipt_b.protocol import verify_training_snapshot

CONFIRMATION_COMMIT = "483d9b8a6b62c750b78beb9164394f7fe6d1f4a1"
CONFIRMATION_FILE = "docs/A_给B_0650行点号转写确认_v1.md"
VERSION = "ds-rd1-v1-dotfix1"


def main():
    source = ROOT / "data/snapshots/ds-rd1-v1"
    target = ROOT / "data/snapshots" / VERSION
    if target.exists():
        raise FileExistsError("Keep revisions immutable; the derived snapshot already exists.")
    assert sha256_file(source / "snapshot.json") == "53573ee3087d808fd74d5fc19de97d49adac59bc5aec64660b244bf32fb10a36"
    assert sha256_file(source / "samples.jsonl") == "fc9ea548c47f963a30f9ac9208aae4cf98708ea4df8326a0c7d2b5123ea64ab7"
    confirmation = subprocess.check_output(["git", "show", CONFIRMATION_COMMIT + ":" + CONFIRMATION_FILE])
    assert "U+002E" in confirmation.decode("utf-8") and "U+00B7" in confirmation.decode("utf-8")
    confirmation_sha = hashlib.sha256(confirmation).hexdigest()
    private = ROOT / "outputs/a_handoff/ds-rd1-v1"
    private.mkdir(parents=True, exist_ok=True)
    (private / "A_0650_confirmation_483d9b8.md").write_bytes(confirmation)
    before_files = {p.relative_to(source).as_posix(): sha256_file(p) for p in source.rglob("*") if p.is_file()}
    rows = read_jsonl(source / "samples.jsonl")
    row = next(row for row in rows if row["sample_id"] == "cord_train_0650")
    annotation_path = row["annotation_path"]
    original_bytes = (source / annotation_path).read_bytes()
    assert sha256_file(source / annotation_path) == row["annotation_sha256"]
    original = json.loads(original_bytes)
    line = next(line for line in original["lines"] if line["line_id"] == "7af1e20597e3")
    old = line["text"]
    assert line["legible"] is True and old.startswith("\u00b7") and old.count("\u00b7") == 1
    new = "." + old[1:]
    replacement = None
    for ascii_mode in (False, True):
        old_token = json.dumps(old, ensure_ascii=ascii_mode).encode("utf-8")
        new_token = json.dumps(new, ensure_ascii=ascii_mode).encode("utf-8")
        if original_bytes.count(old_token) == 1:
            replacement = original_bytes.replace(old_token, new_token, 1)
            break
    if replacement is None:
        raise ValueError("Cannot identify exactly one original JSON text token.")
    revised = json.loads(replacement)
    expected = json.loads(original_bytes)
    next(item for item in expected["lines"] if item["line_id"] == line["line_id"])["text"] = new
    assert revised == expected  # Geometry, legibility, all other lines and amount are unchanged.
    shutil.copytree(source, target)
    (target / annotation_path).write_bytes(replacement)
    new_annotation_sha = sha256_file(target / annotation_path)
    old_annotation_sha = row["annotation_sha256"]
    original_manifest = (source / "samples.jsonl").read_bytes()
    assert original_manifest.count(old_annotation_sha.encode("ascii")) == 1
    (target / "samples.jsonl").write_bytes(original_manifest.replace(old_annotation_sha.encode("ascii"), new_annotation_sha.encode("ascii"), 1))
    metadata = read_json(source / "snapshot.json")
    metadata.update({"dataset_version": VERSION, "revision_of": "ds-rd1-v1",
                     "revision_confirmation_commit": CONFIRMATION_COMMIT,
                     "revision_confirmation_document_sha256": confirmation_sha})
    write_json(target / "snapshot.json", metadata, overwrite=True)
    after_files = {p.relative_to(target).as_posix(): sha256_file(p) for p in target.rglob("*") if p.is_file()}
    changed = sorted(name for name in before_files if before_files[name] != after_files[name])
    assert changed == sorted([annotation_path, "samples.jsonl", "snapshot.json"])
    assert before_files == {p.relative_to(source).as_posix(): sha256_file(p) for p in source.rglob("*") if p.is_file()}
    protocol = read_json(ROOT / "artifacts/protocol.json")
    verify_training_snapshot(target / "snapshot.json", protocol, "RD", 1, [ROOT / "artifacts/selections/RD1.json"])
    audit = {"created_at": utc_now(), "dataset_version": VERSION, "revision_of": "ds-rd1-v1",
             "parent_version": metadata["parent_version"], "A_confirmation_commit": CONFIRMATION_COMMIT,
             "A_confirmation_document_sha256": confirmation_sha,
             "sample_id": row["sample_id"], "line_id": line["line_id"],
             "source_codepoint": "U+00B7", "target_codepoint": "U+002E", "changed_characters": 1,
             "only_one_text_value_changed": True, "geometry_legibility_and_amount_unchanged": True,
             "original_v1_all_files_unchanged": True,
             "snapshot_sha256": sha256_file(target / "snapshot.json"),
             "samples_sha256": sha256_file(target / "samples.jsonl"),
             "previous_annotation_sha256": old_annotation_sha, "revised_annotation_sha256": new_annotation_sha,
             "verified_file_count": len(after_files), "changed_files": changed,
             "fixed_validation_unchanged": True, "protocol_sha256": protocol["protocol_sha256"],
             "visual_text_accuracy_certified": False, "reported_high_confidence_lines_not_reread": 326,
             "actual_manual_seconds": None, "scope": "A-confirmed single-character transcription revision; no new human-certification claim"}
    write_json(ROOT / "artifacts/RD1/ascii-dot-revision.json", audit)
    print(json.dumps(audit, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
