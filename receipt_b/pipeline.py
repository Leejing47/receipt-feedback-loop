"""The B -> C interface: load(model_version), predict(image), health()."""

import os
import re
import time
import uuid
from pathlib import Path

from PIL import Image

from .bundle import verify_bundle
from .io import sha256_file
from .postprocess import VERSION, extract_total
from .training import crop_box
from .windows_paths import native_path


def _nonempty_detections(detections):
    """Clipping can collapse edge detections; neither backend sends those to OCR."""
    return [(box, score) for box, score in detections if box[2] > box[0] and box[3] > box[1]]


class OnnxDetector:
    """Run the exported YOLO11 single-class graph using ONNX Runtime, including NMS."""

    def __init__(self, path, image_size, threads):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        self.input = self.session.get_inputs()[0]
        self.image_size = image_size
        if self.input.shape != [1, 3, image_size, image_size] or self.input.type != "tensor(float)":
            raise ValueError("Only a fixed-shape, FP32, batch-one YOLO export is supported.")

    def detect(self, bgr, confidence, nms_iou, maximum):
        import cv2
        import numpy as np

        height, width = bgr.shape[:2]
        ratio = min(self.image_size / width, self.image_size / height)
        scaled_w, scaled_h = round(width * ratio), round(height * ratio)
        left = round((self.image_size - scaled_w) / 2 - 0.1)
        top = round((self.image_size - scaled_h) / 2 - 0.1)
        canvas = np.full((self.image_size, self.image_size, 3), 114, dtype=np.uint8)
        canvas[top:top + scaled_h, left:left + scaled_w] = cv2.resize(bgr, (scaled_w, scaled_h))
        tensor = np.ascontiguousarray(canvas[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32) / 255.0
        output = self.session.run(None, {self.input.name: tensor})[0][0]
        if output.ndim != 2:
            raise ValueError("Unexpected YOLO ONNX output rank.")
        if output.shape[0] == 5:
            output = output.T
        if output.shape[1] != 5:
            raise ValueError("Export must be YOLO11 single-class output [xywh,confidence], without built-in NMS.")
        output = output[np.isfinite(output).all(axis=1) & (output[:, 4] >= confidence)]
        if not len(output):
            return []
        boxes = np.stack((output[:, 0] - output[:, 2] / 2, output[:, 1] - output[:, 3] / 2,
                          output[:, 2], output[:, 3]), axis=1)
        indexes = cv2.dnn.NMSBoxes(boxes.tolist(), output[:, 4].tolist(), confidence, nms_iou)
        detected = []
        for index in np.asarray(indexes).reshape(-1)[:maximum]:
            x, y, box_width, box_height = boxes[index]
            box = [max(0.0, (float(x) - left) / ratio), max(0.0, (float(y) - top) / ratio),
                   min(float(width), (float(x + box_width) - left) / ratio),
                   min(float(height), (float(y + box_height) - top) / ratio)]
            if box[2] > box[0] and box[3] > box[1]:
                detected.append((box, float(output[index, 4])))
        return detected


class ReceiptModel:
    def __init__(self, model_root="models", backend="torch", detector_device="cpu", ocr_device="cpu", threads=4):
        if backend not in {"torch", "onnx"} or threads < 1:
            raise ValueError("backend must be torch/onnx and threads must be positive.")
        if backend == "onnx" and detector_device != "cpu":
            raise ValueError("This ONNX comparison uses CPUExecutionProvider; compare both variants on CPU.")
        self.model_root = Path(model_root)
        self.backend, self.detector_device, self.ocr_device, self.threads = backend, detector_device, ocr_device, threads
        self.metadata = self.detector = self.ocr = self.bundle_dir = None

    def load(self, model_version):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", model_version):
            raise ValueError("Invalid model version.")
        return self.load_directory(self.model_root / model_version, expected_version=model_version)

    def load_directory(self, directory, expected_version=None):
        directory = Path(directory).resolve()
        metadata = verify_bundle(directory)
        if expected_version and metadata["model_version"] != expected_version:
            raise ValueError("Requested version differs from the bundle version.")
        if metadata["postprocess_version"] != VERSION:
            raise ValueError("Unsupported or changed amount extraction rule.")
        # Configure imports before constructing either backend; no model auto-downloads.
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        os.environ.setdefault("YOLO_AUTOINSTALL", "False")
        import torch
        torch.set_num_threads(self.threads)
        if self.backend == "torch":
            from ultralytics import YOLO
            detector = YOLO(str(directory / metadata["detector_path"]), task="detect")
            if set(detector.names.values()) != {"text_line"} or len(detector.names) != 1:
                raise ValueError("Detector must be fine-tuned for the single text_line class.")
        else:
            if not metadata.get("onnx_path"):
                raise ValueError("This bundle has no exported ONNX graph.")
            detector = OnnxDetector(directory / metadata["onnx_path"], metadata["config"]["detector"]["imgsz"], self.threads)
        from paddleocr import TextRecognition
        ocr = TextRecognition(model_name=metadata["ocr_model_name"], model_dir=native_path(directory / metadata["ocr_path"]),
                              device=self.ocr_device, cpu_threads=self.threads, enable_mkldnn=False, enable_hpi=False)
        self.bundle_dir, self.metadata, self.detector, self.ocr = directory, metadata, detector, ocr
        return self.health()

    def health(self):
        return {"ready": self.detector is not None and self.ocr is not None,
                "model_version": self.metadata["model_version"] if self.metadata else None,
                "bundle_sha256": self.metadata["bundle_sha256"] if self.metadata else None,
                "backend": self.backend, "detector_device": self.detector_device,
                "ocr_device": self.ocr_device, "cpu_threads": self.threads,
                "postprocess_version": VERSION,
                "artifact_purpose": self.metadata.get("artifact_purpose", "formal_experiment") if self.metadata else None,
                "admission_status": self.metadata.get("admission_status", "requires_separate_validation")
                if self.metadata else "requires_separate_validation"}

    def recognize_crops(self, crops):
        import numpy as np
        if self.ocr is None:
            raise RuntimeError("No actual fine-tuned OCR model is loaded.")
        if not crops:
            return []
        arrays = [np.asarray(crop.convert("RGB"))[:, :, ::-1].copy() for crop in crops]
        results = list(self.ocr.predict(input=arrays, batch_size=16))
        if len(results) != len(crops):
            raise RuntimeError("OCR output count differs from the number of submitted crops.")
        recognized = []
        for result in results:
            result = result.get("res", result)
            if not isinstance(result.get("rec_text"), str):
                raise RuntimeError("Unexpected PaddleOCR TextRecognition result schema.")
            recognized.append((result["rec_text"], float(result["rec_score"])))
        return recognized

    def predict(self, image, sample_id=None, confidence=None):
        import numpy as np
        if not self.health()["ready"]:
            raise RuntimeError("Call load(model_version) with an actual trained bundle first.")
        started = time.perf_counter()
        image_hash = None
        if isinstance(image, (str, Path)):
            image_hash = sha256_file(image)
            with Image.open(image) as opened:
                rgb = opened.convert("RGB")
        elif isinstance(image, Image.Image):
            rgb = image.convert("RGB")
        else:
            raise TypeError("image must be a local path or PIL.Image, not a URL.")
        options = self.metadata["config"]["inference"]
        confidence = options["confidence"] if confidence is None else confidence
        bgr = np.asarray(rgb)[:, :, ::-1].copy()
        if self.backend == "torch":
            prediction = self.detector.predict(source=bgr, device=self.detector_device,
                imgsz=self.metadata["config"]["detector"]["imgsz"], conf=confidence,
                iou=options["nms_iou"], max_det=options["max_detections"], rect=False, half=False, verbose=False)[0]
            boxes = [(list(map(float, box)), float(score)) for box, score in
                     zip(prediction.boxes.xyxy.cpu().tolist(), prediction.boxes.conf.cpu().tolist())]
        else:
            boxes = self.detector.detect(bgr, confidence, options["nms_iou"], options["max_detections"])
        boxes = sorted(_nonempty_detections(boxes), key=lambda item: (item[0][1], item[0][0]))
        recognitions = self.recognize_crops([crop_box(rgb, box) for box, _ in boxes])
        lines = [{"line_id": "pred-" + str(index), "bbox": box, "det_confidence": score,
                  "text": text, "rec_confidence": rec_confidence}
                 for index, ((box, score), (text, rec_confidence)) in enumerate(zip(boxes, recognitions))]
        total = extract_total(lines)
        return {"schema_version": "receipt-prediction-v1", "prediction_id": str(uuid.uuid4()),
                "sample_id": sample_id, "image_sha256": image_hash,
                "model_version": self.metadata["model_version"], "bundle_sha256": self.metadata["bundle_sha256"],
                "protocol_sha256": self.metadata["protocol_sha256"],
                "width": rgb.width, "height": rgb.height, "lines": lines, **total,
                "inference_ms": (time.perf_counter() - started) * 1000,
                "backend": self.backend, "confidence_threshold": confidence,
                "artifact_purpose": self.health()["artifact_purpose"],
                "admission_status": self.health()["admission_status"]}

    def model_bytes(self):
        detector_path = self.metadata["detector_path"] if self.backend == "torch" else self.metadata["onnx_path"]
        return (self.bundle_dir / detector_path).stat().st_size + sum(
            path.stat().st_size for path in (self.bundle_dir / self.metadata["ocr_path"]).rglob("*") if path.is_file())
