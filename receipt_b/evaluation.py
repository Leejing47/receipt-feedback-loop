"""Validation first; test access is gated by the frozen seven-model manifest."""

import time
import platform
from pathlib import Path

import numpy as np
from PIL import Image

from .dataset import split_fingerprint, validate_snapshot
from .io import digest, local_file, read_json, sha256_file, utc_now, write_json, write_jsonl
from .metrics import evaluate_predictions
from .postprocess import extract_total
from .protocol import verify_lock
from .training import crop_box


def authorize_evaluation(snapshot_path, protocol, model_metadata, split, final_lock=None):
    verify_lock(protocol)
    if model_metadata["protocol_sha256"] != protocol["protocol_sha256"]:
        raise ValueError("Model belongs to another experiment protocol.")
    if split == "test":
        # Validate authorization BEFORE validate_snapshot can open any test labels.
        if final_lock is None:
            raise ValueError("Test truth is locked. Freeze all seven models first.")
        unsigned = {k: v for k, v in final_lock.items() if k != "final_lock_sha256"}
        if final_lock.get("final_lock_sha256") != digest(unsigned):
            raise ValueError("Final model lock changed after freezing.")
        if final_lock["protocol_sha256"] != protocol["protocol_sha256"]:
            raise ValueError("Final lock belongs to another experiment.")
        if final_lock["models"].get(model_metadata["model_version"]) != model_metadata["bundle_sha256"]:
            raise ValueError("Model changed or was not frozen for final testing.")
        metadata_only = read_json(snapshot_path)
        test_manifest = local_file(Path(snapshot_path).resolve().parent, metadata_only["samples_file"])
        if sha256_file(test_manifest) != protocol["locked_test_sha256"]:
            raise ValueError("A's test manifest differs from the initially locked exact bytes.")
    elif split != "val":
        raise ValueError("Only val and authorized final test evaluation are allowed.")
    metadata, rows = validate_snapshot(snapshot_path, allow_test=split == "test")
    if metadata["source_revision"] != protocol["source_revision"] or metadata["locked_test_sha256"] != protocol["locked_test_sha256"]:
        raise ValueError("Evaluation data source or test lock changed.")
    if split == "val" and split_fingerprint(rows, "val") != protocol["validation_sha256"]:
        raise ValueError("Evaluation validation truth differs from the frozen six receipts.")
    chosen = [row for row in rows if row["usage"] == split]
    if split == "test":
        known = protocol["initial_train"] + protocol["validation"] + protocol["pool"]
        groups = {row["group_id"] for row in known}
        images = {row["image_sha256"] for row in known}
        if any(row["group_id"] in groups or row["image_sha256"] in images for row in chosen):
            raise ValueError("Final test images/groups overlap with initial train/validation/candidate data.")
    expected_count = 100 if split == "test" else protocol["config"]["validation_count"]
    if len(chosen) != expected_count:
        raise ValueError("Evaluation split has an unexpected receipt count.")
    return metadata, chosen


def evaluate_model(model, snapshot_path, protocol, output, split="val", final_lock=None):
    metadata, rows = authorize_evaluation(snapshot_path, protocol, model.metadata, split, final_lock)
    output, snapshot_root = Path(output), Path(snapshot_path).resolve().parent
    output.mkdir(parents=True, exist_ok=False)
    truths, predictions, crop_predictions = {}, [], []
    config = protocol["config"]
    for row in rows:
        sample_id = row["sample_id"]
        image_path = local_file(snapshot_root, row["image_path"])
        annotation = read_json(local_file(snapshot_root, row["annotation_path"]))
        truths[sample_id] = annotation
        predictions.append(model.predict(image_path, sample_id=sample_id,
                                          confidence=config["inference"]["evaluation_confidence"]))
        legible = [line for line in annotation["lines"] if line["legible"]]
        with Image.open(image_path) as image:
            recognized = model.recognize_crops([crop_box(image.convert("RGB"), line["bbox"]) for line in legible])
        for line, (text, score) in zip(legible, recognized):
            crop_predictions.append({"sample_id": sample_id, "line_id": line["line_id"], "text": text, "confidence": score})
    average_precision = evaluate_predictions(truths, predictions, crop_predictions, config["inference"]["match_iou"])["yolo_map50"]
    operating_predictions = []
    for prediction in predictions:
        item = dict(prediction)
        item["lines"] = [line for line in item["lines"] if line["det_confidence"] >= config["inference"]["confidence"]]
        item.update(extract_total(item["lines"]))
        operating_predictions.append(item)
    metrics = evaluate_predictions(truths, operating_predictions, crop_predictions, config["inference"]["match_iou"])
    metrics["yolo_map50"] = average_precision
    metrics.update({"model_version": model.metadata["model_version"], "backend": model.backend,
        "bundle_sha256": model.metadata["bundle_sha256"], "dataset_version": metadata["dataset_version"],
        "evaluation_split": split, "evaluated_at": utc_now(), "protocol_sha256": protocol["protocol_sha256"],
        "training_config_sha256": protocol["training_config_sha256"], "locked_test_sha256": protocol["locked_test_sha256"],
        "validation_sha256": protocol["validation_sha256"], "code_commit": model.metadata["code_commit"],
        "postprocess_version": config["postprocess_version"], "operating_confidence": config["inference"]["confidence"],
        "ap_confidence_floor": config["inference"]["evaluation_confidence"],
        "final_lock_sha256": final_lock["final_lock_sha256"] if final_lock else None})
    write_jsonl(output / "predictions.jsonl", predictions)
    write_jsonl(output / "gt_crop_predictions.jsonl", crop_predictions)
    write_json(output / "metrics.json", metrics)
    return metrics


def benchmark_model(model, snapshot_path, protocol, output, split="val", final_lock=None):
    _, rows = authorize_evaluation(snapshot_path, protocol, model.metadata, split, final_lock)
    options = protocol["config"]["inference"]
    if model.detector_device != "cpu" or model.ocr_device != "cpu" or model.threads != options["cpu_threads"]:
        raise ValueError("Canonical Torch/ONNX timing requires both stages on CPU with the frozen thread count.")
    paths = [local_file(Path(snapshot_path).resolve().parent, row["image_path"]) for row in rows]
    for number in range(options["warmup_runs"]):
        model.predict(paths[number % len(paths)])
    timings = []
    for repetition in range(options["timed_runs"]):
        for row, path in zip(rows, paths):
            started = time.perf_counter()
            model.predict(path, sample_id=row["sample_id"])
            timings.append({"repetition": repetition, "sample_id": row["sample_id"],
                            "elapsed_ms": (time.perf_counter() - started) * 1000})
    values = [row["elapsed_ms"] for row in timings]
    result = {"model_version": model.metadata["model_version"], "backend": model.backend,
        "bundle_sha256": model.metadata["bundle_sha256"], "evaluation_split": split,
        "protocol_sha256": protocol["protocol_sha256"], "locked_test_sha256": protocol["locked_test_sha256"],
        "health": model.health(), "hardware": {"platform": platform.platform(), "processor": platform.processor(),
                                                 "architecture": platform.machine()},
        "warmup_runs": options["warmup_runs"], "timed_runs": options["timed_runs"],
        "sample_count": len(rows), "latency_median_ms": float(np.median(values)),
        "latency_p95_ms": float(np.percentile(values, 95)), "model_bytes": model.model_bytes(),
        "timing_scope": "local image read/hash/decode + YOLO + GT-independent OCR + amount rules; no network/API transport",
        "measurements": timings, "measured_at": utc_now()}
    write_json(output, result)
    return result


def admission_check(metrics, benchmark, protocol):
    """C must validate these fields before prewarming/switching a model."""
    if any(result.get("artifact_purpose") == "integration_only" for result in (metrics, benchmark)):
        return {"eligible": False, "failed_checks": ["integration_only"],
                "model_version": metrics.get("model_version"), "bundle_sha256": metrics.get("bundle_sha256"),
                "backend": metrics.get("backend"), "checked_at": utc_now()}
    if metrics["evaluation_split"] != "val" or benchmark["evaluation_split"] != "val":
        raise ValueError("Deployment thresholds may only use fixed validation results.")
    for key in ("model_version", "bundle_sha256", "protocol_sha256", "backend"):
        if metrics[key] != benchmark[key]:
            raise ValueError("Quality and latency results do not describe the same model/backend.")
    if metrics["protocol_sha256"] != protocol["protocol_sha256"] or metrics["validation_sha256"] != protocol["validation_sha256"]:
        raise ValueError("Admission results do not match the frozen protocol/validation set.")
    gates = protocol["config"]["deployment_gate"]
    failures = [key for key in ("yolo_map50", "ocr_line_accuracy", "end_to_end_accuracy", "total_amount_accuracy")
                if metrics.get(key) is None or metrics[key] < gates[key + "_min"]]
    if benchmark["latency_p95_ms"] > gates["latency_p95_ms_max"]:
        failures.append("latency_p95_ms")
    return {"eligible": not failures, "failed_checks": failures,
            "model_version": metrics["model_version"], "bundle_sha256": metrics["bundle_sha256"],
            "backend": metrics["backend"], "checked_at": utc_now()}
