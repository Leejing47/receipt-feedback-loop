"""Run a frozen-code training job with durable progress and no interactive window.

Launch with the main workspace as cwd and --project-root pointing to a detached
frozen worktree. Only ignored shared paths are linked into that worktree.
"""

import argparse
import csv
import ctypes
import json
import math
import os
import re
import sys
import threading
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--protocol", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--status-file", required=True)
    parser.add_argument("--branch", choices=["R0", "FB", "RD", "UC"], default="R0")
    parser.add_argument("--round", type=int, default=0)
    parser.add_argument("--selections", nargs="*", default=[])
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--bundle-out", help="Optional local bundle output after successful training")
    parser.add_argument("--validation-out", help="Optional B-machine preliminary validation output")
    parser.add_argument("--with-onnx", action="store_true")
    args = parser.parse_args()
    project_root = Path(args.project_root).resolve()
    output, status_path = Path(args.out).resolve(), Path(args.status_file).resolve()
    sys.path.insert(0, str(project_root))
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    os.environ.setdefault("PYTHONUTF8", "1")
    os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
    os.environ.setdefault("YOLO_AUTOINSTALL", "False")
    os.environ.setdefault("YOLO_CONFIG_DIR", str(Path.cwd() / ".cache/ultralytics"))
    import receipt_b
    from receipt_b.io import read_json, utc_now
    from receipt_b.training import execute_training, prepare_run
    if Path(receipt_b.__file__).resolve().parents[1] != project_root:
        raise RuntimeError("Training did not import the frozen worktree package.")
    protocol = read_json(args.protocol)
    cpu_threads = protocol["config"]["training_runtime"].get("cpu_threads", 4)
    os.environ["OMP_NUM_THREADS"] = str(cpu_threads)
    os.environ["MKL_NUM_THREADS"] = str(cpu_threads)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    record = {"pid": os.getpid(), "model_version": args.branch if args.branch == "R0" else args.branch + str(args.round),
              "status": "starting", "stage": "prepare", "started_at": utc_now(),
              "frozen_code_commit": protocol["code_commit"], "protocol_sha256": protocol["protocol_sha256"],
              "project_root": str(project_root), "run_dir": str(output), "prepare_only": args.prepare_only,
              "detector_epochs_planned": protocol["config"]["detector"]["epochs"],
              "ocr_epochs_planned": protocol["config"]["ocr"]["epochs"], "training_cpu_threads": cpu_threads}
    started = time.monotonic()
    mutex, done = threading.RLock(), threading.Event()

    def persist(**values):
        with mutex:
            record.update(values)
            record["updated_at"] = utc_now()
            record["elapsed_seconds"] = round(time.monotonic() - started, 2)
            temporary = status_path.with_name(status_path.name + ".tmp")
            temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(temporary, status_path)

    def monitor():
        while not done.wait(10):
            try:
                updates = {}
                run_path = output / "run.json"
                if run_path.is_file():
                    current = read_json(run_path)
                    if record["status"] in {"starting", "prepared", "training"}:
                        updates["stage"] = current.get("training_stage", "prepare")
                    updates["run_status"] = current["status"]
                detector_csv = output / "detector/results.csv"
                if detector_csv.is_file():
                    with detector_csv.open(encoding="utf-8-sig", newline="") as stream:
                        rows = list(csv.DictReader(stream))
                    if rows and rows[-1].get("epoch"):
                        updates["detector_epochs_completed"] = int(float(rows[-1]["epoch"]))
                log = output / "ocr_train.log"
                if log.is_file():
                    with log.open("rb") as stream:
                        stream.seek(max(0, log.stat().st_size - 65536))
                        tail = stream.read().decode("utf-8", errors="replace")
                    epochs = re.findall(r"epoch:\s*\[(\d+)/(\d+)\]", tail)
                    steps = re.findall(r"global_step:\s*(\d+)", tail)
                    if epochs:
                        updates["ocr_epoch_current"] = int(epochs[-1][0])
                    if steps:
                        updates["ocr_global_step"] = int(steps[-1])
                    if run_path.is_file() and steps and current.get("training_stage") == "ocr":
                        phase_time = datetime.now(timezone.utc) - datetime.fromisoformat(current["stage_started_at"])
                        total_steps = math.ceil(current["train_crop_count"] / protocol["config"]["ocr"]["batch"]) * protocol["config"]["ocr"]["epochs"]
                        updates["ocr_steps_planned"] = total_steps
                        updates["ocr_eta_seconds_estimate"] = round(max(0, total_steps - int(steps[-1])) * phase_time.total_seconds() / int(steps[-1]))
                persist(**updates)
            except Exception:
                # A concurrently written progress file is retried on the next tick.
                continue

    awake = False
    if os.name == "nt":
        awake = bool(ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001))
    persist(system_idle_sleep_prevention=awake)
    observer = threading.Thread(target=monitor, daemon=True)
    observer.start()
    try:
        run = prepare_run(args.snapshot, protocol, args.branch, args.round, args.selections,
                          output, project_root)
        persist(status="prepared", stage="prepare", train_images=run["train_image_count"],
                train_crops=run["train_crop_count"], validation_crops=run["validation_crop_count"])
        print(json.dumps({"event": "prepared", "model_version": run["model_version"],
                          "train_images": run["train_image_count"], "train_crops": run["train_crop_count"],
                          "validation_crops": run["validation_crop_count"], "code_commit": run["code_commit"]}), flush=True)
        if args.prepare_only:
            persist(status="prepared_only", stage="prepare", finished_at=utc_now())
            return 0
        persist(status="training", stage="detector")
        run = execute_training(output, project_root)
        persist(status="trained", stage="completed", training_finished_at=utc_now(),
                detector_epochs_completed=protocol["config"]["detector"]["epochs"],
                ocr_epoch_current=protocol["config"]["ocr"]["epochs"],
                yolo_weight_sha256=run["yolo_weight_sha256"], ocr_weight_sha256=run["ocr_weight_sha256"])
        print(json.dumps({"event": "trained", "model_version": run["model_version"]}), flush=True)
        if args.bundle_out:
            from receipt_b.bundle import build_bundle
            persist(status="postprocessing", stage="bundle")
            bundle = build_bundle(output, args.bundle_out, with_onnx=args.with_onnx)
            persist(bundle_dir=str(Path(args.bundle_out).resolve()), bundle_sha256=bundle["bundle_sha256"])
            if args.validation_out:
                from receipt_b.evaluation import benchmark_model, evaluate_model
                from receipt_b.pipeline import ReceiptModel
                from receipt_b.io import write_json
                validation_root = Path(args.validation_out)
                for backend in (["torch", "onnx"] if args.with_onnx else ["torch"]):
                    persist(stage="B_preliminary_validation_" + backend)
                    model = ReceiptModel(backend=backend, detector_device="cpu", ocr_device="cpu", threads=4)
                    model.load_directory(args.bundle_out)
                    directory = validation_root / backend
                    metrics = evaluate_model(model, args.snapshot, protocol, directory, split="val")
                    metrics.update({"measurement_owner": "B", "deployment_target_authoritative": False,
                                    "handoff_note": "Preliminary B-machine result; C must replay quality and benchmark on C-demo-cpu4 for deployment."})
                    write_json(directory / "metrics.json", metrics, overwrite=True)
                    timing = benchmark_model(model, args.snapshot, protocol, directory / "benchmark.json")
                    timing.update({"measurement_owner": "B", "deployment_target_authoritative": False})
                    write_json(directory / "benchmark.json", timing, overwrite=True)
                persist(preliminary_validation_dir=str(validation_root.resolve()))
        persist(status="completed", stage="completed", finished_at=utc_now())
        return 0
    except Exception as error:
        trained = (output / "run.json").is_file() and read_json(output / "run.json").get("status") == "trained"
        persist(status="postprocess_failed" if trained else "failed", training_completed=trained,
                failed_at=utc_now(), error_type=type(error).__name__, error=str(error))
        traceback.print_exc()
        return 1
    finally:
        done.set()
        observer.join(timeout=2)
        if awake:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)


if __name__ == "__main__":
    raise SystemExit(main())
