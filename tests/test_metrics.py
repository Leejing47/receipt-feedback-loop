import copy

import pytest

from receipt_b.metrics import edit_distance, evaluate_predictions
from receipt_b.postprocess import extract_total, normalize_amount


def records():
    truth = {"image-1": {"lines": [{"line_id": "line-1", "bbox": [0, 0, 100, 20], "text": "ABC", "legible": True}],
                         "total_amount": "12.500"}}
    predictions = [{"sample_id": "image-1", "lines": [{"bbox": [0, 0, 100, 20], "text": "ABC", "det_confidence": 0.9}],
                    "total_amount": "12500.00"}]
    crops = [{"sample_id": "image-1", "line_id": "line-1", "text": "ABC"}]
    return truth, predictions, crops


def test_perfect_prediction_metrics():
    result = evaluate_predictions(*records())
    for metric in ("yolo_map50", "ocr_line_accuracy", "end_to_end_accuracy", "total_amount_accuracy"):
        assert result[metric] == 1.0
    assert result["ocr_cer"] == 0


def test_missing_detection_does_not_destroy_gt_crop_ocr_accuracy():
    truth, predictions, crops = records()
    predictions[0]["lines"] = []
    result = evaluate_predictions(truth, predictions, crops)
    assert result["ocr_line_accuracy"] == 1.0
    assert result["end_to_end_accuracy"] == 0
    assert result["yolo_map50"] == 0
    assert result["error_counts"]["missing_box"] == 1


def test_high_confidence_false_positive_reduces_ap_and_e2e_precision():
    truth, predictions, crops = records()
    predictions[0]["lines"].append({"bbox": [200, 200, 220, 220], "text": "extra", "det_confidence": 0.99})
    result = evaluate_predictions(truth, predictions, crops)
    assert result["yolo_map50"] == pytest.approx(0.5)
    assert result["end_to_end_precision"] == 0.5


def test_strict_character_error_rate_keeps_case_and_spaces():
    truth, predictions, crops = records()
    crops[0]["text"] = "Ab C"
    result = evaluate_predictions(truth, predictions, crops)
    assert result["ocr_line_accuracy"] == 0
    assert result["ocr_cer"] == pytest.approx(2 / 3)
    assert edit_distance("ABC", "AX") == 2


def test_missing_crop_or_receipt_cannot_silently_improve_denominator():
    truth, predictions, crops = records()
    with pytest.raises(ValueError, match="every legible GT crop"):
        evaluate_predictions(truth, predictions, [])
    with pytest.raises(ValueError, match="every evaluation receipt"):
        evaluate_predictions(truth, [], crops)


def test_unknown_amount_truth_is_not_reported_as_zero_accuracy():
    truth, predictions, crops = records()
    truth["image-1"]["total_amount"] = None
    result = evaluate_predictions(truth, predictions, crops)
    assert result["total_amount_accuracy"] is None
    assert result["counts"]["receipts_with_total_truth"] == 0


@pytest.mark.parametrize("amount,expected", [("Rp 12.500", "12500.00"), ("12,500", "12500.00"),
    ("12.500,00", "12500.00"), ("12,500.00", "12500.00"), ("100.50", "100.50"),
    ("12.34.56", None), ("total", None)])
def test_amount_normalization(amount, expected):
    assert normalize_amount(amount) == expected


def test_amount_rule_excludes_subtotal_and_uses_split_row_boxes():
    lines = [{"line_id": "sub", "bbox": [0, 0, 70, 10], "text": "SUBTOTAL 15000"},
             {"line_id": "total", "bbox": [0, 20, 50, 30], "text": "TOTAL"},
             {"line_id": "value", "bbox": [70, 20, 110, 30], "text": "Rp 12.500"}]
    result = extract_total(lines)
    assert result["total_amount"] == "12500.00"
    assert result["total_source_line_ids"] == ["total", "value"]
