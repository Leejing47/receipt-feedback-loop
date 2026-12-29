"""Verify and package the actual R0 outputs; never train or alter frozen artifacts."""

from __future__ import annotations

import csv
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.bundle import verify_bundle
from receipt_b.evaluation import admission_check
from receipt_b.io import read_json, sha256_file, utc_now, write_json
from receipt_b.protocol import verify_lock
from receipt_b.reporting import record_result


def main():
    protocol = read_json(ROOT / "artifacts/protocol.json")
    verify_lock(protocol)
    bundle = verify_bundle(ROOT / "models/R0")
    status = read_json(ROOT / "outputs/training/R0/status.json")
    run = read_json(ROOT / "runs/R0/run.json")
    assert status["status"] == "completed" and run["status"] == "trained"
    assert bundle["model_version"] == "R0"
    assert bundle["protocol_sha256"] == protocol["protocol_sha256"]
    assert bundle["code_commit"] == protocol["code_commit"] == run["code_commit"]
    assert sha256_file(ROOT / "runs/R0/detector/weights/best.pt") == bundle["yolo_weight_sha256"]
    assert sha256_file(ROOT / "runs/R0/ocr/best_accuracy.pdparams") == bundle["ocr_weight_sha256"]
    out = ROOT / "outputs/r0_handoff/v1"
    public = ROOT / "artifacts/R0"
    if out.exists() or public.exists():
        raise FileExistsError("Keep existing handoffs immutable; select a new version for a retry.")
    out.mkdir(parents=True)
    public.mkdir(parents=True)
    package = out / "package"
    shutil.copytree(ROOT / "models/R0", package / "models/R0")
    (package / "artifacts").mkdir()
    for name in ("protocol.json", "selection-policy-v1.json"):
        shutil.copyfile(ROOT / "artifacts" / name, package / "artifacts" / name)
    for name, path in (("bundle.json", ROOT / "models/R0/bundle.json"),
                       ("run.json", ROOT / "runs/R0/run.json")):
        shutil.copyfile(path, public / name)
    summary = {"schema_version": "receipt-r0-handoff-v1", "recorded_at": utc_now(),
               "model_version": "R0", "protocol_sha256": protocol["protocol_sha256"],
               "bundle_sha256": bundle["bundle_sha256"], "code_commit": bundle["code_commit"],
               "measurement_owner": "B", "deployment_target_authoritative": False,
               "deployment_admitted": False, "next_action": "C target replay and controlled real-error feedback collection",
               "training_images": 24, "training_lines": 430, "validation_images": 6,
               "validation_lines": 157, "backends": {}}
    for backend in ("torch", "onnx"):
        src = ROOT / "outputs/R0/preliminary-validation" / backend
        metrics, benchmark = read_json(src / "metrics.json"), read_json(src / "benchmark.json")
        assert metrics["counts"]["images"] == 6 and metrics["counts"]["legible_gt_lines"] == 157
        assert metrics["bundle_sha256"] == benchmark["bundle_sha256"] == bundle["bundle_sha256"]
        assert metrics["measurement_owner"] == benchmark["measurement_owner"] == "B"
        assert not metrics["deployment_target_authoritative"] and not benchmark["deployment_target_authoritative"]
        gate = admission_check(metrics, benchmark, protocol)
        assert gate["eligible"] is False
        gate.update({"measurement_owner": "B", "deployment_target_authoritative": False,
                     "note": "B preliminary threshold check only; C target replay still required."})
        dest = public / "B-preliminary-validation" / backend
        dest.mkdir(parents=True)
        for name in ("metrics.json", "benchmark.json"):
            shutil.copyfile(src / name, dest / name)
        write_json(dest / "admission-B.json", gate)
        record_result(ROOT / "runs/R0/run.json", src / "metrics.json", src / "benchmark.json",
                      public / "B-validation-ledger.csv")
        denominator = metrics["counts"]["legible_gt_lines"]
        numerators = {"ocr_correct_lines": round(metrics["ocr_line_accuracy"] * denominator),
                      "end_to_end_correct_lines": round(metrics["end_to_end_accuracy"] * denominator),
                      "correct_total_receipts": round(metrics["total_amount_accuracy"] * metrics["counts"]["receipts_with_total_truth"])}
        assert numerators == {"ocr_correct_lines": 147, "end_to_end_correct_lines": 81, "correct_total_receipts": 4}
        summary["backends"][backend] = {
            **{key: metrics[key] for key in ("yolo_map50", "ocr_line_accuracy", "end_to_end_accuracy", "total_amount_accuracy")},
            **numerators, "line_denominator": denominator, "amount_denominator": 6,
            "latency_p95_ms": benchmark["latency_p95_ms"], "failed_checks": gate["failed_checks"]}
    ledger = public / "B-validation-ledger.csv"
    with ledger.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
        fields = list(rows[0])
    for row in rows:
        row["notes"] = "B-machine preliminary measurement; not C deployment admission; one R0 model with two backends"
    with ledger.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    write_json(public / "handoff-summary.json", summary)
    shutil.copytree(public / "B-preliminary-validation", package / "B-preliminary-validation")
    shutil.copyfile(public / "handoff-summary.json", package / "handoff-summary.json")
    shutil.copyfile(ledger, package / ledger.name)
    (out / "package-location.txt").write_text(str(package) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    print("Actual immutable bundle verified. Handoff preparation complete; archive assembly follows separately.")


if __name__ == "__main__":
    main()
