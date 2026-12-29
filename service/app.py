from __future__ import annotations

import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from PIL import Image
from pydantic import BaseModel, Field

from .admission import check_admission
from .config import Settings
from .label_studio import LabelStudioClient
from .model_adapter import ModelManager
from .storage import Storage, base_priority, utc_now

ALLOWED_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
ErrorType = Literal["missing_box", "wrong_box", "wrong_text", "total_amount"]


class FeedbackRequest(BaseModel):
    prediction_id: str
    idempotency_key: str = Field(min_length=1)
    correct: bool = False
    error_type: ErrorType | None = None
    corrected_text: str = ""


class SwitchRequest(BaseModel):
    model_version: str = Field(min_length=1)
    backend: str = "torch"
    threshold: float = Field(default=0.25, ge=0, le=1)
    bundle_sha256: str | None = None
    development_mode: bool = False
    metrics_path: str | None = None
    benchmark_path: str | None = None
    protocol_path: str | None = None


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def create_app(settings: Settings | None = None, model_manager: ModelManager | None = None,
               label_studio: LabelStudioClient | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    base_dir = Path(settings.data_dir)
    upload_dir = base_dir / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    storage = Storage(base_dir / "service.sqlite3")
    manager = model_manager or ModelManager(settings)
    ls_client = label_studio or LabelStudioClient(
        settings.label_studio_url, settings.label_studio_token, settings.label_studio_project_id
    )

    app = FastAPI(title="Receipt Feedback Loop C Service", version="0.2.0")
    # Label Studio runs on another origin and loads /uploads/<sha>.png directly in the
    # annotator; allow cross-origin reads of uploaded images (read-only methods only).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "HEAD", "OPTIONS"],
        allow_headers=["*"],
    )

    # ----- startup: load the initial model (mock by default, real bundle when configured) -----
    startup_error: str | None = None
    try:
        initial_loaded = manager.load_version(
            settings.initial_model_version, settings.initial_backend, settings.initial_threshold
        )
    except Exception as exc:  # keep the service up with the mock placeholder and record why
        startup_error = f"{type(exc).__name__}: {exc}"
        storage.log_event("startup", "failed", settings.initial_model_version,
                          settings.initial_backend, settings.initial_threshold, startup_error)
        initial_loaded = manager.load_version("R0-mock", "torch", 0.25)
    previous_initial = manager.activate(initial_loaded)
    if previous_initial is None and not storage.active_deployment():
        storage.add_deployment({
            "deployment_id": f"dep-{uuid.uuid4().hex}",
            "model_version": initial_loaded.version,
            "bundle_sha256": initial_loaded.health.get("bundle_sha256") or _sha256_text(initial_loaded.version),
            "backend": initial_loaded.backend,
            "threshold": initial_loaded.threshold,
            "switched_at": utc_now(),
            "previous_deployment_id": None,
            "artifact_purpose": initial_loaded.health.get("artifact_purpose"),
            "admission_status": initial_loaded.health.get("admission_status"),
        })

    app.state.settings = settings
    app.state.storage = storage
    app.state.manager = manager
    app.state.label_studio = ls_client
    app.state.upload_dir = upload_dir
    app.state.startup_error = startup_error

    def admin_guard(x_admin_token: str | None = Header(default=None)) -> None:
        expected = settings.admin_token
        if expected and x_admin_token != expected:
            raise HTTPException(status_code=401, detail="invalid admin token")

    def reject(action: str, version: str, backend: str | None, threshold: float | None,
               status_code: int, error: str, reason: str, **extra: Any) -> HTTPException:
        storage.log_event(action, "rejected", version, backend, threshold, reason)
        return HTTPException(status_code=status_code, detail={"error": error, "reason": reason, **extra})

    # ----- pages and uploaded images -----
    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(Path(settings.static_dir) / "index.html", media_type="text/html; charset=utf-8")

    @app.get("/uploads/{filename}", include_in_schema=False)
    def uploaded_image(filename: str) -> FileResponse:
        safe_name = Path(filename).name
        path = upload_dir / safe_name
        if not path.is_file():
            raise HTTPException(status_code=404, detail="image not found")
        return FileResponse(path)

    # ----- service status -----
    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "service": "ok",
            "experiment_mode": settings.experiment_mode,
            "experiment_notice": (
                "controlled experiment only: model is NOT admitted for production deployment"
                if settings.experiment_mode else ""
            ),
            "model": manager.health(),
            "deployment": storage.active_deployment(),
            "label_studio": {"configured": ls_client.configured},
            "startup_error": startup_error,
        }

    @app.get("/api/config")
    def api_config() -> dict[str, Any]:
        return {
            "allow_integration_only": settings.allow_integration_only,
            "experiment_mode": settings.experiment_mode,
            "admin_required": bool(settings.admin_token),
            "label_studio_configured": ls_client.configured,
        }

    # ----- prediction -----
    @app.post("/predict")
    async def predict(request: Request, file: UploadFile = File(...), sample_id: str | None = None) -> dict[str, Any]:
        if not file.content_type or not file.content_type.startswith("image/"):
            raise HTTPException(status_code=415, detail="an image upload is required")
        data = await file.read()
        if not data:
            raise HTTPException(status_code=400, detail="empty upload")
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(status_code=413, detail="image is too large")
        digest = hashlib.sha256(data).hexdigest()
        suffix = Path(file.filename or "receipt.png").suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            suffix = ".png"
        target = upload_dir / f"{digest}{suffix}"
        if not target.exists():
            target.write_bytes(data)
        deployment = storage.active_deployment()
        if not deployment:
            raise HTTPException(status_code=503, detail="no active deployment")
        try:
            payload = manager.predict(target, sample_id or f"upload-{digest[:12]}", confidence=deployment["threshold"])
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"inference failed: {type(exc).__name__}: {exc}") from exc
        payload["deployment_id"] = deployment["deployment_id"]
        payload["image_url"] = f"/uploads/{target.name}"
        # Pre-annotation regions need positive original image dimensions; Mock backend
        # reports None, so fill them from the stored upload without altering real outputs.
        if not (isinstance(payload.get("width"), int) and payload["width"] > 0
                and isinstance(payload.get("height"), int) and payload["height"] > 0):
            with Image.open(target) as image:
                payload["width"], payload["height"] = int(image.width), int(image.height)
        storage.insert_prediction(payload, str(target), deployment["deployment_id"])
        return payload

    # ----- feedback -----
    @app.post("/feedback")
    def feedback(request: FeedbackRequest) -> dict[str, Any]:
        if request.correct and request.error_type:
            raise HTTPException(status_code=422, detail="error_type must be empty when correct=true")
        if not request.correct and not request.error_type:
            raise HTTPException(status_code=422, detail="error_type is required when correct=false")
        prediction = storage.get_prediction(request.prediction_id)
        if not prediction:
            raise HTTPException(status_code=404, detail="prediction_id not found")
        prediction_payload = json.loads(prediction["payload_json"])
        item = {
            "feedback_id": f"feedback-{uuid.uuid4().hex}",
            "prediction_id": request.prediction_id,
            "idempotency_key": request.idempotency_key,
            "sample_id": prediction["sample_id"],
            "model_version": prediction["model_version"],
            "image_sha256": prediction["image_sha256"],
            "protocol_sha256": prediction_payload.get("protocol_sha256"),
            "deployment_id": prediction["deployment_id"],
            "bundle_sha256": prediction_payload.get("bundle_sha256"),
            "backend": prediction_payload.get("backend"),
            "threshold": prediction_payload.get("confidence_threshold"),
            "error_type": request.error_type or "",
            "corrected_text": request.corrected_text if not request.correct else "",
            "correct": request.correct,
            "priority": base_priority(request.error_type) if request.error_type else 0,
            "created_at": utc_now(),
        }
        saved, meta = storage.insert_feedback(item)
        return {
            "accepted": True,
            "queued": not request.correct,
            "duplicate": meta["duplicate"],
            "merged": meta["merged"],
            "conflict": meta["conflict"],
            "event_id": saved.get("event_id"),
            "feedback": saved,
        }

    # ----- queue -----
    @app.get("/queue")
    def queue(status: str | None = None, include_correct: bool = False) -> dict[str, Any]:
        return {
            "counts": storage.count_by_status(),
            "items": storage.queue(status, include_correct=include_correct),
        }

    @app.get("/queue/{feedback_id}/conflicts")
    def feedback_conflicts(feedback_id: str) -> dict[str, Any]:
        if not storage.get_feedback(feedback_id):
            raise HTTPException(status_code=404, detail="feedback_id not found")
        return {"feedback_id": feedback_id, "conflicts": storage.list_conflicts(feedback_id)}

    @app.post("/queue/{feedback_id}/push")
    def push_feedback(feedback_id: str, request: Request) -> dict[str, Any]:
        item = storage.get_feedback(feedback_id)
        if not item:
            raise HTTPException(status_code=404, detail="feedback_id not found")
        if item["correct"]:
            raise HTTPException(status_code=422, detail="correct feedback does not enter the review queue")
        if item["label_studio_task_id"]:
            return {"pushed": True, "duplicate": True, "label_studio_task_id": item["label_studio_task_id"]}
        prediction_row = storage.get_prediction(item["prediction_id"])
        prediction = json.loads(prediction_row["payload_json"]) if prediction_row else {}
        image_name = Path(prediction_row["image_path"]).name if prediction_row else ""
        base_url = settings.public_base_url or str(request.base_url).rstrip("/")
        payload = {
            "data": {
                "feedback_id": item["feedback_id"],
                "prediction_id": item["prediction_id"],
                "sample_id": item["sample_id"],
                "image_sha256": item["image_sha256"],
                "model_version": item["model_version"],
                "deployment_id": item["deployment_id"],
                "error_type": item["error_type"],
                "corrected_text": item["corrected_text"],
                "image": f"{base_url}/uploads/{image_name}" if image_name else None,
            }
        }
        try:
            task_id = ls_client.create_task(payload)
        except RuntimeError as exc:
            storage.update_feedback(feedback_id, review_status="retry")
            raise HTTPException(status_code=503, detail=f"Label Studio unavailable: {exc}") from exc
        prediction_attached = False
        prediction_error: str | None = None
        if prediction:
            try:
                from receipt_b.label_studio import to_label_studio_prediction

                ls_prediction = to_label_studio_prediction(prediction, int(task_id))
                ls_client.create_prediction(task_id, ls_prediction)
                prediction_attached = True
            except Exception as exc:  # task import already succeeded; keep it and report the gap
                prediction_error = f"{type(exc).__name__}: {exc}"
        prediction_status = "attached" if prediction_attached else ("failed" if prediction else "not_attempted")
        # Task creation succeeded; pre-annotation failure is stored explicitly and never
        # marks the task as reviewed (review_status stays 'pushed' until A submits it).
        storage.update_feedback(feedback_id, review_status="pushed", label_studio_task_id=task_id,
                                ls_prediction_status=prediction_status, ls_prediction_error=prediction_error)
        return {"pushed": True, "duplicate": False, "label_studio_task_id": task_id,
                "prediction_attached": prediction_attached, "prediction_error": prediction_error,
                "prediction_status": prediction_status}

    @app.post("/queue/{feedback_id}/review")
    def mark_reviewed(feedback_id: str) -> dict[str, Any]:
        item = storage.get_feedback(feedback_id)
        if not item:
            raise HTTPException(status_code=404, detail="feedback_id not found")
        if item["correct"]:
            raise HTTPException(status_code=422, detail="correct feedback is not a review task")
        storage.update_feedback(feedback_id, review_status="reviewed")
        return {"reviewed": True, "feedback_id": feedback_id}

    @app.get("/feedback/export")
    def export_feedback(model_version: str | None = None,
                        protocol_sha256: str | None = None,
                        official_only: bool = Query(default=False),
                        include_correct: bool = Query(default=False)) -> dict[str, Any]:
        """Export independent raw feedback events (one line per logical feedback).

        The queue table aggregates repeated reports of the same issue, but FB selection
        counts independent events; history cannot be reconstructed from aggregates, so
        this endpoint reads the append-only ``feedback_events`` log.
        ``official_only=true`` drops events without a frozen protocol digest
        (mock / integration-only bundles), and ``model_version`` / ``protocol_sha256``
        restrict the export to one round's model and protocol.
        """
        events = storage.list_feedback_events(
            model_version=model_version, protocol_sha256=protocol_sha256,
            include_correct=include_correct, official_only=official_only,
        )
        export_dir = base_dir / "feedback"
        export_dir.mkdir(parents=True, exist_ok=True)
        suffix = "_official" if official_only else ""
        name = f"{model_version or 'all'}{suffix}_events.jsonl"
        path = export_dir / name
        lines: list[str] = []
        for event in events:
            record = {
                "feedback_id": event["event_id"],
                "queue_feedback_id": event["queue_feedback_id"],
                "prediction_id": event["prediction_id"],
                "idempotency_key": event["idempotency_key"],
                "sample_id": event["sample_id"],
                "model_version": event["model_version"],
                "image_sha256": event["image_sha256"],
                "protocol_sha256": event["protocol_sha256"],
                "deployment_id": event["deployment_id"],
                "bundle_sha256": event["bundle_sha256"],
                "backend": event["backend"],
                "confidence_threshold": event["confidence_threshold"],
                "error_type": event["error_type"],
                "corrected_text": event["corrected_text"],
                "created_at": event["created_at"],
                "correct": bool(event["correct"]),
                "retry_count": event["retry_count"],
                "queue_report_count": event["report_count"],
                "queue_duplicate_count": event["queue_duplicate_count"],
                "review_status": event["review_status"],
                "label_studio_task_id": event["label_studio_task_id"],
                "label_studio_prediction_status": event["ls_prediction_status"],
                "label_studio_prediction_error": event["ls_prediction_error"],
            }
            lines.append(json.dumps(record, ensure_ascii=False))
        content = "\n".join(lines) + ("\n" if lines else "")
        path.write_text(content, encoding="utf-8", newline="\n")
        return {
            "path": str(path),
            "count": len(events),
            "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "model_version": model_version,
            "protocol_sha256": protocol_sha256,
            "official_only": official_only,
            "include_correct": include_correct,
        }

    @app.get("/predictions/export")
    def export_predictions(model_version: str | None = None,
                           protocol_sha256: str | None = None,
                           official_only: bool = Query(default=False),
                           only_feedback: bool = Query(default=False)) -> dict[str, Any]:
        """Export raw stored prediction payloads as JSONL, one prediction per line.

        ``only_feedback=true`` restricts the export to predictions referenced by an
        incorrect raw feedback event (same model/protocol filters as /feedback/export),
        so A can attach old predictions to the corresponding Label Studio tasks.
        """
        rows = storage.list_predictions_for_export(
            model_version=model_version, protocol_sha256=protocol_sha256,
            official_only=official_only, only_feedback=only_feedback,
        )
        export_dir = base_dir / "feedback"
        export_dir.mkdir(parents=True, exist_ok=True)
        suffix = "_official" if official_only else ""
        name = f"{model_version or 'all'}{suffix}_predictions.jsonl"
        path = export_dir / name
        lines: list[str] = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            lines.append(json.dumps(payload, ensure_ascii=False))
        content = "\n".join(lines) + ("\n" if lines else "")
        path.write_text(content, encoding="utf-8", newline="\n")
        return {
            "path": str(path),
            "count": len(rows),
            "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "bytes": len(content.encode("utf-8")),
            "model_version": model_version,
            "protocol_sha256": protocol_sha256,
            "official_only": official_only,
            "only_feedback": only_feedback,
        }

    # ----- models and deployments -----
    @app.get("/models")
    def list_models() -> dict[str, Any]:
        active = storage.active_deployment()
        current = manager.current()
        return {
            "active": active,
            "current_health": current.health if current else None,
            "bundles": manager.list_bundles(),
            "mock": {"model_version": "R0-mock", "artifact_purpose": "mock"},
            "allow_integration_only": settings.allow_integration_only,
        }

    @app.post("/models/switch", dependencies=[Depends(admin_guard)])
    def switch_model(switch: SwitchRequest) -> dict[str, Any]:
        version = switch.model_version.strip()
        backend = switch.backend
        threshold = float(switch.threshold)
        if backend not in {"torch", "onnx"}:
            raise reject("switch", version, backend, threshold, 422, "invalid_backend", "backend must be torch or onnx")

        try:
            bundle = manager.describe_bundle(version)
        except Exception as exc:
            raise reject("switch", version, backend, threshold, 409, "bundle_verification_failed",
                         f"{type(exc).__name__}: {exc}") from exc
        is_mock = manager.is_mock_version(version)
        admission: dict[str, Any]
        if bundle is None and not is_mock:
            raise reject("switch", version, backend, threshold, 404, "model_not_found",
                         f"no verified bundle named {version!r} under {settings.model_root}")
        if is_mock:
            bundle_sha = _sha256_text(version)
            artifact_purpose = "mock"
            admission = {"eligible": True, "failed_checks": [], "model_version": version,
                         "bundle_sha256": bundle_sha, "backend": backend}
        else:
            bundle_sha = bundle.get("bundle_sha256")
            artifact_purpose = bundle.get("artifact_purpose") or "formal_experiment"
            if switch.bundle_sha256 and switch.bundle_sha256 != bundle_sha:
                raise reject("switch", version, backend, threshold, 409, "bundle_sha256_mismatch",
                             "requested bundle_sha256 differs from verified bundle manifest",
                             actual_bundle_sha256=bundle_sha)
            if artifact_purpose == "integration_only":
                # B's dev/integration bundle is explicitly not deployable; only an operator can
                # opt into development-mode loading, and the deployment record keeps that flag.
                if not (settings.allow_integration_only and switch.development_mode):
                    raise reject("switch", version, backend, threshold, 403, "integration_only_not_deployable",
                                 "this bundle is integration_only; set C_ALLOW_INTEGRATION_ONLY and "
                                 "send development_mode=true to load it for development only",
                                 artifact_purpose=artifact_purpose)
                admission = {"eligible": False, "failed_checks": ["integration_only"], "model_version": version,
                             "bundle_sha256": bundle_sha, "backend": backend,
                             "admission_status": "integration_only_not_for_deployment"}
            else:
                admission = check_admission(settings, version, bundle_sha, backend, switch.metrics_path,
                                            switch.benchmark_path, switch.protocol_path)
                if not admission.get("eligible"):
                    storage.log_event("switch", "rejected", version, backend, threshold,
                                      "admission_rejected:" + ",".join(admission.get("failed_checks", [])))
                    raise HTTPException(status_code=409, detail={
                        "error": "admission_rejected",
                        "reason": "fixed-validation admission gates were not met",
                        "failed_checks": admission.get("failed_checks", []),
                        "decision": admission,
                    })

        # Build + load + preheat a brand-new instance. The old serving instance is untouched.
        try:
            loaded = manager.load_version(version, backend, threshold)
        except Exception as exc:
            storage.log_event("switch", "failed", version, backend, threshold, f"{type(exc).__name__}: {exc}")
            raise HTTPException(status_code=409, detail={
                "error": "model_load_failed", "reason": f"{type(exc).__name__}: {exc}",
                "kept_deployment": storage.active_deployment(),
            }) from exc
        if bundle is not None and loaded.health.get("bundle_sha256") != bundle_sha:
            storage.log_event("switch", "failed", version, backend, threshold, "loaded bundle digest mismatch")
            raise HTTPException(status_code=409, detail={
                "error": "loaded_bundle_mismatch", "kept_deployment": storage.active_deployment(),
            })

        previous_deployment = storage.active_deployment()
        manager.activate(loaded)
        deployment = storage.add_deployment({
            "deployment_id": f"dep-{uuid.uuid4().hex}",
            "model_version": version,
            "bundle_sha256": bundle_sha or loaded.health.get("bundle_sha256"),
            "backend": backend,
            "threshold": threshold,
            "switched_at": utc_now(),
            "previous_deployment_id": previous_deployment["deployment_id"] if previous_deployment else None,
            "artifact_purpose": artifact_purpose,
            "admission_status": loaded.health.get("admission_status") or admission.get("admission_status"),
        })
        storage.log_event("switch", "switched", version, backend, threshold, None)
        return {"switched": True, "health": loaded.health, "deployment": deployment,
                "previous_deployment_id": deployment["previous_deployment_id"], "admission": admission}

    @app.post("/models/rollback", dependencies=[Depends(admin_guard)])
    def rollback() -> dict[str, Any]:
        current = storage.active_deployment()
        if not current or not current.get("previous_deployment_id"):
            storage.log_event("rollback", "rejected", None, None, None, "no previous deployment")
            raise HTTPException(status_code=409, detail="no previous deployment available")
        previous = storage.get_deployment(current["previous_deployment_id"])
        if not previous:
            storage.log_event("rollback", "rejected", None, None, None, "previous deployment record missing")
            raise HTTPException(status_code=404, detail="previous deployment record not found")
        backend = previous.get("backend") or "torch"
        try:
            loaded = manager.load_version(previous["model_version"], backend, previous["threshold"])
        except Exception as exc:
            storage.log_event("rollback", "failed", previous["model_version"], backend,
                              previous["threshold"], f"{type(exc).__name__}: {exc}")
            raise HTTPException(status_code=409, detail={
                "error": "rollback_load_failed", "reason": f"{type(exc).__name__}: {exc}",
                "kept_deployment": storage.active_deployment(),
            }) from exc
        manager.activate(loaded)
        deployment = storage.add_deployment({
            "deployment_id": f"dep-{uuid.uuid4().hex}",
            "model_version": previous["model_version"],
            "bundle_sha256": previous["bundle_sha256"],
            "backend": backend,
            "threshold": previous["threshold"],
            "switched_at": utc_now(),
            "previous_deployment_id": current["deployment_id"],
            "artifact_purpose": previous.get("artifact_purpose"),
            "admission_status": previous.get("admission_status"),
        })
        storage.log_event("rollback", "rolled_back", previous["model_version"], backend,
                          previous["threshold"], None)
        return {"rolled_back": True, "deployment": deployment, "health": loaded.health}

    @app.get("/deployments")
    def deployments() -> dict[str, Any]:
        return {
            "active": storage.active_deployment(),
            "items": storage.list_deployments(),
            "events": storage.list_events(),
        }

    return app


app = create_app()