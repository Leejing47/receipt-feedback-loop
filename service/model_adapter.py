from __future__ import annotations

import hashlib
import time
import uuid
from pathlib import Path
from typing import Any, Protocol


class ReceiptModel(Protocol):
    def health(self) -> dict[str, Any]: ...
    def load(self, model_version: str) -> dict[str, Any]: ...
    def predict(self, image_path: Path, sample_id: str) -> dict[str, Any]: ...


class MockReceiptModel:
    """Contract-compatible placeholder until B supplies receipt_b."""

    def __init__(self, model_root: str = "models") -> None:
        self.model_root = Path(model_root)
        self.model_version: str | None = None
        self.bundle_sha256: str | None = None
        self.backend = "mock"
        self.threshold = 0.25

    def health(self) -> dict[str, Any]:
        return {"ready": self.model_version is not None, "model_version": self.model_version, "backend": self.backend}

    def load(self, model_version: str) -> dict[str, Any]:
        if not model_version.strip():
            raise ValueError("model_version is required")
        self.model_version = model_version
        self.bundle_sha256 = hashlib.sha256(model_version.encode()).hexdigest()
        return self.health()

    def predict(self, image_path: Path, sample_id: str) -> dict[str, Any]:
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
            "confidence_threshold": self.threshold,
        }


class ModelManager:
    def __init__(self, model: ReceiptModel) -> None:
        self.model = model

    def health(self) -> dict[str, Any]:
        return self.model.health()

    def predict(self, image_path: Path, sample_id: str) -> dict[str, Any]:
        return self.model.predict(image_path, sample_id)

    def switch(self, model_version: str) -> dict[str, Any]:
        return self.model.load(model_version)
