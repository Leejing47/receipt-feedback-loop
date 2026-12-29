from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .config import Settings


class ReceiptModel(Protocol):
    def health(self) -> dict[str, Any]: ...
    def load(self, model_version: str) -> dict[str, Any]: ...
    def predict(self, image_path: Path, sample_id: str, confidence: float | None = None) -> dict[str, Any]: ...


class MockReceiptModel:
    """Contract-compatible placeholder used before a real model bundle is loaded."""

    def __init__(self, model_root: str | Path = "models") -> None:
        self.model_root = Path(model_root)
        self.model_version: str | None = None
        self.bundle_sha256: str | None = None
        self.backend = "mock"
        self.threshold = 0.25

    def health(self) -> dict[str, Any]:
        return {
            "ready": self.model_version is not None,
            "model_version": self.model_version,
            "bundle_sha256": self.bundle_sha256,
            "backend": self.backend,
            "artifact_purpose": "mock",
            "admission_status": "mock_not_for_deployment",
        }

    def load(self, model_version: str) -> dict[str, Any]:
        if not model_version.strip():
            raise ValueError("model_version is required")
        self.model_version = model_version
        self.bundle_sha256 = hashlib.sha256(model_version.encode()).hexdigest()
        return self.health()

    def preheat(self) -> None:
        return None

    def predict(self, image_path: Path, sample_id: str, confidence: float | None = None) -> dict[str, Any]:
        if not self.model_version:
            raise RuntimeError("model is not loaded")
        started = time.perf_counter()
        image_bytes = image_path.read_bytes()
        inference_ms = round((time.perf_counter() - started) * 1000, 3)
        return {
            "schema_version": "receipt-prediction-v1",
            "prediction_id": f"pred-{uuid.uuid4().hex}",
            "sample_id": sample_id,
            "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
            "model_version": self.model_version,
            "bundle_sha256": self.bundle_sha256,
            "protocol_sha256": None,
            "width": None,
            "height": None,
            "lines": [],
            "total_amount": None,
            "total_source_line_ids": [],
            "postprocess_version": "idr-total-v1",
            "inference_ms": inference_ms,
            "backend": self.backend,
            "confidence_threshold": self.threshold if confidence is None else confidence,
            "artifact_purpose": "mock",
            "admission_status": "mock_not_for_deployment",
        }


class ReceiptBBackend:
    """Adapter around ``receipt_b.pipeline.ReceiptModel`` (one fresh instance per deployment).

    B's package exposes Python methods only (health/load/predict). It has no HTTP layer and
    no switching API, so C owns instance lifecycle, locking, preheating and rollback.
    """

    def __init__(self, model_root: Path | str, backend: str = "torch",
                 detector_device: str = "cpu", ocr_device: str = "cpu", threads: int = 4) -> None:
        from receipt_b.pipeline import ReceiptModel as BReceiptModel

        self.model_root = Path(model_root)
        self.backend = backend
        self._model = BReceiptModel(
            model_root=str(self.model_root), backend=backend,
            detector_device=detector_device, ocr_device=ocr_device, threads=threads,
        )

    def load(self, model_version: str) -> dict[str, Any]:
        return self._model.load(model_version)

    def health(self) -> dict[str, Any]:
        return self._model.health()

    def predict(self, image_path: Path, sample_id: str, confidence: float | None = None) -> dict[str, Any]:
        kwargs: dict[str, Any] = {}
        if confidence is not None:
            kwargs["confidence"] = float(confidence)
        return self._model.predict(str(image_path), sample_id=sample_id, **kwargs)

    def preheat(self) -> None:
        """Warm the detector and the OCR recogniser without touching real receipts."""
        from PIL import Image

        tile = Image.new("RGB", (64, 64), "white")
        # A near-1 threshold keeps the detector path warm without OCR-ing hundreds of noise boxes.
        self._model.predict(tile, sample_id="__preheat__", confidence=0.999)
        if hasattr(self._model, "recognize_crops"):
            self._model.recognize_crops([tile])


@dataclass
class LoadedModel:
    version: str
    backend: str
    threshold: float
    instance: ReceiptModel
    health: dict[str, Any] = field(default_factory=dict)


class ModelManager:
    """Holds the currently serving model instance and swaps it atomically.

    Every switch builds a *new* instance in the background, loads, verifies and preheats it.
    Only after all checks pass does the pointer get replaced under a lock, so in-flight
    requests never see half-loaded weights and a failed switch leaves the old model intact.
    """

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.RLock()
        self._current: LoadedModel | None = None

    # ----- bundle metadata -----
    def bundle_dir(self, version: str) -> Path:
        return self.settings.model_root / version

    def describe_bundle(self, version: str) -> dict[str, Any] | None:
        """Return verified metadata for a model bundle, or None when it is not on disk.

        Raises when bundle.json exists but integrity verification fails.
        """
        directory = self.bundle_dir(version)
        if not (directory / "bundle.json").is_file():
            return None
        from receipt_b.bundle import verify_bundle

        metadata = verify_bundle(directory)
        return metadata

    def list_bundles(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        root = self.settings.model_root
        if not root.is_dir():
            return items
        for directory in sorted(path for path in root.iterdir() if path.is_dir()):
            manifest = directory / "bundle.json"
            if not manifest.is_file():
                continue
            try:
                raw = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            items.append({
                "model_version": raw.get("model_version", directory.name),
                "artifact_purpose": raw.get("artifact_purpose"),
                "admission_status": raw.get("admission_status"),
                "bundle_sha256": raw.get("bundle_sha256"),
                "dataset_version": raw.get("dataset_version"),
                "protocol_sha256": raw.get("protocol_sha256"),
                "backend_available": {
                    "torch": (directory / raw.get("detector_path", "detector.pt")).is_file(),
                    "onnx": bool(raw.get("onnx_path")) and (directory / raw["onnx_path"]).is_file(),
                },
                "config": raw.get("config", {}),
            })
        return items

    # ----- instance lifecycle -----
    def is_mock_version(self, version: str) -> bool:
        return version.endswith("mock") or version == "R0-mock"

    def load_version(self, version: str, backend: str = "torch", threshold: float = 0.25) -> LoadedModel:
        """Build a brand-new instance, load it, preheat and health-check it.

        Raises on any problem; the currently serving instance is never touched here.
        """
        if backend not in {"torch", "onnx"}:
            raise ValueError("backend must be 'torch' or 'onnx'")
        if self.is_mock_version(version):
            instance: ReceiptModel = MockReceiptModel(self.settings.model_root)
        else:
            instance = ReceiptBBackend(
                self.settings.model_root, backend=backend,
                detector_device=self.settings.detector_device,
                ocr_device=self.settings.ocr_device, threads=self.settings.cpu_threads,
            )
        instance.load(version)
        if hasattr(instance, "preheat"):
            instance.preheat()
        health = instance.health()
        if not health.get("ready"):
            raise RuntimeError("model health check failed after load/preheat")
        return LoadedModel(version=version, backend=backend, threshold=float(threshold),
                           instance=instance, health=health)

    def activate(self, loaded: LoadedModel) -> LoadedModel | None:
        """Atomically replace the serving pointer and return the previous instance."""
        with self._lock:
            previous = self._current
            self._current = loaded
            return previous

    def current(self) -> LoadedModel | None:
        with self._lock:
            return self._current

    def health(self) -> dict[str, Any]:
        with self._lock:
            if self._current is None:
                return {"ready": False, "model_version": None, "backend": None}
            return dict(self._current.health)

    def predict(self, image_path: Path, sample_id: str, confidence: float | None = None) -> dict[str, Any]:
        # Serialise inference: Paddle/YOLO objects are not assumed safe for concurrent calls.
        with self._lock:
            if self._current is None:
                raise RuntimeError("no model loaded")
            return self._current.instance.predict(image_path, sample_id, confidence=confidence)