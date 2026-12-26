"""Validate C's private event/prediction handoff without exposing receipt text."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def index_unique(rows, field):
    values = [row[field] for row in rows]
    require(all(isinstance(value, str) and value for value in values), "Invalid " + field)
    require(len(set(values)) == len(values), "Duplicate " + field)
    return dict(zip(values, rows))


def validate(args):
    sys.path.insert(0, str(Path(args.training_root).resolve()))
    from PIL import Image
    import numpy as np
    from receipt_b.bundle import verify_bundle
    from receipt_b.evaluation import admission_check
    from receipt_b.postprocess import extract_total
    from receipt_b.protocol import verify_lock

    delivery = Path(args.delivery).resolve()
    protocol = read(Path(args.protocol))
    verify_lock(protocol)
    require(subprocess.check_output(["git", "-C", args.training_root, "rev-parse", "HEAD"],
                                    text=True).strip() == protocol["code_commit"], "Frozen source differs")
    bundle = verify_bundle(args.bundle)
    require(bundle["model_version"] == "R0", "Expected the first FB round's R0")
    require(bundle["protocol_sha256"] == protocol["protocol_sha256"], "Bundle/protocol mismatch")
    identities = {"model_version": "R0", "protocol_sha256": protocol["protocol_sha256"],
                  "bundle_sha256": bundle["bundle_sha256"]}

    expected_files = {}
    for line in (delivery / "SHA256SUMS.txt").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        checksum, name = line.split(None, 1)
        name = name.lstrip("*")
        path = (delivery / name).resolve()
        require(delivery in path.parents, "Checksum path escapes delivery")
        require(name not in expected_files, "Repeated checksum entry")
        require(sha(path) == checksum.lower(), "Checksum mismatch: " + name)
        expected_files[name] = checksum.lower()
    actual_files = {p.relative_to(delivery).as_posix() for p in delivery.rglob("*") if p.is_file()}
    require(actual_files == set(expected_files) | {"SHA256SUMS.txt"}, "Unlisted or missing delivery files")

    events_path = delivery / "R0_official_events.jsonl"
    predictions_path = delivery / "R0_official_predictions.jsonl"
    map_path = delivery / "R0_image_digest_map.jsonl"
    events, predictions, image_map = lines(events_path), lines(predictions_path), lines(map_path)
    batch = read(delivery / "batch_summary.json")
    require(len(events) == batch["events"] and len(predictions) == batch["predictions"], "Batch counts differ")
    require(sha(events_path) == batch["events_sha256"] and sha(predictions_path) == batch["predictions_sha256"],
            "Batch file digests differ")
    require(sha(map_path) == batch["image_map_sha256"], "Image map digest differs")
    require(events_path.stat().st_size == batch["events_bytes"], "Event byte count differs")
    require(predictions_path.stat().st_size == batch["predictions_bytes"], "Prediction byte count differs")
    event_index = index_unique(events, "feedback_id")
    index_unique(events, "idempotency_key")
    event_predictions = index_unique(events, "prediction_id")
    index_unique(events, "sample_id")
    prediction_index = index_unique(predictions, "prediction_id")
    map_index = index_unique(image_map, "sample_id")
    require(set(event_predictions) == set(prediction_index), "Predictions do not match events one-to-one")
    require(set(map_index) == {event["sample_id"] for event in events}, "Image map sample mismatch")
    require(len(events) >= protocol["config"]["round_budget"], "Fewer than 20 distinct feedback samples")

    snapshot = Path(args.snapshot).resolve()
    meta = read(snapshot)
    rows = lines(snapshot.parent / meta["samples_file"])
    pool_rows = {row["sample_id"]: row for row in rows if row["usage"] == "pool"}
    frozen_pool = {row["sample_id"]: row for row in protocol["pool"]}
    threshold = protocol["config"]["inference"]["confidence"]
    timestamps, same_text = [], []
    for event in events:
        sample = event["sample_id"]
        require(sample in pool_rows and sample in frozen_pool, "Non-pool feedback sample: " + sample)
        prediction, mapping = prediction_index[event["prediction_id"]], map_index[sample]
        image_path = snapshot.parent / pool_rows[sample]["image_path"]
        image_sha = sha(image_path)
        require(image_sha == frozen_pool[sample]["image_sha256"], "Local pool image changed: " + sample)
        with Image.open(image_path) as image:
            width, height = image.size
        for item in (event, prediction, mapping):
            for field, value in identities.items():
                require(item[field] == value, "Wrong " + field + ": " + sample)
            require(item["sample_id"] == sample and item["image_sha256"] == image_sha,
                    "Image identity mismatch: " + sample)
        require(mapping["feedback_id"] == event["feedback_id"] and
                mapping["prediction_id"] == event["prediction_id"], "Map event identity mismatch")
        require(mapping["error_type"] == event["error_type"] and
                mapping["corrected_text"] == event["corrected_text"], "Map correction mismatch")
        require(prediction["prediction_id"] == event["prediction_id"], "Prediction identity mismatch")
        require(prediction["width"] == mapping["width"] == width and
                prediction["height"] == mapping["height"] == height, "Image dimensions differ: " + sample)
        require(event["correct"] is False and event["review_status"] == "pending", "Not a pending error event")
        require(event["error_type"] in {"total_amount", "wrong_text", "missing_box", "wrong_box"}, "Unknown error type")
        require(isinstance(event["corrected_text"], str) and event["corrected_text"], "Empty correction")
        timestamp = datetime.fromisoformat(event["created_at"].replace("Z", "+00:00"))
        require(timestamp.tzinfo is not None, "Feedback timestamp has no timezone")
        timestamps.append(timestamp)
        for item in (event, prediction):
            require(item["backend"] == "torch" and item["confidence_threshold"] == threshold,
                    "Feedback backend/threshold differs")
        require(event["deployment_id"] == prediction["deployment_id"], "Prediction/deployment mismatch")
        require(prediction["artifact_purpose"] == "formal_experiment", "Mock/integration prediction")
        require(prediction["postprocess_version"] == protocol["config"]["postprocess_version"], "Changed amount rules")
        line_ids = []
        for line in prediction["lines"]:
            box = line["bbox"]
            require(len(box) == 4 and all(math.isfinite(float(x)) for x in box), "Invalid box")
            require(-0.001 <= box[0] < box[2] <= width + 0.001 and
                    -0.001 <= box[1] < box[3] <= height + 0.001, "Box outside image")
            for field in ("det_confidence", "rec_confidence"):
                require(math.isfinite(float(line[field])) and 0 <= line[field] <= 1, "Invalid confidence")
            require(line["det_confidence"] >= threshold - 1e-8, "Prediction below declared threshold")
            require(isinstance(line["text"], str), "Invalid prediction text")
            line_ids.append(line["line_id"])
        require(len(line_ids) == len(set(line_ids)), "Repeated prediction line ID")
        calculated = extract_total(prediction["lines"])
        require(calculated["total_amount"] == prediction["total_amount"], "Saved total does not match saved lines")
        require(calculated["total_source_line_ids"] == prediction["total_source_line_ids"], "Amount line provenance differs")
        if event["error_type"] == "total_amount":
            require(re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", event["corrected_text"]), "Invalid amount correction")
            require(prediction["total_amount"] is None or
                    Decimal(str(prediction["total_amount"])) != Decimal(event["corrected_text"]),
                    "Amount feedback correction equals saved prediction")
        elif event["error_type"] == "wrong_text":
            if any(line["text"] == event["corrected_text"] for line in prediction["lines"]):
                same_text.append(sample)

    identity = read(delivery / "R0_runtime_identity.json")
    require(identity["health"]["experiment_mode"] is True and identity["health"]["startup_error"] is None,
            "Service is not the reported controlled experiment")
    require(identity["current_health"]["ready"] is True, "Reported runtime not ready")
    for field, value in identities.items():
        require(identity["r0_bundle"][field] == value, "Runtime bundle identity differs")
    require(identity["protocol_file_sha256"] == sha(Path(args.protocol)), "Runtime protocol file SHA differs")
    require(identity["active"]["bundle_sha256"] == bundle["bundle_sha256"] and
            identity["active"]["threshold"] == threshold, "Active deployment differs")
    require({event["deployment_id"] for event in events} == {identity["active"]["deployment_id"]},
            "Events refer to another deployment")

    c_validation = {}
    val_ids = {row["sample_id"] for row in protocol["validation"]}
    for backend in ("torch", "onnx"):
        directory = delivery / "validation" / backend
        metrics, benchmark, supplied_admission = (read(directory / name) for name in
                                                  ("metrics.json", "benchmark.json", "admission.json"))
        recalculated_admission = admission_check(metrics, benchmark, protocol)
        require(recalculated_admission["eligible"] == supplied_admission["eligible"] and
                set(recalculated_admission["failed_checks"]) == set(supplied_admission["failed_checks"]),
                "C admission does not reproduce")
        require(metrics["bundle_sha256"] == bundle["bundle_sha256"] and metrics["backend"] == backend,
                "C validation belongs to another model/backend")
        require(metrics["counts"]["images"] == 6 and metrics["counts"]["legible_gt_lines"] == 157,
                "C validation count differs")
        health = benchmark["health"]
        require(health["detector_device"] == health["ocr_device"] == "cpu" and health["cpu_threads"] == 4,
                "C timing runtime differs")
        measurements = benchmark["measurements"]
        require(len(measurements) == 30 and benchmark["warmup_runs"] == 3 and benchmark["timed_runs"] == 5,
                "C timing budget differs")
        require({(row["repetition"], row["sample_id"]) for row in measurements} ==
                {(number, sample) for number in range(5) for sample in val_ids}, "C timing coverage differs")
        times = [row["elapsed_ms"] for row in measurements]
        require(all(math.isfinite(value) and value > 0 for value in times), "Invalid C elapsed time")
        require(abs(float(np.percentile(times, 95)) - benchmark["latency_p95_ms"]) < 0.01 and
                abs(float(np.median(times)) - benchmark["latency_median_ms"]) < 0.01, "C timing summary differs")
        c_validation[backend] = {"latency_p95_ms": benchmark["latency_p95_ms"],
                                 "eligible": supplied_admission["eligible"],
                                 "failed_checks": supplied_admission["failed_checks"]}

    counts = dict(Counter(event["error_type"] for event in events))
    require(counts == batch["error_type_counts"], "Batch error-type counts differ")
    report = {
        "checked_at": datetime.now(timezone.utc).isoformat(), "status": "validated_feedback_candidate_batch",
        "protocol_sha256": protocol["protocol_sha256"], "bundle_sha256": bundle["bundle_sha256"],
        "manifest_files_verified": len(expected_files), "event_count": len(events),
        "distinct_feedback_ids": len(event_index), "distinct_prediction_ids": len(prediction_index),
        "distinct_idempotency_keys": len({event["idempotency_key"] for event in events}),
        "distinct_eligible_pool_samples": len(map_index), "pool_images_rehashed": len(map_index),
        "error_type_counts": counts, "events_sha256": sha(events_path),
        "predictions_sha256": sha(predictions_path), "image_map_sha256": sha(map_path),
        "event_timestamp_min": min(timestamps).isoformat(), "event_timestamp_max": max(timestamps).isoformat(),
        "event_timestamp_span_seconds": (max(timestamps) - min(timestamps)).total_seconds(),
        "timestamps_are_submission_records_not_manual_review_time": True,
        "manual_review_is_reported_by_C_not_independently_certified": True,
        "wrong_text_correction_already_in_saved_prediction": same_text,
        "C_validation": c_validation, "B_called_C_live_service": False,
        "annotation_truth_received": False, "FB1_selection_created_by_this_command": False,
        "new_training_started": False,
        "scope": "Raw-file identity, schema, dedup, saved-prediction consistency and C result checks; A still reviews final labels.",
    }
    output = Path(args.out)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("delivery", "training-root", "protocol", "bundle", "snapshot", "out"):
        parser.add_argument("--" + name, required=True)
    validate(parser.parse_args())
