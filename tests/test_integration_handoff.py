"""A runnable compatibility model must remain distinguishable from an admitted R0."""

import pytest
from types import SimpleNamespace
from unittest.mock import Mock
from PIL import Image

from receipt_b.evaluation import admission_check
from receipt_b.pipeline import ReceiptModel


def test_loaded_integration_model_is_ready_without_deployment_admission():
    model = ReceiptModel()
    model.metadata = {"model_version": "C-INTEGRATION-v000-e1", "bundle_sha256": "a" * 64,
                      "artifact_purpose": "integration_only", "admission_status": "integration_only_not_for_deployment"}
    model.detector, model.ocr = object(), object()
    health = model.health()
    assert health["ready"] is True
    assert health["artifact_purpose"] == "integration_only"
    assert health["admission_status"] == "integration_only_not_for_deployment"


def test_existing_bundle_health_keeps_validation_required():
    model = ReceiptModel()
    model.metadata = {"model_version": "R0", "bundle_sha256": "b" * 64}
    assert model.health()["artifact_purpose"] == "formal_experiment"
    assert model.health()["admission_status"] == "requires_separate_validation"


@pytest.mark.parametrize("which", ["quality", "timing"])
def test_either_integration_result_is_rejected_without_a_frozen_protocol(which):
    quality, timing = {}, {}
    (quality if which == "quality" else timing)["artifact_purpose"] = "integration_only"
    decision = admission_check(quality, timing, {})
    assert decision["eligible"] is False
    assert decision["failed_checks"] == ["integration_only"]


def test_clipped_empty_torch_detections_do_not_reach_ocr():
    model = ReceiptModel()
    model.metadata = {"model_version": "C-INTEGRATION-v000-e1", "bundle_sha256": "a" * 64,
                      "protocol_sha256": None, "artifact_purpose": "integration_only",
                      "config": {"inference": {"confidence": 0.25, "nms_iou": 0.7, "max_detections": 300},
                                 "detector": {"imgsz": 320}}}
    xyxy, scores = Mock(), Mock()
    xyxy.cpu.return_value.tolist.return_value = [[0, 0, 0, 12], [2, 4, 15, 4], [2, 4, 25, 14]]
    scores.cpu.return_value.tolist.return_value = [0.8, 0.7, 0.6]
    model.detector = SimpleNamespace(predict=lambda **kwargs: [SimpleNamespace(boxes=SimpleNamespace(xyxy=xyxy, conf=scores))])
    model.ocr = object()
    model.recognize_crops = Mock(return_value=[("visible text", 0.9)])
    result = model.predict(Image.new("RGB", (40, 30)), sample_id="edge-box-case")
    received_crops = model.recognize_crops.call_args.args[0]
    assert [crop.size for crop in received_crops] == [(23, 10)]
    assert len(result["lines"]) == 1
    assert result["lines"][0]["bbox"] == [2, 4, 25, 14]
    assert result["lines"][0]["text"] == "visible text"
