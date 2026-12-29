"""Create RD1 predictions from image pixels using the existing pretrained PaddleOCR.

The original CORD annotations and pool draft are never read. Run with the
OCR environment after ``prepare_a_rd1_review.py``. Raw predictions stay local.
"""

from __future__ import annotations

import json

import numpy as np
from PIL import Image

from local_label_studio import ROOT, api, local_env
from preannotate_paddleocr import make_prediction


PLAN = ROOT / "data/handoffs/a_rd1_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
OUT = ROOT / "data/handoffs/a_rd1_paddleocr_predictions"


def main() -> None:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan["task_count"] != 20 or len(plan["tasks"]) != 20:
        raise ValueError("RD1 plan must contain exactly 20 tasks")
    settings = local_env()
    OUT.mkdir(parents=True, exist_ok=True)
    # Instantiate once so repeated images do not reload all model weights.
    from paddleocr import PaddleOCR
    ocr = PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False,
                    use_textline_orientation=False, lang="en", device="cpu")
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
        print(f"{number}/20 {sample_id}: {len(prediction['result'])//2} predicted lines", flush=True)


if __name__ == "__main__":
    main()
