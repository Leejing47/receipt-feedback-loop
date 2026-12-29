"""Isolated synthetic probe of C 6ed5b16's queue-based feedback export.

Reads reviewed C storage code without changing/checking out C's branch. Results
are software contract checks, never real feedback or an experiment protocol.
Exit 2 means a contract issue was reproduced; exit 0 means no issue observed.
If C changes the exporter to an event log, retest that real endpoint separately.
"""

import argparse
import copy
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import digest, sha256_file, write_json, write_jsonl
from receipt_b.selection import freeze_selection


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--storage", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=False)
    storage_path = Path(args.storage)
    spec = importlib.util.spec_from_file_location("c_review_storage", storage_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pool = [{"sample_id": f"SYNTHETIC-{index:03d}", "image_sha256": digest({"synthetic_index": index})}
            for index in range(21)]
    lock = {"scope": "SYNTHETIC_CONTRACT_PROBE_NOT_FORMAL", "pool": pool,
            "config": {"strategy_branch": "FB", "round_budget": 20, "seed": 2026}}
    lock["protocol_sha256"] = digest(lock)

    def event(index, sample=None):
        sample = sample or pool[index]
        return {"feedback_id": f"SYNTHETIC-f-{index}", "prediction_id": f"SYNTHETIC-p-{index}",
                "idempotency_key": f"SYNTHETIC-k-{index}", "sample_id": sample["sample_id"],
                "image_sha256": sample["image_sha256"], "model_version": "R0",
                "protocol_sha256": lock["protocol_sha256"], "deployment_id": "SYNTHETIC-deployment",
                "error_type": "wrong_text", "corrected_text": "SYNTHETIC correction", "priority": 50,
                "created_at": "2026-12-25T00:00:00+00:00", "correct": False, "backend": "torch", "threshold": 0.25}

    initial = event(0)
    base_store = module.Storage(output / "base_retry.sqlite3")
    base_store.insert_feedback(initial)
    base_retry, base_meta = base_store.insert_feedback(copy.deepcopy(initial))
    base_ok = base_meta["duplicate"] and base_retry["report_count"] == 1 and base_retry["duplicate_count"] == 1

    merged_store = module.Storage(output / "merged_retry.sqlite3")
    merged_store.insert_feedback(initial)
    second = event(1, pool[0])
    merged_store.insert_feedback(second)
    merged_retry, merged_meta = merged_store.insert_feedback(copy.deepcopy(second))
    merged_ok = merged_meta["duplicate"] and merged_retry["report_count"] == 2 and merged_retry["duplicate_count"] == 1

    queue_store = module.Storage(output / "ranking.sqlite3")
    raw_events = [event(index) for index in range(21)]
    for item in raw_events:
        queue_store.insert_feedback(item)
    extra = event(100, pool[20])
    queue_store.insert_feedback(extra)
    raw_events.append(extra)
    # At reviewed C revision 6ed5b16, /feedback/export exports storage.queue().
    # All B-required fields are already present in those persisted queue rows.
    queue_rows = queue_store.queue()
    write_jsonl(output / "SYNTHETIC_queue_export.jsonl", queue_rows)
    write_jsonl(output / "SYNTHETIC_raw_events.jsonl", raw_events)
    aggregate = freeze_selection(lock, "FB", 1, [], output / "SYNTHETIC_queue_selection.json",
                                 events=output / "SYNTHETIC_queue_export.jsonl")
    raw = freeze_selection(lock, "FB", 1, [], output / "SYNTHETIC_raw_selection.json",
                           events=output / "SYNTHETIC_raw_events.jsonl")
    queue_count = next(item["report_count"] for item in queue_rows if item["sample_id"] == pool[20]["sample_id"])
    ranking_ok = aggregate["selected_ids"] == raw["selected_ids"]
    result = {"scope": "isolated synthetic contract reproduction; no actual candidate/test/feedback data",
              "reviewed_c_commit": "6ed5b16d1b4c85d8b7dfe4ddfe974028a14c2b20",
              "storage_source_sha256": sha256_file(storage_path),
              "original_key_retry": {"passed": bool(base_ok), "report_count": base_retry["report_count"],
                                     "duplicate_count": base_retry["duplicate_count"]},
              "merged_key_retry": {"passed": bool(merged_ok), "expected_report_count": 2,
                                   "expected_duplicate_count": 1, "actual_report_count": merged_retry["report_count"],
                                   "actual_duplicate_count": merged_retry["duplicate_count"], "actual_meta": merged_meta},
              "queue_export_vs_raw_events": {"compatible": ranking_ok, "queue_rows": len(queue_rows),
                    "raw_events": len(raw_events), "merged_sample_report_count": queue_count,
                    "merged_sample_selected_from_queue": pool[20]["sample_id"] in aggregate["selected_ids"],
                    "merged_sample_selected_from_raw": pool[20]["sample_id"] in raw["selected_ids"],
                    "queue_first_selected": aggregate["selected_ids"][0], "raw_first_selected": raw["selected_ids"][0]},
              "status": "compatible" if merged_ok and ranking_ok else "needs_C_changes",
              "limitation": "Pinned queue exporter only. A future event-log exporter requires endpoint retesting. Synthetic files never enter the experiment ledger."}
    write_json(output / "contract-review.json", result)
    print(json.dumps(result, indent=2))
    return 0 if result["status"] == "compatible" else 2


if __name__ == "__main__":
    raise SystemExit(main())
