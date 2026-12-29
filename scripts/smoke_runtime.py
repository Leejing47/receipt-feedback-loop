"""Exercise real initial model graphs on a synthetic crop, without receipt training/test data."""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".cache" / "ultralytics"))
os.environ.setdefault("YOLO_AUTOINSTALL", "False")

import numpy as np
import yaml
from PIL import Image, ImageDraw, ImageFont

from receipt_b.io import read_json, sha256_file, write_json
from receipt_b.pipeline import ReceiptModel
from receipt_b.windows_paths import native_path


def main():
    import torch
    from ultralytics import YOLO

    config = read_json(ROOT / "configs" / "experiment.json")
    output = ROOT / ".cache" / "runtime-smoke" / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    output.mkdir(parents=True, exist_ok=False)
    crop = Image.new("RGB", (520, 100), "white")
    font = ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", 58)
    ImageDraw.Draw(crop).text((12, 10), "TOTAL 12500", font=font, fill="black")
    crop_path = output / "SYNTHETIC_ONLY.png"
    crop.save(crop_path)
    torch.set_num_threads(4)
    device = "0" if torch.cuda.is_available() else "cpu"
    detector = YOLO(str(ROOT / config["detector"]["pretrained"]), task="detect")
    detections = detector.predict(np.asarray(crop)[:, :, ::-1].copy(), imgsz=320,
                                  device=device, verbose=False)[0]
    ocr_root = ROOT / config["ocr"]["source_dir"]
    actual_source = subprocess.check_output(["git", "-C", str(ocr_root), "rev-parse", "HEAD"], text=True).strip()
    if actual_source != config["ocr"]["source_commit"]:
        raise RuntimeError("Unexpected upstream OCR source.")
    ocr_config = yaml.safe_load((ocr_root / config["ocr"]["source_config"]).read_text(encoding="utf-8"))
    dictionary = ocr_root / ocr_config["Global"]["character_dict_path"]
    ocr_config["Global"].update({"use_gpu": False, "character_dict_path": native_path(dictionary),
        "pretrained_model": native_path(ROOT / config["ocr"]["pretrained"]),
        "save_inference_dir": native_path(output / "ocr_inference")})
    ocr_config_path = output / "pretrained_export.yaml"
    ocr_config_path.write_text(yaml.safe_dump(ocr_config, allow_unicode=True), encoding="utf-8")
    exported = subprocess.run([sys.executable, "tools/export_model.py", "-c", str(ocr_config_path)],
        cwd=native_path(ocr_root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    (output / "export.log").write_text(exported.stdout, encoding="utf-8")
    if exported.returncode:
        print(exported.stdout[-8000:])
        raise RuntimeError("Initial OCR graph export failed; see " + str(output / "export.log"))
    from paddleocr import TextRecognition
    recognizer = ReceiptModel(detector_device="cpu", ocr_device="cpu", threads=4)
    # Only exercise the crop method; health remains NOT READY without a trained detector/bundle.
    recognizer.ocr = TextRecognition(model_name=config["ocr"]["model_name"], model_dir=native_path(output / "ocr_inference"),
                                     device="cpu", cpu_threads=4, enable_mkldnn=False, enable_hpi=False)
    text, score = recognizer.recognize_crops([crop])[0]
    if not isinstance(text, str) or not 0 <= score <= 1:
        raise RuntimeError("Unexpected OCR result type/range.")
    result = {"purpose": "SYNTHETIC_PRETRAINED_RUNTIME_SMOKE_ONLY", "receipt_fine_tuning_performed": False,
        "detector_device": device, "detector_initial_class_count": len(detector.names),
        "detector_graph_executed": True, "detector_output_boxes": len(detections.boxes),
        "ocr_graph_exported": True, "ocr_crop_method_executed": True,
        "synthetic_crop_recognized_text": text, "synthetic_crop_recognition_confidence": score,
        "production_health_ready": recognizer.health()["ready"],
        "ocr_source_commit": actual_source, "synthetic_input_sha256": sha256_file(crop_path),
        "export_log_sha256": sha256_file(output / "export.log"), "artifacts": str(output),
        "limitation": "Initial COCO detector and initial OCR weights only; no receipt dataset, R0, strategy comparison or accuracy measurement."}
    write_json(output / "smoke.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
