"""Write measured results only; keep validation and final test ledgers separate."""

import csv
import json
from pathlib import Path

from .io import read_json

FIELDS = ["round", "branch", "dataset_version", "model_version", "evaluation_split", "backend",
          "train_image_count", "train_line_count", "added_image_count", "added_line_count", "selection_reason", "annotation_minutes",
          "yolo_map50", "ocr_line_accuracy", "ocr_cer", "end_to_end_accuracy", "total_amount_accuracy",
          "latency_median_ms", "latency_p95_ms", "model_bytes", "hardware", "cpu_threads", "detector_device", "ocr_device",
          "delta_map50", "delta_ocr_pp", "delta_e2e_pp",
          "locked_test_sha256", "config_sha256", "code_commit", "protocol_sha256", "bundle_sha256",
          "missing_box", "wrong_box", "wrong_text", "total_amount_errors", "notes"]


def record_result(run_path, metrics_path, benchmark_path, output, annotation_minutes=None):
    run, metrics, benchmark = read_json(run_path), read_json(metrics_path), read_json(benchmark_path)
    for key in ("model_version", "protocol_sha256", "locked_test_sha256"):
        if run[key] != metrics[key] or metrics[key] != benchmark[key]:
            raise ValueError("Run, quality and latency records do not describe the same experiment.")
    for key in ("bundle_sha256", "evaluation_split", "backend"):
        if metrics[key] != benchmark[key]:
            raise ValueError("Quality and latency records differ: " + key)
    if run["status"] != "trained":
        raise ValueError("Cannot record an untrained or synthetic run as an experiment result.")
    if annotation_minutes is not None and annotation_minutes < 0:
        raise ValueError("Annotation time cannot be negative.")
    output = Path(output)
    rows = []
    if output.exists():
        with output.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
    for old in rows:
        if old["evaluation_split"] != metrics["evaluation_split"] or old["protocol_sha256"] != metrics["protocol_sha256"]:
            raise ValueError("Use separate CSV ledgers for different evaluation splits/protocols.")
        if (old["model_version"], old["backend"]) == (metrics["model_version"], metrics["backend"]):
            raise ValueError("This model/backend already has a recorded result; do not overwrite history.")
    result = {key: metrics.get(key, "") for key in FIELDS}
    result.update({"round": run["round"], "branch": run["branch"], "dataset_version": run["dataset_version"],
        "train_image_count": run["train_image_count"], "train_line_count": run.get("train_crop_count", ""),
        "added_image_count": 0 if run["round"] == 0 else 20,
        "added_line_count": "", "annotation_minutes": "" if annotation_minutes is None else annotation_minutes,
        "selection_reason": {"R0": "cold_start", "FB": "user_feedback", "UC": "model_uncertainty", "RD": "random"}[run["branch"]],
        "config_sha256": run["training_config_sha256"], "notes": "",
        **{key: benchmark[key] for key in ("latency_median_ms", "latency_p95_ms", "model_bytes")},
        **{key: metrics["error_counts"][key] for key in ("missing_box", "wrong_box", "wrong_text")},
        "total_amount_errors": metrics["error_counts"]["total_amount"],
        "hardware": json.dumps(benchmark.get("hardware", {}), ensure_ascii=False, sort_keys=True),
        **{key: benchmark.get("health", {}).get(key, "") for key in ("cpu_threads", "detector_device", "ocr_device")}})
    previous_version = "R0" if run["round"] == 1 else run["branch"] + str(run["round"] - 1)
    previous = next((old for old in rows if old["model_version"] == previous_version and old["backend"] == metrics["backend"]), None)
    if previous and previous.get("train_line_count") not in (None, "") and result["train_line_count"] != "":
        result["added_line_count"] = int(result["train_line_count"]) - int(previous["train_line_count"])
    for metric, delta, scale in (("yolo_map50", "delta_map50", 1), ("ocr_line_accuracy", "delta_ocr_pp", 100),
                                  ("end_to_end_accuracy", "delta_e2e_pp", 100)):
        result[delta] = ((float(result[metric]) - float(previous[metric])) * scale
                         if previous and result[metric] is not None and previous[metric] != "" else "")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows + [result])
    return result


def make_report(ledger, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    with Path(ledger).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError("No actual experiment results to plot.")
    if len({(row["evaluation_split"], row["protocol_sha256"], row["locked_test_sha256"]) for row in rows}) != 1:
        raise ValueError("Cannot compare results from different splits/protocols/test locks.")
    if len({(row.get("hardware"), row.get("cpu_threads"), row.get("detector_device"), row.get("ocr_device")) for row in rows}) != 1:
        raise ValueError("Different timing hardware/devices/threads require separate comparison ledgers.")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    primary = [row for row in rows if row["backend"] == "torch"]
    strategy = "UC" if any(row["branch"] == "UC" for row in primary) else "FB"
    expected = {"R0"} | {branch + str(n) for branch in (strategy, "RD") for n in range(1, 4)}
    complete = {row["model_version"] for row in primary} == expected
    label = rows[0]["evaluation_split"] + (" / seven models" if complete else " / incomplete measured runs")
    fig, axes = plt.subplots(2, 2, figsize=(11, 8))
    for axis, metric in zip(axes.flat, ("yolo_map50", "ocr_line_accuracy", "end_to_end_accuracy", "total_amount_accuracy")):
        for branch in (strategy, "RD"):
            values = sorted([row for row in primary if row["branch"] in {"R0", branch} and row[metric] != ""], key=lambda row: int(row["round"]))
            if values:
                axis.plot([int(row["train_image_count"]) for row in values], [float(row[metric]) for row in values], "o-", label=branch)
        axis.set(xlabel="Training receipt count", ylabel=metric, ylim=(0, 1.05))
        axis.grid(alpha=0.25)
        if axis.lines:
            axis.legend()
    fig.suptitle(label)
    fig.tight_layout()
    fig.savefig(output / "quality_curves.png", dpi=180)
    plt.close(fig)
    fig, axis = plt.subplots(figsize=(9, 6))
    for row in rows:
        axis.scatter(float(row["latency_median_ms"]), float(row["end_to_end_accuracy"]))
        axis.annotate(row["model_version"] + "/" + row["backend"],
                      (float(row["latency_median_ms"]), float(row["end_to_end_accuracy"])), fontsize=8)
    axis.set(xlabel="Full pipeline median latency (ms)", ylabel="End-to-end strict line recall", title=label)
    fig.tight_layout()
    fig.savefig(output / "accuracy_latency.png", dpi=180)
    plt.close(fig)
    fig, axis = plt.subplots(figsize=(11, 6))
    bottom = [0] * len(primary)
    for category in ("missing_box", "wrong_box", "wrong_text", "total_amount_errors"):
        values = [int(row[category]) for row in primary]
        axis.bar([row["model_version"] for row in primary], values, bottom=bottom, label=category)
        bottom = [a + b for a, b in zip(bottom, values)]
    axis.set(ylabel="Error count (categories use different denominators)", title=label)
    axis.legend()
    fig.tight_layout()
    fig.savefig(output / "error_distribution.png", dpi=180)
    plt.close(fig)
    comparison = ["# 同预算策略差", "", "评估集合：`" + rows[0]["evaluation_split"] + "`。", "",
                  "每轮比较同预算的两个独立分支；单个种子的差值不构成统计显著性结论。", "",
                  "| 轮次 | 指标 | " + strategy + " | RD | 差值 |", "| --- | --- | ---: | ---: | ---: |"]
    for number in range(1, 4):
        left = next((r for r in primary if r["model_version"] == strategy + str(number)), None)
        right = next((r for r in primary if r["model_version"] == "RD" + str(number)), None)
        if left and right:
            for metric in ("yolo_map50", "ocr_line_accuracy", "end_to_end_accuracy", "total_amount_accuracy"):
                if left[metric] != "" and right[metric] != "":
                    comparison.append("| {} | {} | {:.6f} | {:.6f} | {:+.6f} |".format(
                        number, metric, float(left[metric]), float(right[metric]), float(left[metric]) - float(right[metric])))
    comparison.extend(["", "七个主模型是否齐全：" + ("是" if complete else "否，图中仅展示已有实测记录"), ""])
    (output / "comparison.md").write_text("\n".join(comparison), encoding="utf-8")
    return {"output": str(output), "measured_rows": len(rows), "seven_primary_models_complete": complete}
