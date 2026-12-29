"""Format real B predictions for A's label/transcription -> image controls."""

import re
from uuid import NAMESPACE_URL, uuid5

from .io import finite_number


def to_label_studio_prediction(prediction, task_id):
    if isinstance(task_id, bool) or not isinstance(task_id, int) or task_id <= 0:
        raise ValueError("Label Studio task_id must be a positive integer.")
    version = prediction.get("model_version")
    if not isinstance(version, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", version):
        raise ValueError("Missing/invalid actual model_version.")
    width, height = prediction.get("width"), prediction.get("height")
    if any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in (width, height)):
        raise ValueError("Original image dimensions must be positive integers.")
    identity = prediction.get("sample_id") or prediction.get("prediction_id")
    if not isinstance(identity, str) or not identity:
        raise ValueError("sample_id or prediction_id is required to bind regions to the image.")
    lines = prediction.get("lines")
    if not isinstance(lines, list):
        raise ValueError("lines must be an explicit list, including [] for zero detections.")
    results, scores = [], []
    for index, line in enumerate(lines):
        box = line.get("bbox")
        if not isinstance(box, list) or len(box) != 4:
            raise ValueError("Prediction bbox must be pixel [x1,y1,x2,y2].")
        x1, y1, x2, y2 = [finite_number(value, "bbox") for value in box]
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError("Cannot export an out-of-bounds/empty prediction box.")
        text = line.get("text")
        if not isinstance(text, str):
            raise ValueError("Prediction text must be a string; empty text does not remove its box.")
        detection = finite_number(line.get("det_confidence"), "det_confidence", 0, 1)
        recognition = finite_number(line.get("rec_confidence"), "rec_confidence", 0, 1)
        region_id = uuid5(NAMESPACE_URL, f"{version}/{identity}/{index}/{line.get('line_id', index)}").hex[:12]
        base = {"id": region_id, "to_name": "image", "original_width": width,
                "original_height": height, "image_rotation": 0}
        results.append({**base, "from_name": "label", "type": "rectanglelabels", "score": detection,
            "value": {"x": 100 * x1 / width, "y": 100 * y1 / height,
                      "width": 100 * (x2 - x1) / width, "height": 100 * (y2 - y1) / height,
                      "rotation": 0, "rectanglelabels": ["text_line"]}})
        results.append({**base, "from_name": "transcription", "type": "textarea",
                        "score": recognition, "value": {"text": [text]}})
        scores.append(min(detection, recognition))
    return {"task": task_id, "model_version": version, "result": results,
            "score": sum(scores) / len(scores) if scores else 0.0}
