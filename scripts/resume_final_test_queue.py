"""Recover interrupted evaluation jobs without rerunning completed test models.

This is an operational supervisor, outside the frozen receipt_b source tree.
Only an interrupted job's output directory may differ from its original command.
"""

import argparse
import csv
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone

sys.dont_write_bytecode = True


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_new(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def completed_files(folder, version, plan, lock, sample_ids):
    folder = Path(folder)
    metric = read_json(folder / "metrics.json")
    required = {
        "model_version": version, "backend": "torch", "evaluation_split": "test",
        "bundle_sha256": lock["models"][version],
        "protocol_sha256": plan["protocol_sha256"],
        "final_lock_sha256": plan["final_lock_sha256"],
        "locked_test_sha256": plan["locked_test_sha256"],
        "operating_confidence": plan["confidence"],
        "ap_confidence_floor": plan["AP_floor"],
        "postprocess_version": plan["postprocess_version"],
    }
    for key, value in required.items():
        if metric.get(key) != value:
            raise ValueError(f"Completed {version} metric identity mismatch: {key}")
    counts = metric["counts"]
    if (counts["images"], counts["legible_gt_lines"], counts["receipts_with_total_truth"]) != (100, 1325, 94):
        raise ValueError("Incomplete final-test metric denominators")
    predictions = [json.loads(line) for line in (folder / "predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    crops = [json.loads(line) for line in (folder / "gt_crop_predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(predictions) != 100 or {p["sample_id"] for p in predictions} != sample_ids:
        raise ValueError("Completed image predictions are missing or duplicated")
    if (len(crops) != 1325 or len({(p["sample_id"], p["line_id"]) for p in crops}) != 1325
            or not {p["sample_id"] for p in crops}.issubset(sample_ids)):
        raise ValueError("Completed GT-crop predictions are missing or duplicated")
    return metric, {name: sha256(folder / name) for name in
                    ("metrics.json", "predictions.jsonl", "gt_crop_predictions.jsonl")}


def validate(recovery_path):
    recovery = read_json(recovery_path)
    original_path = Path(recovery["original_launch"])
    original = read_json(original_path)
    if sha256(original_path) != recovery["original_launch_sha256"]:
        raise ValueError("Original launch manifest changed")
    plan, lock = read_json(original["plan"]), read_json(original["final_lock"])
    for key, expected in [("plan", "plan_file_sha256"), ("final_lock", "final_lock_file_sha256")]:
        if sha256(original[key]) != original[expected]:
            raise ValueError("Frozen plan/model lock bytes changed")
    if sha256(recovery["prior_status_file"]) != recovery["prior_status_sha256"]:
        raise ValueError("Retained interrupted status changed")
    previous = read_json(recovery["prior_status_file"])
    source = Path(original["source"]).resolve()
    commit = subprocess.check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    dirty = subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True).strip()
    if commit != plan["source_commit"] or dirty:
        raise ValueError("Frozen evaluation source changed")
    sys.path.insert(0, str(source))
    from receipt_b.bundle import verify_bundle
    from receipt_b.protocol import verify_lock
    protocol_path = source.parent / "artifacts/protocol.json"
    protocol = read_json(protocol_path)
    verify_lock(protocol)
    if protocol["protocol_sha256"] != plan["protocol_sha256"]:
        raise ValueError("Protocol identity changed")
    snapshot_root = source / "data/snapshots/locked-test-v1"
    snapshot = read_json(snapshot_root / "snapshot.json")
    samples = snapshot_root / snapshot["samples_file"]
    if sha256(samples) != plan["locked_test_sha256"]:
        raise ValueError("Original locked test manifest bytes changed")
    rows = [json.loads(line) for line in samples.read_text(encoding="utf-8").splitlines() if line.strip()]
    sample_ids = {row["sample_id"] for row in rows}
    if len(rows) != 100 or len(sample_ids) != 100 or any(row["usage"] != "test" for row in rows):
        raise ValueError("Unexpected test sample identity/count")
    if [item["model_version"] for item in original["jobs"]] != plan["primary_models"]:
        raise ValueError("Original job order differs from frozen plan")
    for item in original["jobs"]:
        if verify_bundle(item["bundle"])["bundle_sha256"] != lock["models"][item["model_version"]]:
            raise ValueError("Frozen model bundle changed")
    old_completed = previous["models_completed"]
    done = [item["model_version"] for item in old_completed]
    if done != plan["primary_models"][:len(done)] or recovery["completed_models"] != old_completed:
        raise ValueError("Completed prefix was altered")
    metrics = []
    for record in old_completed:
        version = record["model_version"]
        metric, hashes = completed_files(Path(record["metrics_file"]).parent, version, plan, lock, sample_ids)
        if hashes != recovery["preserved_completed_files"][version] or record["exit_code"] != 0:
            raise ValueError("Previously completed result bytes changed")
        metrics.append(metric)
    remaining = original["jobs"][len(done):]
    if len(remaining) != len(recovery["remaining_jobs"]):
        raise ValueError("Remaining queue is incomplete")
    output_root = Path(original["output_root"]).resolve()
    for old, new in zip(remaining, recovery["remaining_jobs"]):
        for key in ("model_version", "bundle"):
            if old[key] != new[key]:
                raise ValueError("Recovery changed model identity")
        command = list(old["command"])
        output_index = command.index("--out") + 1
        if command[output_index] != old["output"]:
            raise ValueError("Original output flag mismatch")
        command[output_index] = new["output"]
        if command != new["command"]:
            raise ValueError("Recovery may change only the output directory")
        target = Path(new["output"]).resolve()
        if not target.is_relative_to(output_root) or target.exists():
            raise ValueError("Refuse to overwrite an existing result directory")
        if (Path(old["output"]) / "metrics.json").exists():
            raise ValueError("Unrecorded complete metrics require explicit reconciliation")
    return recovery, original, plan, lock, previous, sample_ids, metrics


def reject_live_test_workers(job):
    import psutil
    for process in psutil.process_iter(["pid", "cmdline"]):
        if process.pid == os.getpid():
            continue
        command = process.info["cmdline"] or []
        if ("receipt_b" in command and "evaluate" in command and "test" in command
                and any("locked-test-v1" in value for value in command)):
            raise RuntimeError("A locked-test evaluator is already running")
        if any(Path(value).name == "run_queue.py" for value in command) and any(str(job) in value for value in command):
            raise RuntimeError("Original supervisor is still running")


def run(recovery_path):
    recovery, original, plan, lock, previous, sample_ids, metrics = validate(recovery_path)
    job = Path(recovery["original_launch"]).parent
    reject_live_test_workers(job)
    write_new(recovery_path.parent / "run-claimed.json", {"pid": os.getpid(), "claimed_at": now()})
    source, status = Path(original["source"]), job / "status.json"
    state = dict(previous)
    state.update(pid=os.getpid(), status="starting", stage="recovery_verified", current_worker_pid=None,
                 current_model=None, recovery_manifest=str(recovery_path), recovery_started_at=now(),
                 preserved_completed_models=[r["model_version"] for r in previous["models_completed"]],
                 interrupted_model_restarted=recovery["interrupted_model"],
                 prior_elapsed_seconds=previous["elapsed_seconds"])
    started = time.monotonic()

    def save():
        state["updated_at"] = now()
        state["elapsed_seconds"] = round(previous["elapsed_seconds"] + time.monotonic() - started, 3)
        temporary = status.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8", newline="\n") as stream:
            json.dump(state, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        temporary.replace(status)

    env = dict(os.environ, PYTHONFAULTHANDLER="1", PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(source),
               OMP_NUM_THREADS="4", MKL_NUM_THREADS="4")
    env["PATH"] = original["torch_DLL_dir"] + os.pathsep + "D:/receipt-feedback-loop-runtime/gpu-ocr-pilot/cudnn-8.9.6.50" + os.pathsep + env["PATH"]
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    idle_guard = None
    try:
        if os.name == "nt":
            idle_guard = ctypes.windll.kernel32.SetThreadExecutionState
            idle_guard.argtypes, idle_guard.restype = [ctypes.c_uint], ctypes.c_uint
            state["system_idle_sleep_prevention"] = bool(idle_guard(0x80000001))
        save()
        for item in recovery["remaining_jobs"]:
            version, phase = item["model_version"], time.monotonic()
            state.update(status="evaluating", stage="locked_test_quality", current_model=version,
                         current_model_started_at=now(), current_model_elapsed_seconds=0)
            logs = recovery_path.parent / version
            logs.mkdir(exist_ok=False)
            with (logs / "stdout.log").open("x", encoding="utf-8") as out, (logs / "stderr.log").open("x", encoding="utf-8") as err:
                process = subprocess.Popen(item["command"], cwd=source, env=env, stdout=out, stderr=err, creationflags=flags)
                state["current_worker_pid"] = process.pid
                save()
                while process.poll() is None:
                    state["current_model_elapsed_seconds"] = round(time.monotonic() - phase, 3)
                    save()
                    time.sleep(5)
            state["last_exit_code"] = process.returncode
            if process.returncode != 0:
                raise RuntimeError(f"{version} final-test CLI exited {process.returncode}")
            metric, hashes = completed_files(item["output"], version, plan, lock, sample_ids)
            metrics.append(metric)
            state["models_completed"].append({"model_version": version, "elapsed_seconds": round(time.monotonic() - phase, 3),
                                               "metrics_file": str(Path(item["output"]) / "metrics.json"), "exit_code": 0,
                                               "result_sha256": hashes, "recovery_manifest": str(recovery_path)})
            state["current_worker_pid"] = None
            save()
        fields = ["model_version", "backend", "evaluation_split", "bundle_sha256", "protocol_sha256", "final_lock_sha256",
                  "yolo_map50", "ocr_line_accuracy", "ocr_cer", "end_to_end_accuracy", "end_to_end_f1", "total_amount_accuracy",
                  "test_images", "legible_GT_lines", "amount_truth_count"]
        output = Path(original["output_root"])
        with (output / "test-quality-ledger.csv").open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for metric in metrics:
                row = {key: metric[key] for key in fields if key in metric}
                row.update(test_images=100, legible_GT_lines=1325, amount_truth_count=94)
                writer.writerow(row)
        write_new(output / "completion-summary.json", {
            "status": "completed", "completed_at": now(), "protocol_sha256": plan["protocol_sha256"],
            "final_lock_sha256": lock["final_lock_sha256"], "test_dataset": "locked-test-v1", "results": metrics,
            "scope": "final test quality only; not deployment admission or test latency",
            "raw_predictions_and_truth_remain_private_on_D": True, "recovery_manifest": str(recovery_path),
        })
        state.update(status="completed", stage="completed", current_model=None, finished_at=now(), exit_code=0)
        save()
    except BaseException as error:
        state.update(status="failed", stage="failed", error_type=type(error).__name__, finished_at=now(), exit_code=1)
        save()
        traceback.print_exc()
        raise
    finally:
        if idle_guard:
            idle_guard(0x80000000)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recovery-manifest", type=Path, required=True)
    parser.add_argument("--check", action="store_true", help="Verify frozen inputs and preservation; do not start evaluation")
    args = parser.parse_args()
    if args.check:
        recovery, _, _, _, _, _, _ = validate(args.recovery_manifest)
        reject_live_test_workers(Path(recovery["original_launch"]).parent)
        print(json.dumps({"status": "recovery_preflight_passed", "completed_models_preserved": [r["model_version"] for r in recovery["completed_models"]],
                          "remaining_models": [r["model_version"] for r in recovery["remaining_jobs"]],
                          "frozen_model_data_source_and_plan_unchanged": True, "evaluation_started": False}))
    else:
        run(args.recovery_manifest)
