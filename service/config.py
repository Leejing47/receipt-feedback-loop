from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    """Runtime configuration for the C service.

    All paths are resolved relative to the current working directory unless absolute.
    """

    data_dir: Path = Path("service/data")
    model_root: Path = Path("models")
    artifacts_root: Path = Path("artifacts")
    static_dir: Path = Path(__file__).resolve().parent / "static"
    admin_token: str | None = None
    allow_integration_only: bool = False
    experiment_mode: bool = False
    public_base_url: str = ""
    initial_model_version: str = "R0-mock"
    initial_backend: str = "torch"
    initial_threshold: float = 0.25
    cpu_threads: int = 4
    detector_device: str = "cpu"
    ocr_device: str = "cpu"
    label_studio_url: str = ""
    label_studio_token: str | None = None
    label_studio_project_id: str = ""
    max_upload_mb: int = 20

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            data_dir=Path(os.getenv("C_SERVICE_DATA", "service/data")),
            model_root=Path(os.getenv("MODEL_ROOT", "models")),
            artifacts_root=Path(os.getenv("C_ARTIFACTS_ROOT", "artifacts")),
            admin_token=os.getenv("C_ADMIN_TOKEN") or None,
            allow_integration_only=_flag("C_ALLOW_INTEGRATION_ONLY"),
            experiment_mode=_flag("C_EXPERIMENT_MODE"),
            public_base_url=os.getenv("C_PUBLIC_BASE_URL", "").rstrip("/"),
            initial_model_version=os.getenv("INITIAL_MODEL_VERSION", "R0-mock"),
            initial_backend=os.getenv("INITIAL_MODEL_BACKEND", "torch"),
            initial_threshold=float(os.getenv("INITIAL_MODEL_THRESHOLD", "0.25")),
            cpu_threads=int(os.getenv("C_CPU_THREADS", "4")),
            detector_device=os.getenv("C_DETECTOR_DEVICE", "cpu"),
            ocr_device=os.getenv("C_OCR_DEVICE", "cpu"),
            label_studio_url=os.getenv("LABEL_STUDIO_URL", ""),
            label_studio_token=os.getenv("LABEL_STUDIO_TOKEN") or None,
            label_studio_project_id=os.getenv("LABEL_STUDIO_PROJECT_ID", ""),
            max_upload_mb=int(os.getenv("C_MAX_UPLOAD_MB", "20")),
        )