from __future__ import annotations

import hashlib
import json
import os
import uuid
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .model_adapter import ModelManager, MockReceiptModel
from .label_studio import LabelStudioClient
from .storage import Storage, utc_now

BASE_DIR = Path(os.getenv("C_SERVICE_DATA", "service/data"))
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
storage = Storage(str(BASE_DIR / "service.sqlite3"))
manager = ModelManager(MockReceiptModel(os.getenv("MODEL_ROOT", "models")))
label_studio = LabelStudioClient()
manager.switch(os.getenv("INITIAL_MODEL_VERSION", "R0-mock"))
if not storage.active_deployment():
    initial = manager.health()
    storage.add_deployment({
        "deployment_id": f"dep-{uuid.uuid4().hex}",
        "model_version": initial["model_version"],
        "bundle_sha256": hashlib.sha256(initial["model_version"].encode()).hexdigest(),
        "threshold": 0.25,
        "switched_at": utc_now(),
        "previous_deployment_id": None,
    })

app = FastAPI(title="Receipt Feedback Loop C Service", version="0.1.0")
ErrorType = Literal["missing_box", "wrong_box", "wrong_text", "total_amount"]


class FeedbackRequest(BaseModel):
    prediction_id: str
    idempotency_key: str = Field(min_length=1)
    correct: bool = False
    error_type: ErrorType | None = None
    corrected_text: str = ""


class SwitchRequest(BaseModel):
    model_version: str = Field(min_length=1)
    bundle_sha256: str | None = None
    threshold: float = Field(default=0.25, ge=0, le=1)


def admin_guard(x_admin_token: str | None = Header(default=None)) -> None:
    expected = os.getenv("C_ADMIN_TOKEN")
    if expected and x_admin_token != expected:
        raise HTTPException(status_code=401, detail="invalid admin token")


@app.get("/health")
def health() -> dict:
    return {"service": "ok", "model": manager.health(), "deployment": storage.active_deployment()}


@app.post("/predict")
async def predict(file: UploadFile = File(...), sample_id: str | None = None) -> dict:
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=415, detail="an image upload is required")
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="empty upload")
    digest = hashlib.sha256(data).hexdigest()
    suffix = Path(file.filename or "receipt.png").suffix.lower() or ".png"
    target = UPLOAD_DIR / f"{digest}{suffix}"
    target.write_bytes(data)
    deployment = storage.active_deployment()
    if not deployment:
        raise HTTPException(status_code=503, detail="no active deployment")
    payload = manager.predict(target, sample_id or f"upload-{digest[:12]}")
    payload["deployment_id"] = deployment["deployment_id"]
    storage.insert_prediction(payload, str(target), deployment["deployment_id"])
    return payload


@app.post("/feedback")
def feedback(request: FeedbackRequest) -> dict:
    if request.correct:
        return {"accepted": True, "queued": False, "reason": "correct_feedback"}
    if not request.error_type:
        raise HTTPException(status_code=422, detail="error_type is required when correct=false")
    prediction = storage.get_prediction(request.prediction_id)
    if not prediction:
        raise HTTPException(status_code=404, detail="prediction_id not found")
    priority = 100 if request.error_type in {"missing_box", "total_amount"} else 50
    item = {
        "feedback_id": f"feedback-{uuid.uuid4().hex}",
        "prediction_id": request.prediction_id,
        "idempotency_key": request.idempotency_key,
        "sample_id": prediction["sample_id"],
        "model_version": prediction["model_version"],
        "image_sha256": prediction["image_sha256"],
        "deployment_id": prediction["deployment_id"],
        "error_type": request.error_type,
        "corrected_text": request.corrected_text,
        "priority": priority,
        "created_at": utc_now(),
    }
    saved, duplicate = storage.insert_feedback(item)
    return {"accepted": True, "queued": True, "duplicate": duplicate, "feedback": saved}


@app.get("/queue")
def queue(status: str | None = None) -> dict:
    items = storage.queue(status)
    counts = {key: len(storage.queue(key)) for key in ("pending", "pushed", "reviewed", "retry")}
    return {"counts": counts, "items": items}


@app.post("/queue/{feedback_id}/push")
def push_feedback(feedback_id: str) -> dict:
    item = storage.get_feedback(feedback_id)
    if not item:
        raise HTTPException(status_code=404, detail="feedback_id not found")
    if item["label_studio_task_id"]:
        return {"pushed": True, "duplicate": True, "label_studio_task_id": item["label_studio_task_id"]}
    payload = {
        "data": {
            "feedback_id": item["feedback_id"],
            "prediction_id": item["prediction_id"],
            "sample_id": item["sample_id"],
            "image_sha256": item["image_sha256"],
            "error_type": item["error_type"],
            "corrected_text": item["corrected_text"],
        }
    }
    try:
        task_id = label_studio.create_task(payload)
    except RuntimeError as exc:
        storage.update_feedback(feedback_id, review_status="retry")
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    storage.update_feedback(feedback_id, review_status="pushed", label_studio_task_id=task_id)
    return {"pushed": True, "duplicate": False, "label_studio_task_id": task_id}


@app.post("/queue/{feedback_id}/review")
def mark_reviewed(feedback_id: str) -> dict:
    if not storage.get_feedback(feedback_id):
        raise HTTPException(status_code=404, detail="feedback_id not found")
    storage.update_feedback(feedback_id, review_status="reviewed")
    return {"reviewed": True, "feedback_id": feedback_id}


@app.post("/models/switch", dependencies=[Depends(admin_guard)])
def switch_model(request: SwitchRequest) -> dict:
    previous = storage.active_deployment()
    health_data = manager.switch(request.model_version)
    deployment = {
        "deployment_id": f"dep-{uuid.uuid4().hex}",
        "model_version": request.model_version,
        "bundle_sha256": request.bundle_sha256 or hashlib.sha256(request.model_version.encode()).hexdigest(),
        "threshold": request.threshold,
        "switched_at": utc_now(),
        "previous_deployment_id": previous["deployment_id"] if previous else None,
    }
    storage.add_deployment(deployment)
    return {"switched": True, "health": health_data, "deployment": deployment}


@app.post("/models/rollback", dependencies=[Depends(admin_guard)])
def rollback() -> dict:
    current = storage.active_deployment()
    if not current or not current.get("previous_deployment_id"):
        raise HTTPException(status_code=409, detail="no previous deployment available")
    with storage.connect() as db:
        previous = db.execute("SELECT * FROM deployments WHERE deployment_id = ?", (current["previous_deployment_id"],)).fetchone()
    if not previous:
        raise HTTPException(status_code=404, detail="previous deployment record not found")
    manager.switch(previous["model_version"])
    deployment = {
        "deployment_id": f"dep-{uuid.uuid4().hex}",
        "model_version": previous["model_version"],
        "bundle_sha256": previous["bundle_sha256"],
        "threshold": previous["threshold"],
        "switched_at": utc_now(),
        "previous_deployment_id": current["deployment_id"],
    }
    storage.add_deployment(deployment)
    return {"rolled_back": True, "deployment": deployment}


@app.get("/feedback/export")
def export_feedback() -> dict:
    export_dir = BASE_DIR / "feedback"
    export_dir.mkdir(parents=True, exist_ok=True)
    path = export_dir / "R0_events.jsonl"
    items = storage.queue()
    with path.open("w", encoding="utf-8") as handle:
        for item in items:
            handle.write(json.dumps({k: item[k] for k in (
                "feedback_id", "prediction_id", "idempotency_key", "sample_id", "model_version",
                "image_sha256", "deployment_id", "error_type", "corrected_text", "created_at"
            )}, ensure_ascii=False) + "\n")
    return {"path": str(path), "count": len(items)}
