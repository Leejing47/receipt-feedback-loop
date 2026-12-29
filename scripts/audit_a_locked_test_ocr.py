"""Produce isolated pretrained-OCR candidates for visual test-label review.

The outputs are never treated as ground truth or uploaded to B/C. Each image
is saved independently so an interrupted run can resume without changing prior
results. No Label Studio annotations are submitted by this script.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1" / "images"
OUTPUT = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1" / "paddleocr_candidates"


def main() -> None:
    from paddleocr import PaddleOCR

    paths = sorted(IMAGES.glob("cord_test_*.png"))
    if len(paths) != 100:
        raise ValueError(f"Expected 100 fixed test images, found {len(paths)}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    cache = Path.home() / ".paddlex" / "official_models"
    detection_model = cache / "PP-OCRv5_server_det"
    recognition_model = cache / "en_PP-OCRv5_mobile_rec"
    if not detection_model.is_dir() or not recognition_model.is_dir():
        raise FileNotFoundError("Local pretrained OCR weights are unavailable")
    ocr = PaddleOCR(use_doc_orientation_classify=False, use_doc_unwarping=False,
                    use_textline_orientation=False, lang="en", device="cpu",
                    text_detection_model_name="PP-OCRv5_server_det",
                    text_detection_model_dir=str(detection_model),
                    text_recognition_model_name="en_PP-OCRv5_mobile_rec",
                    text_recognition_model_dir=str(recognition_model))
    for index, path in enumerate(paths, start=1):
        target = OUTPUT / f"{path.stem}.json"
        if target.exists():
            continue
        with Image.open(path) as image:
            pixels = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()
        outputs = ocr.predict(pixels)
        if len(outputs) != 1:
            raise RuntimeError(f"Expected one OCR output for {path.name}")
        payload = outputs[0].json
        target.write_bytes((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        print(f"{index}/{len(paths)} {path.stem}", flush=True)


if __name__ == "__main__":
    main()
