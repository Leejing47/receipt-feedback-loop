"""Immutable local model bundles; C must apply the validation admission gate."""

import shutil
from pathlib import Path

from .io import digest, local_file, read_json, sha256_file, utc_now, write_json


def verify_bundle(bundle_dir):
    directory = Path(bundle_dir).resolve()
    metadata = read_json(directory / "bundle.json")
    unsigned = {k: v for k, v in metadata.items() if k != "bundle_sha256"}
    if metadata.get("bundle_sha256") != digest(unsigned):
        raise ValueError("Bundle manifest checksum mismatch.")
    for relative, expected in metadata["files"].items():
        if sha256_file(local_file(directory, relative)) != expected:
            raise ValueError("Bundle file changed: " + relative)
    expected_files = set(metadata["files"]) | {"bundle.json"}
    actual_files = {path.relative_to(directory).as_posix() for path in directory.rglob("*") if path.is_file()}
    if actual_files != expected_files:
        raise ValueError("Bundle contains unlisted or missing files.")
    return metadata


def build_bundle(run_dir, output, with_onnx=False):
    run_dir, output = Path(run_dir).resolve(), Path(output).resolve()
    run = read_json(run_dir / "run.json")
    if run["status"] != "trained":
        raise ValueError("A model bundle requires actual fine-tuning of BOTH networks.")
    detector = run_dir / "detector" / "weights" / "best.pt"
    if sha256_file(detector) != run["yolo_weight_sha256"]:
        raise ValueError("Detector checkpoint changed since training.")
    ocr_training = run_dir / "ocr" / "best_accuracy.pdparams"
    if sha256_file(ocr_training) != run["ocr_weight_sha256"]:
        raise ValueError("OCR checkpoint changed since training.")
    inference = run_dir / "ocr_inference"
    if not (inference / "inference.pdiparams").is_file() or not (inference / "inference.yml").is_file():
        raise ValueError("OCR export is incomplete.")
    if not any((inference / name).is_file() for name in ("inference.json", "inference.pdmodel")):
        raise ValueError("OCR inference graph is missing.")
    output.mkdir(parents=True, exist_ok=False)
    shutil.copy2(detector, output / "detector.pt")
    shutil.copytree(inference, output / "ocr")
    shutil.copy2(run_dir / "requirements.lock.txt", output / "requirements.lock.txt")
    write_json(output / "training.json", run)
    if with_onnx:
        from ultralytics import YOLO
        exported = YOLO(str(output / "detector.pt"), task="detect").export(
            format="onnx", imgsz=run["config"]["detector"]["imgsz"], batch=1,
            dynamic=False, simplify=False, opset=17, nms=False, device="cpu")
        if Path(exported).resolve() != output / "detector.onnx":
            shutil.copy2(exported, output / "detector.onnx")
    files = {path.relative_to(output).as_posix(): sha256_file(path)
             for path in sorted(output.rglob("*")) if path.is_file()}
    bundle = {"schema_version": "receipt-bundle-v1", "created_at": utc_now(),
              "model_version": run["model_version"], "dataset_version": run["dataset_version"],
              "protocol_sha256": run["protocol_sha256"], "training_config_sha256": run["training_config_sha256"],
              "validation_sha256": run["validation_sha256"], "locked_test_sha256": run["locked_test_sha256"],
              "code_commit": run["code_commit"], "yolo_weight_sha256": run["yolo_weight_sha256"],
              "ocr_weight_sha256": run["ocr_weight_sha256"], "pretrained_weight_sha256": run["initial_weights"],
              "postprocess_version": run["config"]["postprocess_version"],
              "detector_path": "detector.pt", "onnx_path": "detector.onnx" if with_onnx else None,
              "ocr_path": "ocr", "ocr_model_name": run["config"]["ocr"]["model_name"],
              "config": run["config"], "files": files, "admission_status": "requires_separate_validation"}
    bundle["bundle_sha256"] = digest(bundle)
    write_json(output / "bundle.json", bundle)
    return verify_bundle(output)


def freeze_final_test(protocol, bundles, output):
    from .protocol import verify_lock
    verify_lock(protocol)
    branch = protocol["config"]["strategy_branch"]
    expected = {"R0"} | {b + str(n) for b in (branch, "RD") for n in range(1, 4)}
    models = {}
    for path in bundles:
        model = verify_bundle(path)
        version = model["model_version"]
        if version in models or model["protocol_sha256"] != protocol["protocol_sha256"]:
            raise ValueError("Duplicate model version or mixed experiment protocols.")
        models[version] = model["bundle_sha256"]
    if set(models) != expected:
        raise ValueError("Freeze all seven actual model bundles before opening test truth.")
    result = {"schema_version": "receipt-final-test-v1", "created_at": utc_now(),
              "protocol_sha256": protocol["protocol_sha256"], "locked_test_sha256": protocol["locked_test_sha256"],
              "models": models}
    result["final_lock_sha256"] = digest(result)
    write_json(output, result)
    return result
