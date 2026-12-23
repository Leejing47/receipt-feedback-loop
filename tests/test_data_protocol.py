import copy

import pytest

from receipt_b.dataset import snapshot_summary, validate_snapshot
from receipt_b.io import read_json, write_json, write_jsonl
from receipt_b.protocol import verify_lock, verify_training_snapshot


def rewrite_rows(snapshot, rows):
    metadata = read_json(snapshot)
    target = snapshot.parent / metadata["samples_file"]
    target.unlink()
    write_jsonl(target, rows)


def test_initial_counts_and_cold_start(sample_snapshot, protocol):
    snapshot, _ = sample_snapshot
    assert snapshot_summary(snapshot)["counts"] == {"train": 24, "val": 6, "pool": 120}
    assert verify_training_snapshot(snapshot, protocol, "R0", 0, [])[0]["dataset_version"].startswith("SYNTHETIC")


def test_candidate_truth_is_rejected_without_opening_it(sample_snapshot):
    snapshot, rows = sample_snapshot
    rows[30]["annotation_path"] = "nonexistent_secret_truth.json"
    rewrite_rows(snapshot, rows)
    with pytest.raises(ValueError, match="exposes truth"):
        validate_snapshot(snapshot)


def test_group_leakage_is_rejected(sample_snapshot):
    snapshot, rows = sample_snapshot
    rows[24]["group_id"] = rows[0]["group_id"]
    rewrite_rows(snapshot, rows)
    with pytest.raises(ValueError, match="crosses splits"):
        validate_snapshot(snapshot)


def test_image_tampering_is_rejected(sample_snapshot):
    snapshot, rows = sample_snapshot
    (snapshot.parent / rows[0]["image_path"]).write_bytes(b"changed image")
    with pytest.raises(ValueError, match="Image hash mismatch"):
        validate_snapshot(snapshot)


def test_manifest_path_cannot_escape_snapshot(sample_snapshot):
    snapshot, _ = sample_snapshot
    metadata = read_json(snapshot)
    metadata["samples_file"] = "../outside.jsonl"
    write_json(snapshot, metadata, overwrite=True)
    with pytest.raises(ValueError, match="escapes"):
        validate_snapshot(snapshot)


def test_protocol_edits_invalidate_lock(protocol):
    tampered = copy.deepcopy(protocol)
    tampered["config"]["seed"] = 1
    with pytest.raises(ValueError, match="changed after freezing"):
        verify_lock(tampered)


def test_undeclared_training_sample_is_rejected(sample_snapshot, protocol):
    snapshot, _ = sample_snapshot
    with pytest.raises(ValueError, match="every prior selection"):
        verify_training_snapshot(snapshot, protocol, "FB", 1, [])


def test_test_rows_are_not_accepted_as_training_input(sample_snapshot):
    snapshot, rows = sample_snapshot
    rows[0]["usage"] = "test"
    rewrite_rows(snapshot, rows)
    with pytest.raises(ValueError, match="premature test access"):
        validate_snapshot(snapshot)
