"""Render actual saved R0 validation predictions; no training or new inference."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import local_file, read_json, read_jsonl, sha256_file
from receipt_b.postprocess import extract_total
from receipt_b.protocol import verify_lock


def build_review():
    snapshot = ROOT / "data/snapshots/ds-r0-v1/snapshot.json"
    protocol = read_json(ROOT / "artifacts/protocol.json")
    verify_lock(protocol)
    metrics_file = ROOT / "outputs/R0/preliminary-validation/torch/metrics.json"
    predictions_file = metrics_file.parent / "predictions.jsonl"
    metrics = read_json(metrics_file)
    assert metrics["protocol_sha256"] == protocol["protocol_sha256"]
    assert metrics["evaluation_split"] == "val" and metrics["measurement_owner"] == "B"
    predictions = {item["sample_id"]: item for item in read_jsonl(predictions_file)}
    rows = {item["sample_id"]: item for item in read_jsonl(snapshot.parent / "samples.jsonl") if item["usage"] == "val"}
    confidence = protocol["config"]["inference"]["confidence"]
    cases = []
    for locked in protocol["validation"]:
        key = locked["sample_id"]
        row, prediction = rows[key], predictions[key]
        image = local_file(snapshot.parent, row["image_path"])
        annotation_file = local_file(snapshot.parent, row["annotation_path"])
        assert sha256_file(image) == row["image_sha256"] == locked["image_sha256"] == prediction["image_sha256"]
        assert sha256_file(annotation_file) == row["annotation_sha256"] == locked["annotation_sha256"]
        assert prediction["protocol_sha256"] == protocol["protocol_sha256"]
        assert prediction["bundle_sha256"] == metrics["bundle_sha256"]
        truth = read_json(annotation_file)
        lines = [line for line in prediction["lines"] if line["det_confidence"] >= confidence]
        # Reproduce the operating-point projection used by the saved evaluator.
        amount = extract_total(lines)["total_amount"]
        total_match = ((amount is not None and Decimal(str(amount)) == Decimal(str(truth["total_amount"])))
                       if truth["total_amount"] is not None else None)
        cases.append({"sample_id": key, "image_url": image.as_uri(),
                      "width": prediction["width"], "height": prediction["height"],
                      "truth_lines": truth["lines"], "predicted_lines": lines,
                      "truth_total": truth["total_amount"], "predicted_total": amount,
                      "total_match": total_match, "prediction_id": prediction["prediction_id"]})
    assert len(cases) == metrics["counts"]["images"] == 6
    assert sum(len(case["truth_lines"]) for case in cases) == metrics["counts"]["ground_truth_boxes"] == 157
    assert sum(len(case["predicted_lines"]) for case in cases) == metrics["counts"]["predicted_boxes"] == 216
    assert sum(case["total_match"] is True for case in cases) == 4
    data = {"metrics": metrics, "cases": cases, "operating_confidence": confidence,
            "protocol_sha256": protocol["protocol_sha256"], "bundle_sha256": metrics["bundle_sha256"],
            "source_metrics_sha256": sha256_file(metrics_file),
            "source_predictions_sha256": sha256_file(predictions_file),
            "source_note": "Saved validation predictions projected at confidence 0.25 exactly as in evaluate_model; not new inference or online feedback."}
    template = (ROOT / "scripts/r0_visual_review.html").read_text(encoding="utf-8")
    encoded = json.dumps(data, ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")
    destination = ROOT / "outputs/R0/visual-review/index.html"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(template.replace("__REVIEW_DATA__", encoded), encoding="utf-8")
    return {"output": str(destination), "html_sha256": sha256_file(destination),
            "validation_images": len(cases), "ground_truth_lines": 157,
            "predicted_boxes": 216, "correct_total_receipts": 4,
            "source_metrics_sha256": data["source_metrics_sha256"],
            "source_predictions_sha256": data["source_predictions_sha256"],
            "contains_local_validation_images_and_truth": True,
            "share_policy": "Local-only report; do not commit or publish image/annotation content."}


if __name__ == "__main__":
    print(json.dumps(build_review(), ensure_ascii=True, indent=2))
