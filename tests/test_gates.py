import copy

import pytest

from receipt_b.bundle import verify_bundle
from receipt_b.evaluation import admission_check, authorize_evaluation
from receipt_b.io import digest, sha256_file, write_json
from receipt_b.pipeline import ReceiptModel


def test_test_truth_gate_runs_before_any_test_file_is_opened(protocol):
    with pytest.raises(ValueError, match="Test truth is locked"):
        authorize_evaluation("missing_test_labels_must_never_be_opened.json", protocol,
                             {"protocol_sha256": protocol["protocol_sha256"]}, "test")


def test_service_health_is_not_ready_before_loading_real_models():
    assert ReceiptModel().health()["ready"] is False
    with pytest.raises(RuntimeError, match="actual trained bundle"):
        ReceiptModel().predict("missing_image.png")


def test_bundle_detects_modified_or_unlisted_files(tmp_path):
    directory = tmp_path / "bundle"
    directory.mkdir()
    (directory / "synthetic.bin").write_bytes(b"TEST_FIXTURE_NOT_A_MODEL")
    metadata = {"files": {"synthetic.bin": sha256_file(directory / "synthetic.bin")}}
    metadata["bundle_sha256"] = digest(metadata)
    write_json(directory / "bundle.json", metadata)
    assert verify_bundle(directory)["bundle_sha256"] == metadata["bundle_sha256"]
    (directory / "unexpected.txt").write_text("extra")
    with pytest.raises(ValueError, match="unlisted"):
        verify_bundle(directory)
    (directory / "unexpected.txt").unlink()
    (directory / "synthetic.bin").write_bytes(b"modified")
    with pytest.raises(ValueError, match="file changed"):
        verify_bundle(directory)


def test_admission_uses_validation_only_and_reports_failed_thresholds(protocol):
    metrics = {"evaluation_split": "val", "model_version": "R0", "bundle_sha256": "d" * 64,
               "protocol_sha256": protocol["protocol_sha256"], "validation_sha256": protocol["validation_sha256"],
               "backend": "torch", "yolo_map50": 0.4, "ocr_line_accuracy": 0.8,
               "end_to_end_accuracy": 0.3, "total_amount_accuracy": 0.7}
    benchmark = {key: metrics[key] for key in ("evaluation_split", "model_version", "bundle_sha256", "protocol_sha256", "backend")}
    benchmark["latency_p95_ms"] = 1000
    assert admission_check(metrics, benchmark, protocol)["eligible"] is True
    metrics["ocr_line_accuracy"] = 0.1
    assert admission_check(metrics, benchmark, protocol)["failed_checks"] == ["ocr_line_accuracy"]
    metrics["evaluation_split"] = "test"
    with pytest.raises(ValueError, match="fixed validation"):
        admission_check(metrics, benchmark, protocol)
