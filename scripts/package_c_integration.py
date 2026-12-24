"""Export real one-epoch legacy checkpoints for C integration, never as formal R0.

No new training, frozen protocol, test data or official validation admission is used.
The legacy six-image results have their own fingerprint and cannot authorize deployment.
"""

import argparse
import copy
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
os.environ.setdefault("YOLO_AUTOINSTALL", "False")
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".cache/ultralytics"))

import numpy as np
import yaml
from PIL import Image

from receipt_b.bundle import verify_bundle
from receipt_b.io import digest, read_json, read_jsonl, sha256_file, utc_now, write_json, write_jsonl
from receipt_b.metrics import evaluate_predictions
from receipt_b.pipeline import ReceiptModel, _nonempty_detections
from receipt_b.training import _run_logged, crop_box
from receipt_b.windows_paths import native_path

VERSION = "C-INTEGRATION-v000-e1"


def ap_predictions(model, image_path, sample_id):
    with Image.open(image_path) as opened:
        bgr = np.asarray(opened.convert("RGB"))[:, :, ::-1].copy()
    options = model.metadata["config"]["inference"]
    if model.backend == "torch":
        result = model.detector.predict(source=bgr, device="cpu", imgsz=320,
            conf=options["evaluation_confidence"], iou=options["nms_iou"],
            max_det=options["max_detections"], rect=False, half=False, verbose=False)[0]
        detections = zip(result.boxes.xyxy.cpu().tolist(), result.boxes.conf.cpu().tolist())
    else:
        detections = model.detector.detect(bgr, options["evaluation_confidence"], options["nms_iou"], options["max_detections"])
    # AP only uses boxes/scores. Empty text here is not an OCR prediction or truth.
    return {"sample_id": sample_id, "total_amount": None,
            "lines": [{"bbox": list(map(float, box)), "det_confidence": float(score), "text": ""}
                      for box, score in _nonempty_detections(detections)]}


def run_checks(bundle, output, legacy, config, metadata):
    rows = sorted((row for row in read_jsonl(legacy / "annotations.jsonl") if row["split"] == "val"),
                  key=lambda row: row["image_id"])
    if len(rows) != 6:
        raise ValueError("Expected the six legacy validation images, not a test set.")
    truths, paths = {}, {}
    for row in rows:
        sample_id = row["image_id"]
        paths[sample_id] = legacy / "images/val" / (sample_id + ".png")
        if sha256_file(paths[sample_id]) != row["image_sha256"]:
            raise ValueError("Legacy validation image changed.")
        truths[sample_id] = {"lines": [{"line_id": f"legacy-{index:04d}", "bbox": line["box"],
                                       "text": line["text"], "legible": True}
                                      for index, line in enumerate(row["text_lines"])], "total_amount": None}
    legacy_fingerprint = digest(rows)
    for backend in ("torch", "onnx"):
        print("RUNNING real CPU integration checks:", backend, flush=True)
        model = ReceiptModel(model_root=bundle.parent, backend=backend, detector_device="cpu", ocr_device="cpu", threads=4)
        health = model.load(VERSION)
        result_dir = output / "integration-validation" / backend
        result_dir.mkdir(parents=True, exist_ok=False)
        predictions, crops, low_confidence = [], [], []
        for row in rows:
            sample_id = row["image_id"]
            predictions.append(model.predict(paths[sample_id], sample_id=sample_id))
            low_confidence.append(ap_predictions(model, paths[sample_id], sample_id))
            with Image.open(paths[sample_id]) as opened:
                rgb = opened.convert("RGB")
                recognized = model.recognize_crops([crop_box(rgb, line["bbox"]) for line in truths[sample_id]["lines"]])
            crops.extend({"sample_id": sample_id, "line_id": line["line_id"], "text": text, "confidence": score}
                         for line, (text, score) in zip(truths[sample_id]["lines"], recognized))
        metrics = evaluate_predictions(truths, predictions, crops)
        metrics["yolo_map50"] = evaluate_predictions(truths, low_confidence, crops)["yolo_map50"]
        common = {"artifact_purpose": "integration_only", "admission_status": "integration_only_not_for_deployment",
                  "model_version": VERSION, "bundle_sha256": metadata["bundle_sha256"], "backend": backend,
                  "protocol_sha256": None, "validation_sha256": None, "evaluation_split": "legacy_val_integration_only",
                  "integration_validation_sha256": legacy_fingerprint, "legacy_dataset": "b_cold_start_v000"}
        metrics.update(common)
        metrics.update({"evaluated_at": utc_now(), "operating_confidence": config["inference"]["confidence"],
                        "ap_confidence_floor": config["inference"]["evaluation_confidence"],
                        "limitation": "Old reviewed labels, not the pending text_line-v1 snapshot. All original legacy lines are scored as previously transcribed. Amount truth was not supplied: zero amount denominator, not zero accuracy. Not formal validation or deployment admission."})
        write_json(result_dir / "metrics.json", metrics)
        write_jsonl(result_dir / "predictions.jsonl", predictions)
        write_jsonl(result_dir / "gt_crop_predictions.jsonl", crops)
        for index in range(config["inference"]["warmup_runs"]):
            model.predict(paths[rows[index % len(rows)]["image_id"]])
        measurements = []
        for repetition in range(config["inference"]["timed_runs"]):
            for sample_id, path in paths.items():
                started = time.perf_counter()
                model.predict(path, sample_id=sample_id)
                measurements.append({"repetition": repetition, "sample_id": sample_id,
                                     "elapsed_ms": (time.perf_counter() - started) * 1000})
        values = [item["elapsed_ms"] for item in measurements]
        benchmark = {**common, "health": health, "measured_at": utc_now(), "hardware": platform.platform(),
                     "cpu_threads": 4, "warmup_runs": config["inference"]["warmup_runs"],
                     "timed_runs": config["inference"]["timed_runs"], "sample_count": len(rows),
                     "latency_median_ms": float(np.median(values)), "latency_p95_ms": float(np.percentile(values, 95)),
                     "model_bytes": model.model_bytes(), "measurements": measurements,
                     "timing_scope": "local read/hash/decode + YOLO + OCR + amount rule; no HTTP; integration only, B hardware"}
        write_json(result_dir / "benchmark.json", benchmark)
        write_json(result_dir / "health.json", health)
        example = legacy / "images/train/cord_train_0026.png"
        write_json(output / ("prediction-example-" + backend + ".json"), model.predict(example, sample_id="cord_train_0026"))
        print(json.dumps({"backend": backend, "metrics": {key: metrics[key] for key in
              ("yolo_map50", "ocr_line_accuracy", "end_to_end_accuracy", "total_amount_accuracy")},
              "counts": metrics["counts"], "latency_p95_ms": benchmark["latency_p95_ms"]}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--smoke-run", default=".cache/a-training-smoke/20261223-165835")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    source, output = (ROOT / args.smoke_run).resolve(), (ROOT / args.out).resolve()
    compatibility = read_json(source / "compatibility.json")
    if compatibility["status"] != "passed" or compatibility["formal_r0_completed"] or compatibility["epochs_per_model"] != 1:
        raise ValueError("Require the retained, real one-epoch compatibility run, not an assumed training result.")
    if compatibility["archive_sha256"] != sha256_file(ROOT / "b_cold_start_v000.zip"):
        raise ValueError("Legacy source archive changed.")
    output.mkdir(parents=True, exist_ok=False)
    bundle = output / "models" / VERSION
    bundle.mkdir(parents=True)
    detector_checkpoint = source / "yolo-compat/weights/best.pt"
    ocr_checkpoint = source / "ocr-compat/iter_epoch_1.pdparams"
    for checkpoint in (detector_checkpoint, ocr_checkpoint):
        if not checkpoint.is_file():
            raise ValueError("A trained compatibility checkpoint is missing.")
    config = copy.deepcopy(read_json(ROOT / "configs/experiment.json"))
    config["detector"].update({"epochs": 1, "imgsz": 320})
    config["ocr"]["epochs"] = 1
    config["training_runtime"] = {"detector_device": compatibility["yolo_device"], "ocr_device": "cpu"}
    shutil.copy2(detector_checkpoint, bundle / "detector.pt")
    shutil.copy2(ROOT / "requirements/lock-win-py311-hybrid.txt", bundle / "requirements.lock.txt")
    training = {"artifact_purpose": "integration_only", "model_version": VERSION, "epochs_per_model": 1,
                "detector_imgsz": 320, "train_images": 24, "legacy_val_images": 6,
                "legacy_archive_sha256": compatibility["archive_sha256"],
                "source_compatibility_record_sha256": sha256_file(source / "compatibility.json"),
                "detector_checkpoint_sha256": sha256_file(detector_checkpoint),
                "ocr_checkpoint_sha256": sha256_file(ocr_checkpoint),
                "source_code_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], encoding="utf-8").strip(),
                "formal_r0_completed": False, "official_protocol_frozen": False}
    write_json(bundle / "training.json", training)
    options = yaml.safe_load((source / "ocr-compat.yaml").read_text(encoding="utf-8"))
    ocr_root = ROOT / config["ocr"]["source_dir"]
    upstream = subprocess.check_output(["git", "-C", str(ocr_root), "rev-parse", "HEAD"], encoding="utf-8").strip()
    if upstream != config["ocr"]["source_commit"]:
        raise ValueError("PaddleOCR training/export source changed.")
    original = yaml.safe_load((ocr_root / config["ocr"]["source_config"]).read_text(encoding="utf-8"))
    dictionary = ocr_root / original["Global"]["character_dict_path"]
    options["Global"].update({"use_gpu": False, "pretrained_model": native_path(ocr_checkpoint), "checkpoints": None,
                              "character_dict_path": native_path(dictionary), "save_inference_dir": native_path(bundle / "ocr")})
    export_config = output / "ocr_export.yaml"
    export_config.write_text(yaml.safe_dump(options, allow_unicode=True, sort_keys=False), encoding="utf-8")
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4")
    print("EXPORTING retained, actually fine-tuned OCR checkpoint", flush=True)
    _run_logged([sys.executable, "tools/export_model.py", "-c", native_path(export_config)],
                native_path(ocr_root), output / "ocr_export.log", environment)
    from ultralytics import YOLO
    detector = YOLO(str(bundle / "detector.pt"), task="detect")
    if list(detector.names.values()) != ["text_line"]:
        raise ValueError("The retained detector must have the real text_line training head.")
    print("EXPORTING actual single-class ONNX detector", flush=True)
    detector.export(format="onnx", imgsz=320, batch=1, dynamic=False, simplify=False, opset=17, nms=False, device="cpu")
    for name in ("inference.pdiparams", "inference.yml"):
        if not (bundle / "ocr" / name).is_file():
            raise ValueError("OCR static inference export is incomplete.")
    files = {path.relative_to(bundle).as_posix(): sha256_file(path) for path in sorted(bundle.rglob("*")) if path.is_file()}
    metadata = {"schema_version": "receipt-bundle-v1", "created_at": utc_now(), "model_version": VERSION,
                "artifact_purpose": "integration_only", "admission_status": "integration_only_not_for_deployment",
                "dataset_version": "b_cold_start_v000-compatibility-only", "protocol_sha256": None,
                "training_config_sha256": digest(config), "validation_sha256": None, "locked_test_sha256": None,
                "code_commit": training["source_code_commit"], "yolo_weight_sha256": sha256_file(detector_checkpoint),
                "ocr_weight_sha256": sha256_file(ocr_checkpoint), "postprocess_version": config["postprocess_version"],
                "detector_path": "detector.pt", "onnx_path": "detector.onnx", "ocr_path": "ocr",
                "ocr_model_name": config["ocr"]["model_name"], "config": config, "files": files}
    metadata["bundle_sha256"] = digest(metadata)
    write_json(bundle / "bundle.json", metadata)
    verify_bundle(bundle)
    run_checks(bundle, output, ROOT / "b_cold_start_v000/b_cold_start_v000", config, metadata)
    write_json(output / "delivery-status.json", {"artifact_purpose": "integration_only", "model_version": VERSION,
        "bundle_sha256": metadata["bundle_sha256"], "formal_r0_available": False, "formal_protocol_available": False,
        "deployment_gate_frozen": False, "real_cpu_inference_checked": ["torch", "onnx"],
        "required_before_formal_r0": ["A final ds-r0-v1 validation", "A/B/C protocol signoff", "five fixed admission thresholds"],
        "scope": "Real trained weights for integration only; no test images or labels read. No official outputs/protocol.json was fabricated."})
    print(json.dumps({"completed": True, "model_version": VERSION, "bundle_sha256": metadata["bundle_sha256"],
                      "artifact_purpose": "integration_only"}), flush=True)


if __name__ == "__main__":
    main()
