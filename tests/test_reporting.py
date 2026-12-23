"""All numeric values here are synthetic test fixtures saved only under pytest tmp_path."""

import csv

import pytest

from receipt_b.io import write_json
from receipt_b.reporting import make_report, record_result


def synthetic_record_paths(tmp_path):
    run = {"status": "trained", "model_version": "R0", "protocol_sha256": "a" * 64,
           "locked_test_sha256": "b" * 64, "branch": "R0", "round": 0,
           "dataset_version": "SYNTHETIC_TEST_ONLY", "train_image_count": 24,
           "training_config_sha256": "c" * 64}
    metrics = {"model_version": "R0", "protocol_sha256": "a" * 64, "locked_test_sha256": "b" * 64,
               "bundle_sha256": "d" * 64, "evaluation_split": "val", "backend": "torch", "code_commit": "e" * 40,
               "yolo_map50": 0.4, "ocr_line_accuracy": 0.6, "ocr_cer": 0.2,
               "end_to_end_accuracy": 0.3, "total_amount_accuracy": 0.5,
               "error_counts": {"missing_box": 2, "wrong_box": 1, "wrong_text": 3, "total_amount": 1}}
    benchmark = {key: metrics[key] for key in ("model_version", "protocol_sha256", "locked_test_sha256", "bundle_sha256", "evaluation_split", "backend")}
    benchmark.update({"latency_median_ms": 100, "latency_p95_ms": 120, "model_bytes": 1000})
    paths = [tmp_path / name for name in ("run.json", "metrics.json", "benchmark.json")]
    for path, value in zip(paths, (run, metrics, benchmark)):
        write_json(path, value)
    return paths


def test_measured_ledger_rejects_duplicate_result_and_keeps_unknown_time_blank(tmp_path):
    paths = synthetic_record_paths(tmp_path)
    ledger = tmp_path / "SYNTHETIC_TEST_ONLY.csv"
    result = record_result(*paths, ledger)
    assert result["annotation_minutes"] == "" and result["added_line_count"] == ""
    with pytest.raises(ValueError, match="already has a recorded result"):
        record_result(*paths, ledger)


def test_report_marks_incomplete_experiment_and_outputs_real_plot_files(tmp_path):
    paths = synthetic_record_paths(tmp_path)
    ledger = tmp_path / "SYNTHETIC_TEST_ONLY.csv"
    record_result(*paths, ledger)
    output = tmp_path / "plots"
    result = make_report(ledger, output)
    assert result["seven_primary_models_complete"] is False
    assert "否" in (output / "comparison.md").read_text(encoding="utf-8")
    assert (output / "quality_curves.png").read_bytes().startswith(b"\x89PNG")
