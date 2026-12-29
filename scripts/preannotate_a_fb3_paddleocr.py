"""Generate FB3 preannotations for project 10.

11 new images use the cached PaddleOCR 3.2.0 English pretrained model (CPU); the
9 overlap images reuse A's previously reviewed ds-rd3-v1 annotations as drafts
and are marked for recheck, not new model inference. No truth is written.
Run with .venv-ocr\\Scripts\\python.exe scripts\\preannotate_a_fb3_paddleocr.py
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import numpy as np
from PIL import Image

from local_label_studio import ROOT, api, local_env
from preannotate_paddleocr import make_prediction

PLAN = ROOT / "data/handoffs/a_fb3_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
OUT = ROOT / "data/handoffs/a_fb3_paddleocr_predictions"


def reuse_prediction(task_id: int, sample_id: str, snapshot: str, model_version: str) -> dict:
    ann_path = ROOT / "data/snapshots" / snapshot / "annotations" / f"{sample_id}.json"
    ann = json.loads(ann_path.read_text(encoding="utf-8"))
    with Image.open(IMAGES / f"{sample_id}.png") as image:
        width, height = image.size
    results = []
    for index, line in enumerate(ann["lines"]):
        x1, y1, x2, y2 = line["bbox"]
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError(f"Out-of-bounds prior box for {sample_id}: {line['bbox']}")
        region_id = uuid5(NAMESPACE_URL, f"{model_version}/{sample_id}/{index}").hex[:12]
        pct = {"x": x1 / width * 100, "y": y1 / height * 100,
               "width": (x2 - x1) / width * 100, "height": (y2 - y1) / height * 100,
               "rotation": 0}
        base = {"id": region_id, "to_name": "image", "original_width": width,
                "original_height": height, "image_rotation": 0}
        results.append({**base, "from_name": "label", "type": "rectanglelabels",
                        "value": {**pct, "rectanglelabels": ["text_line"]}})
        results.append({**base, "from_name": "transcription", "type": "textarea",
                        "value": {**pct, "text": [line["text"]]}})
        results.append({**base, "from_name": "legibility", "type": "choices",
                        "value": {**pct, "choices": ["可读" if line["legible"] else "不可读"]}})
    return {"task": task_id, "model_version": model_version, "result": results, "score": 1.0}


def main() -> None:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan["task_count"] != 20 or len(plan["tasks"]) != 20:
        raise ValueError("FB3 plan must contain exactly 20 tasks")
    settings = local_env()
    OUT.mkdir(parents=True, exist_ok=True)
    ocr = None
    for number, item in enumerate(plan["tasks"], start=1):
        sample_id, task_id = item["sample_id"], item["task_id"]
        task = api(settings, "GET", f"/api/tasks/{task_id}/")
        if task["data"].get("sample_id") != sample_id:
            raise ValueError(f"Task identity changed: {task_id}")
        if task.get("total_annotations", 0):
            raise ValueError(f"Human review started; refusing to overwrite: {sample_id}")
        if task.get("total_predictions", 0):
            print(f"{number}/20 {sample_id}: prediction already exists", flush=True)
            continue
        if item["origin"] == "reused":
            snapshot = item["prior_annotation"]["snapshot"]
            model_version = f"reused-{snapshot}-reviewed-v1"
            prediction = reuse_prediction(task_id, sample_id, snapshot, model_version)
            (OUT / f"{sample_id}.json").write_text(
                json.dumps({"prediction": prediction, "prior_snapshot": snapshot,
                            "prior_branch": "RD3",
                            "source": f"data/snapshots/{snapshot}/annotations/{sample_id}.json",
                            "note": "复用 A 已复核的 RD2/RD3 标注作 FB3 复查草稿，不是新模型预测"},
                           ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            response = api(settings, "POST", f"/api/projects/{plan['project_id']}/import/predictions", [prediction])
            if response.get("created") != 1:
                raise ValueError(f"Reuse prediction import failed for {sample_id}: {response}")
            print(f"{number}/20 {sample_id}: reused {snapshot} lines={len(prediction['result']) // 3}", flush=True)
            continue
        if ocr is None:
            from paddleocr import PaddleOCR
            cache = Path.home() / ".paddlex" / "official_models"
            det_dir = cache / "PP-OCRv5_server_det"
            rec_dir = cache / "en_PP-OCRv5_mobile_rec"
            if not (det_dir.is_dir() and rec_dir.is_dir()):
                raise FileNotFoundError(f"Cached PaddleOCR weights missing under {cache}")
            ocr = PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False,
                            use_textline_orientation=False, lang="en", device="cpu",
                            text_detection_model_name="PP-OCRv5_server_det",
                            text_detection_model_dir=str(det_dir),
                            text_recognition_model_name="en_PP-OCRv5_mobile_rec",
                            text_recognition_model_dir=str(rec_dir))
        image_path = IMAGES / f"{sample_id}.png"
        with Image.open(image_path) as image:
            pixels = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
        outputs = ocr.predict(pixels)
        if len(outputs) != 1:
            raise ValueError(f"Expected one OCR output: {sample_id}")
        raw = outputs[0].json
        prediction = make_prediction(image_path, task_id, sample_id, raw)
        (OUT / f"{sample_id}.json").write_text(
            json.dumps({"raw": raw, "prediction": prediction}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        response = api(settings, "POST", f"/api/projects/{plan['project_id']}/import/predictions", [prediction])
        if response.get("created") != 1:
            raise ValueError(f"Prediction import failed for {sample_id}: {response}")
        print(f"{number}/20 {sample_id}: {len(prediction['result']) // 2} predicted lines", flush=True)


if __name__ == "__main__":
    main()
