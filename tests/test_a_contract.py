import copy
import json
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

from receipt_b.dataset import validate_annotation, validate_reviewed_sample, validate_snapshot
from receipt_b.io import read_json, sha256_file, write_json
from receipt_b.label_studio import to_label_studio_prediction
from receipt_b.metrics import evaluate_predictions


def annotation():
    return {"lines": [{"line_id": "readable", "bbox": [0, 0, 50, 10], "text": "TOTAL 100", "legible": True},
                      {"line_id": "unreadable", "bbox": [0, 20, 50, 30], "text": "", "legible": False}],
            "total_amount": "100"}


def prediction():
    return {"sample_id": "SYNTHETIC_TEST_ONLY", "model_version": "R0", "width": 1000, "height": 500,
            "lines": [{"line_id": "pred-0", "bbox": [100, 50, 400, 100],
                       "text": "EXAMPLE ONLY", "det_confidence": 0.9, "rec_confidence": 0.8}]}


def test_unreadable_box_retained_and_excluded_from_ocr_denominator():
    truth = annotation()
    stats = validate_annotation(truth, 100, 50)
    assert stats["detection_boxes"] == 2 and stats["legible_lines"] == 1 and stats["unreadable_lines"] == 1
    result = evaluate_predictions({"sample": truth}, [{"sample_id": "sample", "lines": [
        {"bbox": [0, 0, 50, 10], "text": "TOTAL 100", "det_confidence": 0.9}], "total_amount": "100"}],
        [{"sample_id": "sample", "line_id": "readable", "text": "TOTAL 100"}])
    assert result["counts"]["ground_truth_boxes"] == 2
    assert result["counts"]["legible_gt_lines"] == 1
    assert result["ocr_line_accuracy"] == 1.0 and result["end_to_end_accuracy"] == 1.0
    assert result["error_counts"]["missing_box"] == 1


@pytest.mark.parametrize("value", [12500, True, "", "12.500", "Rp12500", "１２５００"])
def test_amount_truth_has_explicit_canonical_type(value):
    truth = annotation()
    truth["total_amount"] = value
    with pytest.raises(ValueError, match="ungrouped decimal string"):
        validate_annotation(truth, 100, 50)


def test_unknown_amount_is_explicit_null_and_missing_key_is_rejected():
    truth = annotation()
    truth["total_amount"] = None
    assert validate_annotation(truth, 100, 50)["amount_truth_available"] is False
    del truth["total_amount"]
    with pytest.raises(ValueError, match="Explicit total_amount"):
        validate_annotation(truth, 100, 50)


def test_first_sample_check_does_not_need_candidate_or_test_manifest(sample_snapshot):
    snapshot, rows = sample_snapshot
    image = snapshot.parent / rows[0]["image_path"]
    labels = snapshot.parent / rows[0]["annotation_path"]
    result = validate_reviewed_sample(image, labels)
    assert result["scope"] == "single-reviewed-sample-format-only"
    assert result["image_sha256"] == sha256_file(image)
    command = subprocess.run([sys.executable, "-m", "receipt_b", "validate-sample", "--image", str(image),
                              "--annotation", str(labels)], capture_output=True, text=True, encoding="utf-8")
    assert command.returncode == 0, command.stderr
    assert json.loads(command.stdout)["status"] == "format_valid"


def test_snapshot_schema_is_explicit(sample_snapshot):
    snapshot, _ = sample_snapshot
    metadata = read_json(snapshot)
    metadata["schema_version"] = "unexpected-format"
    write_json(snapshot, metadata, overwrite=True)
    with pytest.raises(ValueError, match="schema_version"):
        validate_snapshot(snapshot)


def test_label_studio_percentages_shared_region_id_and_control_names():
    output = to_label_studio_prediction(prediction(), 42)
    rectangle, text = output["result"]
    assert output["task"] == 42 and output["model_version"] == "R0"
    assert rectangle["id"] == text["id"]
    assert rectangle["value"] == {"x": 10, "y": 10, "width": 30, "height": 10,
                                  "rotation": 0, "rectanglelabels": ["text_line"]}
    assert text["value"]["text"] == ["EXAMPLE ONLY"]
    assert output["score"] == pytest.approx(0.8)
    assert to_label_studio_prediction(prediction(), 42) == output
    controls = ElementTree.parse(Path(__file__).parent / "fixtures" / "a_label_studio_config_v000.xml")
    names = {node.attrib["name"] for node in controls.iter() if "name" in node.attrib}
    assert all(item["from_name"] in names and item["to_name"] in names for item in output["result"])


def test_empty_ocr_text_does_not_remove_detection_box():
    value = prediction()
    value["lines"][0].update(text="", rec_confidence=0.0)
    output = to_label_studio_prediction(value, 42)
    assert len(output["result"]) == 2
    assert output["result"][1]["value"]["text"] == [""]
    assert output["score"] == 0


def test_zero_detections_stays_empty_and_does_not_invent_a_region():
    value = prediction()
    value["lines"] = []
    assert to_label_studio_prediction(value, 42)["result"] == []


@pytest.mark.parametrize("task_id", [0, -1, True, "42"])
def test_invalid_task_identity_is_rejected(task_id):
    with pytest.raises(ValueError, match="positive integer"):
        to_label_studio_prediction(prediction(), task_id)


@pytest.mark.parametrize("box", [[-1, 50, 400, 100], [100, 50, 100, 100], [100, 50, 1100, 100],
                                 [float("nan"), 50, 400, 100]])
def test_invalid_preannotation_boxes_are_rejected(box):
    value = prediction()
    value["lines"][0]["bbox"] = box
    with pytest.raises(ValueError):
        to_label_studio_prediction(value, 42)
