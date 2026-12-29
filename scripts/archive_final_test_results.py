"""Audit saved final-test predictions and publish aggregate-only results.

Does not perform inference, change frozen inputs, or expose receipt-level truth.
"""

from collections import defaultdict
import csv
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
BASE = Path("D:/receipt-feedback-loop-runtime/formal-gpu-v1")
SOURCE = BASE / "source"
sys.path.insert(0, str(SOURCE))
from receipt_b.bundle import verify_bundle
from receipt_b.evaluation import authorize_evaluation
from receipt_b.io import read_json, read_jsonl, sha256_file, write_json
from receipt_b.metrics import evaluate_predictions
from receipt_b.postprocess import extract_total
sys.path.insert(0, str(ROOT / "scripts"))
from resume_final_test_queue import completed_files


def write_csv(path, rows):
    with Path(path).open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    state = read_json(BASE / "jobs/final-test/status.json")
    launch = read_json(BASE / "jobs/final-test/launch.json")
    plan, lock = read_json(launch["plan"]), read_json(launch["final_lock"])
    assert state["status"] == "completed" and state["exit_code"] == 0
    assert sha256_file(launch["plan"]) == launch["plan_file_sha256"]
    assert sha256_file(launch["final_lock"]) == launch["final_lock_file_sha256"]
    assert subprocess.check_output(["git", "-C", str(SOURCE), "rev-parse", "HEAD"], text=True).strip() == plan["source_commit"]
    assert not subprocess.check_output(["git", "-C", str(SOURCE), "status", "--porcelain"]).strip()
    versions = plan["primary_models"]
    assert [m["model_version"] for m in state["models_completed"]] == versions
    assert all(m["exit_code"] == 0 for m in state["models_completed"])
    bundles = {v: verify_bundle(SOURCE / "models" / v) for v in versions}
    assert {v: b["bundle_sha256"] for v, b in bundles.items()} == lock["models"]
    protocol = read_json(BASE / "artifacts/protocol.json")
    snapshot = SOURCE / "data/snapshots/locked-test-v1/snapshot.json"
    _, samples = authorize_evaluation(snapshot, protocol, bundles[versions[0]], "test", lock)
    truths = {r["sample_id"]: read_json(snapshot.parent / r["annotation_path"]) for r in samples}
    assert len(truths) == 100
    raw_output = Path(launch["output_root"])
    original_summary = read_json(raw_output / "completion-summary.json")
    validation_rows = list(csv.DictReader((ROOT / "artifacts/local-gpu-v1/validation-ledger.csv").open(encoding="utf-8-sig")))
    assert len(validation_rows) == 14
    val = {r["model_version"]: r for r in validation_rows if r["backend"] == "torch"}
    preflight = read_json(ROOT / "artifacts/local-gpu-v1/final-test/recovery-preflight-20261229.json")
    summaries, all_metrics, checksums, image_errors, amount_cases = [], [], {}, [], []
    keys = ["yolo_map50", "ocr_line_accuracy", "end_to_end_accuracy", "total_amount_accuracy"]
    for record in state["models_completed"]:
        version = record["model_version"]
        folder = Path(record["metrics_file"]).parent
        metrics, hashes = completed_files(folder, version, plan, lock, set(truths))
        expected_hashes = record.get("result_sha256") or preflight["preserved_result_file_hashes"].get(version)
        assert hashes == expected_hashes
        checksums[version] = hashes
        predictions, crops = read_jsonl(folder / "predictions.jsonl"), read_jsonl(folder / "gt_crop_predictions.jsonl")
        ap = evaluate_predictions(truths, predictions, crops, plan["match_iou"])["yolo_map50"]
        operating = []
        for prediction in predictions:
            item = dict(prediction)
            item["lines"] = [line for line in item["lines"] if line["det_confidence"] >= plan["confidence"]]
            item.update(extract_total(item["lines"]))
            operating.append(item)
        replay = evaluate_predictions(truths, operating, crops, plan["match_iou"])
        replay["yolo_map50"] = ap
        for key, value in replay.items():
            assert value == metrics[key], version + ": " + key
        by_sample = defaultdict(list)
        for row in crops:
            by_sample[row["sample_id"]].append(row)
        error_sums = defaultdict(int)
        for item in operating:
            sample_id = item["sample_id"]
            one = evaluate_predictions({sample_id: truths[sample_id]}, [item], by_sample[sample_id], plan["match_iou"])
            for key, value in one["error_counts"].items():
                error_sums[key] += value
            image_errors.append({"model_version": version, "sample_id": sample_id,
                                 "legible_GT_lines": one["counts"]["legible_gt_lines"], **one["error_counts"]})
            if one["error_counts"]["total_amount"]:
                line_ids = set(item["total_source_line_ids"])
                amount_cases.append({"model_version": version, "sample_id": sample_id,
                                     "truth_total": truths[sample_id]["total_amount"], "predicted_total": item["total_amount"],
                                     "source_lines": [line for line in item["lines"] if line["line_id"] in line_ids]})
        assert dict(error_sums) == metrics["error_counts"]
        all_metrics.append(metrics)
        summaries.append({"model_version": version, "train_images": int(val[version]["train_image_count"]),
                          **{key: metrics[key] for key in keys}, "ocr_cer": metrics["ocr_cer"],
                          "GT_OCR_correct": round(metrics["ocr_line_accuracy"] * 1325),
                          "end_to_end_correct": round(metrics["end_to_end_accuracy"] * 1325),
                          "total_correct": round(metrics["total_amount_accuracy"] * 94),
                          "bundle_sha256": metrics["bundle_sha256"]})
    assert all_metrics == original_summary["results"]
    original_ledger = list(csv.DictReader((raw_output / "test-quality-ledger.csv").open(encoding="utf-8-sig")))
    assert [r["model_version"] for r in original_ledger] == versions
    for row, metric in zip(original_ledger, all_metrics):
        assert all(float(row[key]) == metric[key] for key in keys)
    private = BASE / "analysis/seven-model-final-test"
    private.mkdir(parents=True, exist_ok=False)
    write_csv(private / "per-image-errors.csv", image_errors)
    write_json(private / "amount-error-cases.json", {"scope": "private locked-test audit; do not share raw cases with C", "cases": amount_cases})
    output = ROOT / "artifacts/local-gpu-v1/seven-model-final-test"
    output.mkdir(parents=True, exist_ok=False)
    for name in ["test-quality-ledger.csv", "completion-summary.json"]:
        shutil.copy2(raw_output / name, output / name)
    for record in state["models_completed"]:
        folder = output / "results" / record["model_version"]
        folder.mkdir(parents=True)
        shutil.copy2(record["metrics_file"], folder / "metrics.json")
    write_csv(output / "metrics-summary.csv", summaries)
    by_version = {row["model_version"]: row for row in summaries}
    deltas, marginal, gaps = [], [], []
    for number in range(1, 4):
        left, right = by_version["FB" + str(number)], by_version["RD" + str(number)]
        for key in keys:
            deltas.append({"round": number, "train_images": left["train_images"], "metric": key,
                           "FB": left[key], "RD": right[key], "FB_minus_RD_percentage_points": (left[key] - right[key]) * 100})
    for branch in ["FB", "RD"]:
        for number in range(1, 4):
            current = by_version[branch + str(number)]
            previous = by_version["R0" if number == 1 else branch + str(number - 1)]
            marginal.append({"model_version": current["model_version"], "added_images": 20,
                             **{key + "_delta_pp": (current[key] - previous[key]) * 100 for key in keys}})
    for row in summaries:
        for key in keys:
            validation_value = float(val[row["model_version"]][key])
            gaps.append({"model_version": row["model_version"], "metric": key, "validation": validation_value,
                         "test": row[key], "test_minus_validation_percentage_points": (row[key] - validation_value) * 100})
    write_csv(output / "same-budget-deltas.csv", deltas)
    write_csv(output / "marginal-gains.csv", marginal)
    write_csv(output / "validation-test-gap.csv", gaps)
    write_csv(output / "error-counts.csv", [{"model_version": m["model_version"], **m["error_counts"]} for m in all_metrics])
    audit = {"checked_at": datetime.now(timezone.utc).isoformat(), "status": "all_final_metrics_reproduced",
             "model_count": 7, "full_inference_reruns": 0, "saved_prediction_sets_replayed": 7,
             "private_per_image_error_rows": len(image_errors), "all_error_sums_match": True,
             "preserved_result_sha256": checksums, "original_source_commit": plan["source_commit"],
             "frozen_plan_file_sha256": launch["plan_file_sha256"], "final_model_lock_sha256": lock["final_lock_sha256"],
             "private_per_image_errors": str(private / "per-image-errors.csv"),
             "private_per_image_errors_sha256": sha256_file(private / "per-image-errors.csv"),
             "private_amount_cases": str(private / "amount-error-cases.json"),
             "private_amount_cases_sha256": sha256_file(private / "amount-error-cases.json"),
             "raw_test_content_uploaded": False, "source_models_protocol_or_thresholds_changed": False}
    write_json(output / "offline-replay-audit.json", audit)
    write_json(output / "summary.json", {"status": "completed", "finished_at": state["finished_at"],
        "scope": "seven frozen models; Torch CPU4; independent locked test quality only",
        "test_images": 100, "legible_GT_lines": 1325, "known_amount_truths": 94, "unknown_amount_truths": 6,
        "protocol_sha256": plan["protocol_sha256"], "final_lock_sha256": lock["final_lock_sha256"],
        "locked_test_sha256": plan["locked_test_sha256"], "metrics": summaries,
        "original_test_ledger_sha256": sha256_file(raw_output / "test-quality-ledger.csv"),
        "test_used_for_deployment_admission": False, "test_latency_measured": False,
        "all_models_production_admitted": False, "all_saved_metrics_reproduced": True})
    os.environ.setdefault("MPLCONFIGDIR", str(BASE.parent / "cache/matplotlib"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    labels = ["Detection AP50", "GT-crop strict OCR", "End-to-end strict line recall", "Receipt total accuracy (94 known)"]
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
    for axis, key, label in zip(axes.flat, keys, labels):
        for branch, color in [("FB", "#2465bd"), ("RD", "#d56b22")]:
            group = [by_version["R0"]] + [by_version[branch + str(n)] for n in range(1, 4)]
            axis.plot([r["train_images"] for r in group], [r[key] * 100 for r in group], "o-", label=branch, color=color)
        axis.set(xlabel="Training receipt count", ylabel="Percent", title=label, ylim=(0, 100), xticks=[24, 44, 64, 84])
        axis.grid(alpha=.25)
        axis.legend()
    fig.suptitle("Locked test: 100 receipts / 7 frozen models / Torch CPU4")
    fig.tight_layout()
    fig.savefig(output / "quality_curves.png", dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
    for axis, category in zip(axes.flat, ["missing_box", "wrong_box", "wrong_text", "total_amount"]):
        axis.bar(versions, [m["error_counts"][category] for m in all_metrics], color=["#7b8794"] + ["#2465bd"] * 3 + ["#d56b22"] * 3)
        axis.set(title=category, ylabel="Error count (category-specific denominator)")
        axis.grid(axis="y", alpha=.2)
    fig.suptitle("Locked-test error counts: separate axes; categories do not share denominators")
    fig.tight_layout()
    fig.savefig(output / "error_distribution.png", dpi=180)
    plt.close(fig)
    fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
    for axis, key, label in zip(axes.flat, keys, labels):
        x = list(range(7))
        axis.bar([n-.18 for n in x], [float(val[v][key])*100 for v in versions], width=.36, label="Validation: 6 receipts", color="#8696ad")
        axis.bar([n+.18 for n in x], [by_version[v][key]*100 for v in versions], width=.36, label="Test: 100 receipts", color="#2465bd")
        axis.set(xticks=x, xticklabels=versions, ylim=(0, 100), title=label, ylabel="Percent")
        axis.legend(fontsize=8)
    fig.suptitle("Different evaluation sets: validation results do not establish test quality")
    fig.tight_layout()
    fig.savefig(output / "validation_test_comparison.png", dpi=180)
    plt.close(fig)
    print(json.dumps({"status": "completed_and_audited", "finished_at": state["finished_at"], "models": 7,
                      "saved_prediction_sets_replayed": 7, "private_per_image_rows": len(image_errors),
                      "public_output": str(output), "raw_test_content_uploaded": False,
                      "metrics": summaries, "same_budget_FB3_minus_RD3_pp": {key: (by_version["FB3"][key]-by_version["RD3"][key])*100 for key in keys}},
                     ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
