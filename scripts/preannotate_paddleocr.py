"""Run pretrained PaddleOCR on the blind cold-start images and import predictions.

The CORD source annotations are deliberately never read here. Predictions are
saved locally for audit, then sent through Label Studio's public REST API.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

import numpy as np
from PIL import Image

from local_label_studio import ROOT, api, local_env, paged


MODEL_VERSION = "paddleocr-3.2.0-pretrained-en-v000"
TASKS_PATH = ROOT / "datasets" / "a_v0" / "label_studio" / "tasks_v000.json"
OUT_DIR = TASKS_PATH.parent / "paddleocr_v000"


def make_prediction(image_path: Path, task_id: int, sample_id: str, result: dict) -> dict:
    payload = result.get("res", result)
    boxes = payload.get("rec_boxes", [])
    texts = payload.get("rec_texts", [])
    scores = payload.get("rec_scores", [])
    if not (len(boxes) == len(texts) == len(scores)):
        raise ValueError(f"PaddleOCR field lengths differ for {sample_id}")
    width, height = Image.open(image_path).size
    ls_results = []
    for index, (box, value, score) in enumerate(zip(boxes, texts, scores)):
        x1, y1, x2, y2 = (float(number) for number in box)
        x1, x2 = max(0, min(x1, width)), max(0, min(x2, width))
        y1, y2 = max(0, min(y1, height)), max(0, min(y2, height))
        if x2 <= x1 or y2 <= y1 or not str(value).strip():
            continue
        region_id = uuid5(NAMESPACE_URL, f"{MODEL_VERSION}/{sample_id}/{index}").hex[:12]
        base = {"id": region_id, "to_name": "image", "original_width": width,
                "original_height": height, "image_rotation": 0}
        ls_results.append({**base, "from_name": "label", "type": "rectanglelabels",
                           "value": {"x": 100*x1/width, "y": 100*y1/height,
                                     "width": 100*(x2-x1)/width, "height": 100*(y2-y1)/height,
                                     "rotation": 0, "rectanglelabels": ["text_line"]},
                           "score": float(score)})
        ls_results.append({**base, "from_name": "transcription", "type": "textarea",
                           "value": {"text": [str(value)]}, "score": float(score)})
    return {"task": task_id, "model_version": MODEL_VERSION, "result": ls_results,
            "score": sum(float(x) for x in scores) / len(scores) if len(scores) else 0.0}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["run", "import"])
    args = parser.parse_args()
    settings = local_env()
    projects = paged(settings, "/api/projects/?page_size=100")
    matches = [p for p in projects if p.get("title") == "CORD v2 小票文本行冷启动 v000"]
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one cold-start Label Studio project")
    project_id = matches[0]["id"]
    tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    by_sample = {t["data"]["sample_id"]: t for t in tasks}
    desired = json.loads(TASKS_PATH.read_text(encoding="utf-8"))
    if len(by_sample) != len(desired) or len(desired) != 30:
        raise RuntimeError("Label Studio task mapping is incomplete")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    predictions_path = OUT_DIR / "predictions.json"
    if args.command == "run":
        if predictions_path.exists():
            raise FileExistsError(f"Refusing to overwrite predictions: {predictions_path}")
        from paddleocr import PaddleOCR
        ocr = PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False,
                        use_textline_orientation=False, lang="en", device="cpu")
        predictions = []
        for number, task in enumerate(desired, start=1):
            sample_id = task["data"]["sample_id"]
            image_ref = task["data"]["image"].split("?d=", 1)[1]
            image_path = ROOT / "datasets" / "a_v0" / image_ref
            # OpenCV on Windows can fail on the Chinese workspace path. Pass
            # decoded pixels instead of asking the model reader to open it.
            with Image.open(image_path) as image:
                pixels = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
            outputs = ocr.predict(pixels)
            if len(outputs) != 1:
                raise RuntimeError(f"Expected one OCR result for {sample_id}")
            raw = outputs[0].json
            (OUT_DIR / f"{sample_id}.json").write_text(
                json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            prediction = make_prediction(image_path, by_sample[sample_id]["id"], sample_id, raw)
            predictions.append(prediction)
            print(f"{number}/30 {sample_id}: {len(prediction['result'])//2} text lines", flush=True)
        predictions_path.write_text(json.dumps(predictions, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        predictions = json.loads(predictions_path.read_text(encoding="utf-8"))
        if len(predictions) != 30 or {p["task"] for p in predictions} != {t["id"] for t in tasks}:
            raise RuntimeError("Prediction/task ID mismatch")
        # The paginated task list may omit embedded prediction objects.
        if any(api(settings, "GET", f"/api/tasks/{t['id']}/").get("total_predictions", 0)
               for t in tasks):
            raise RuntimeError("Some tasks already have predictions; refusing duplicate import")
        response = api(settings, "POST", f"/api/projects/{project_id}/import/predictions", predictions)
        (OUT_DIR / "api_import_response.json").write_text(
            json.dumps(response, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(response, ensure_ascii=False))


if __name__ == "__main__":
    main()
