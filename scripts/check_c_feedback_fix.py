"""Verify C's raw-event fix with isolated storage and the original synthetic export.

The original Mock export is retained and rejected for formal FB. A separately
named synthetic copy supplies test-only model/protocol identities for ranking.
No real feedback, training protocol or test truth is created or read.
"""

import argparse
import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import digest, read_jsonl, sha256_file, write_json, write_jsonl
from receipt_b.selection import freeze_selection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage", required=True)
    parser.add_argument("--sample", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=False)
    original_hash = sha256_file(args.sample)
    if original_hash != "032c86f3584d1ce7603d3d6f7a062238b9b58a6c995c6b6f6ba6fcc52af9ed7c":
        raise ValueError("The sample differs from C's reported original SHA256.")
    original = read_jsonl(args.sample)
    assert len(original) == 22 and len({row["sample_id"] for row in original}) == 21
    assert len({row["image_sha256"] for row in original}) == 21
    assert len({row["feedback_id"] for row in original}) == 22
    assert len({row["idempotency_key"] for row in original}) == 22
    assert all(row["model_version"] == "R0-mock" and row["protocol_sha256"] is None and not row["correct"] for row in original)
    pool = [{"sample_id": sample_id, "image_sha256": next(row["image_sha256"] for row in original if row["sample_id"] == sample_id)}
            for sample_id in sorted({row["sample_id"] for row in original})]
    lock = {"scope": "SYNTHETIC_CONTRACT_TEST_ONLY", "pool": pool,
            "config": {"strategy_branch": "FB", "round_budget": 20, "seed": 2026}}
    lock["protocol_sha256"] = digest(lock)
    rejected = False
    try:
        freeze_selection(lock, "FB", 1, [], output / "must_not_be_created.json", events=args.sample)
    except ValueError as error:
        rejected = "protocol_sha256" in str(error)
    assert rejected and not (output / "must_not_be_created.json").exists()
    synthetic = copy.deepcopy(original)
    for row in synthetic:
        row.update({"model_version": "R0", "protocol_sha256": lock["protocol_sha256"],
                    "scope": "SYNTHETIC_IDENTITY_SUBSTITUTION_FOR_SOFTWARE_TEST_ONLY"})
    fixture_path = output / "SYNTHETIC_reader_fixture.jsonl"
    write_jsonl(fixture_path, synthetic)
    selection = freeze_selection(lock, "FB", 1, [], output / "SYNTHETIC_selection.json", events=fixture_path)
    assert selection["selected_ids"][0] == "cand_20"
    assert selection["reasons"]["cand_20"]["independent_event_count"] == 2
    spec = importlib.util.spec_from_file_location("c_fixed_storage_review", args.storage)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    storage = module.Storage(output / "SYNTHETIC_storage.sqlite3")

    def event(number, **changes):
        row = {"feedback_id": f"SYNTHETIC-f-{number}", "prediction_id": f"SYNTHETIC-p-{number}",
               "idempotency_key": f"SYNTHETIC-k-{number}", "sample_id": "SYNTHETIC-image",
               "image_sha256": "a" * 64, "model_version": "R0", "protocol_sha256": lock["protocol_sha256"],
               "deployment_id": "SYNTHETIC-deployment", "bundle_sha256": "b" * 64,
               "error_type": "wrong_text", "corrected_text": "SYNTHETIC correction", "priority": 50,
               "created_at": "2026-12-25T00:00:00+00:00", "correct": False, "backend": "torch", "threshold": 0.25}
        row.update(changes)
        return row

    storage.insert_feedback(event(1))
    storage.insert_feedback(event(2))
    retried, meta = storage.insert_feedback(event(2))
    assert retried["report_count"] == 2 and retried["duplicate_count"] == 1
    assert meta["duplicate"] and not meta["merged"]
    events = storage.list_feedback_events()
    assert len(events) == 2 and len({row["event_id"] for row in events}) == 2
    assert len({row["queue_feedback_id"] for row in events}) == 1
    assert sorted(row["retry_count"] for row in events) == [0, 1]
    storage.insert_feedback(event(3, correct=True))
    storage.insert_feedback(event(4, model_version="RD1"))
    storage.insert_feedback(event(5, model_version="R0-mock", protocol_sha256=None))
    storage.insert_feedback(event(6, protocol_sha256="f" * 64))
    filtered = storage.list_feedback_events(model_version="R0", protocol_sha256=lock["protocol_sha256"], official_only=True)
    assert len(filtered) == 2 and all(not row["correct"] for row in filtered)
    assert len(storage.list_feedback_events(model_version="R0", protocol_sha256=lock["protocol_sha256"], include_correct=True)) == 3
    assert storage.list_feedback_events(model_version="R0-mock", official_only=True) == []
    conflicts = module.Storage(output / "SYNTHETIC_conflicts.sqlite3")
    conflicts.insert_feedback(event(1))
    conflict_row, _ = conflicts.insert_feedback(event(2, corrected_text="DIFFERENT synthetic correction"))
    recorded = conflicts.list_conflicts(conflict_row["feedback_id"])
    assert len(conflicts.list_feedback_events()) == 2 and len(recorded) == 1
    assert recorded[0]["event_id"] == "SYNTHETIC-f-2"
    assert sha256_file(args.sample) == original_hash
    result = {"status": "passed", "scope": "isolated synthetic contract verification; not formal feedback",
              "reviewed_c_fix_commit": "04fcfd6f8a6f8458e34843a4931d990ba137ace1",
              "original_export_sha256": original_hash, "original_mock_export_unchanged": True,
              "original_mock_export_rejected_for_formal_FB": True,
              "sample_raw_events": 22, "sample_distinct_images": 21,
              "synthetic_rank_first": selection["selected_ids"][0], "independent_events_for_first": 2,
              "merged_retry": {"report_count": retried["report_count"], "duplicate_count": retried["duplicate_count"],
                               "raw_events": len(events), "duplicate": meta["duplicate"]},
              "correct_version_protocol_and_official_filters_passed": True, "conflict_event_trace_passed": True,
              "B_reader_requires_report_count": False,
              "limitation": "Storage methods and original returned JSONL tested; this does not claim a rerun of C's nine HTTP service tests or create a real protocol."}
    write_json(output / "fix-acceptance.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
