"""Single-class AP50 and strict OCR metrics, with explicit denominators."""

from .io import finite_number
from .postprocess import normalize_amount


def iou(first, second):
    intersection = max(0, min(first[2], second[2]) - max(first[0], second[0])) * max(
        0, min(first[3], second[3]) - max(first[1], second[1]))
    union = ((first[2] - first[0]) * (first[3] - first[1]) +
             (second[2] - second[0]) * (second[3] - second[1]) - intersection)
    return intersection / union if union > 0 else 0.0


def edit_distance(reference, hypothesis):
    previous = list(range(len(hypothesis) + 1))
    for i, character in enumerate(reference, 1):
        current = [i]
        for j, other in enumerate(hypothesis, 1):
            current.append(min(current[-1] + 1, previous[j] + 1,
                               previous[j - 1] + (character != other)))
        previous = current
    return previous[-1]


def evaluate_predictions(truths, predictions, gt_recognitions, match_iou=0.5):
    """truths are sample_id -> reviewed annotation. Crop OCR is scored separately."""
    finite_number(match_iou, "match_iou", 0.01, 1)
    predicted = {}
    for item in predictions:
        key = item["sample_id"]
        if key in predicted or key not in truths:
            raise ValueError("Duplicate or unexpected prediction sample_id.")
        predicted[key] = item
    if set(predicted) != set(truths):
        raise ValueError("Predictions must cover every evaluation receipt exactly once.")
    crop_results = {}
    expected_crops = {(key, line["line_id"]) for key, truth in truths.items()
                      for line in truth["lines"] if line["legible"]}
    for item in gt_recognitions:
        key = (item["sample_id"], item["line_id"])
        if key in crop_results or key not in expected_crops or not isinstance(item.get("text"), str):
            raise ValueError("Duplicate/unexpected/malformed GT-crop recognition.")
        crop_results[key] = item["text"]
    if set(crop_results) != expected_crops:
        raise ValueError("OCR accuracy requires recognition of every legible GT crop.")
    detections, total_gt, legible_gt, characters, edits, ocr_correct = [], 0, 0, 0, 0, 0
    for sample_id, truth in truths.items():
        total_gt += len(truth["lines"])
        for line in truth["lines"]:
            if line["legible"]:
                legible_gt += 1
                text = crop_results[(sample_id, line["line_id"])]
                characters += len(line["text"])
                edits += edit_distance(line["text"], text)
                ocr_correct += text == line["text"]
        for index, line in enumerate(predicted[sample_id]["lines"]):
            box = line.get("bbox")
            if not isinstance(box, list) or len(box) != 4:
                raise ValueError("Prediction bbox must have four finite coordinates.")
            box = [finite_number(value, "bbox") for value in box]
            if box[2] <= box[0] or box[3] <= box[1] or not isinstance(line.get("text"), str):
                raise ValueError("Invalid predicted box or text.")
            confidence = finite_number(line["det_confidence"], "det_confidence", 0, 1)
            detections.append((confidence, sample_id, index, line))
    # Stable tie order makes repeated offline evaluation deterministic.
    detections.sort(key=lambda item: (-item[0], item[1], item[2]))
    matched = {key: set() for key in truths}
    tp, fp, correct_e2e, matched_legible = 0, 0, 0, 0
    precision_recall = []
    errors = {"missing_box": 0, "wrong_box": 0, "wrong_text": 0, "total_amount": 0}
    for _, sample_id, _, prediction in detections:
        candidates = [(iou(prediction["bbox"], line["bbox"]), index)
                      for index, line in enumerate(truths[sample_id]["lines"])
                      if index not in matched[sample_id]]
        overlap, index = max(candidates, default=(0.0, -1))
        if index >= 0 and overlap >= match_iou:
            matched[sample_id].add(index)
            tp += 1
            target = truths[sample_id]["lines"][index]
            if target["legible"]:
                matched_legible += 1
                if prediction["text"] == target["text"]:
                    correct_e2e += 1
                else:
                    errors["wrong_text"] += 1
        else:
            fp += 1
            errors["wrong_box"] += 1
        precision_recall.append((tp / total_gt if total_gt else 0, tp / (tp + fp)))
    # COCO-style 101 recall points, restricted to IoU=0.5 and one class.
    ap50 = sum(max((precision for recall, precision in precision_recall if recall >= point / 100), default=0.0)
               for point in range(101)) / 101 if total_gt else None
    total_correct, total_count = 0, 0
    for sample_id, truth in truths.items():
        errors["missing_box"] += len(truth["lines"]) - len(matched[sample_id])
        amount = normalize_amount(truth.get("total_amount"))
        if truth.get("total_amount") is not None and amount is None:
            raise ValueError("Malformed total_amount truth: " + sample_id)
        if amount is not None:
            total_count += 1
            if amount == normalize_amount(predicted[sample_id].get("total_amount")):
                total_correct += 1
            else:
                errors["total_amount"] += 1
    e2e_precision = correct_e2e / len(detections) if detections else 0.0
    e2e_recall = correct_e2e / legible_gt if legible_gt else None
    f1 = (2 * e2e_precision * e2e_recall / (e2e_precision + e2e_recall)
          if e2e_recall is not None and e2e_precision + e2e_recall else 0.0)
    return {"yolo_map50": ap50, "detection_precision": tp / (tp + fp) if tp + fp else 0.0,
            "detection_recall": tp / total_gt if total_gt else None,
            "ocr_line_accuracy": ocr_correct / legible_gt if legible_gt else None,
            "ocr_cer": edits / characters if characters else None,
            "end_to_end_accuracy": e2e_recall, "end_to_end_precision": e2e_precision,
            "end_to_end_f1": f1,
            "total_amount_accuracy": total_correct / total_count if total_count else None,
            "counts": {"images": len(truths), "ground_truth_boxes": total_gt,
                       "legible_gt_lines": legible_gt, "predicted_boxes": len(detections),
                       "matched_legible_lines": matched_legible, "gt_characters": characters,
                       "character_edits": edits, "receipts_with_total_truth": total_count},
            "error_counts": errors, "metric_definition": "single-class-ap50-101pt-strict-text-v1"}
