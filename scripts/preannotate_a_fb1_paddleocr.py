"""Run the cached PaddleOCR 3.2.0 English pretrained model on FB1's 12 new images.

Only local draft material for A's text_line review; NOT R0 model inference and
never written to Label Studio (project 4 tasks keep C's R0 predictions).
"""

from __future__ import annotations

import json

import numpy as np
from PIL import Image

from local_label_studio import ROOT
from preannotate_paddleocr import make_prediction

PLAN = ROOT / "data/handoffs/a_fb1_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
OUT = ROOT / "data/handoffs/a_fb1_paddleocr_predictions"


def main() -> None:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    targets = [t for t in plan["tasks"] if t["origin"] == "new"]
    if len(targets) != 12:
        raise ValueError(f"Expected 12 new FB1 samples, found {len(targets)}")
    OUT.mkdir(parents=True, exist_ok=True)
    from paddleocr import PaddleOCR
    ocr = PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False,
                    use_textline_orientation=False, lang="en", device="cpu")
    for number, item in enumerate(targets, start=1):
        sample_id, task_id = item["sample_id"], item["task_id"]
        target = OUT / f"{sample_id}.json"
        if target.exists():
            print(f"{number}/12 {sample_id}: exists", flush=True)
            continue
        image_path = IMAGES / f"{sample_id}.png"
        with Image.open(image_path) as image:
            pixels = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
        outputs = ocr.predict(pixels)
        if len(outputs) != 1:
            raise ValueError(f"Expected one OCR output: {sample_id}")
        raw = outputs[0].json
        prediction = make_prediction(image_path, task_id, sample_id, raw)
        target.write_text(json.dumps({"raw": raw, "prediction": prediction}, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
        print(f"{number}/12 {sample_id}: {len(prediction['result']) // 2} predicted lines", flush=True)


if __name__ == "__main__":
    main()
