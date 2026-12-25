from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from service.app import create_app
from service.config import Settings


def _png_bytes() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (120, 160), "white").save(buffer, format="PNG")
    return buffer.getvalue()


class FakeLabelStudio:
    configured = True

    def __init__(self) -> None:
        self.tasks: list[dict] = []
        self.predictions: list[tuple[str, dict]] = []
        self.fail_next = False

    def create_task(self, payload: dict) -> str:
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("simulated outage")
        self.tasks.append(payload)
        return str(1000 + len(self.tasks))

    def create_prediction(self, task_id, payload: dict) -> dict:
        self.predictions.append((str(task_id), payload))
        return {"id": len(self.predictions)}


@pytest.fixture()
def app_env(tmp_path: Path):
    return tmp_path


def _new_app(tmp_path: Path, **overrides):
    settings = Settings(
        data_dir=tmp_path / "data",
        model_root=tmp_path / "models",
        artifacts_root=tmp_path / "artifacts",
        admin_token="secret-token",
        initial_model_version="R0-mock",
        **overrides,
    )
    (tmp_path / "models").mkdir(parents=True, exist_ok=True)
    fake_ls = FakeLabelStudio()
    app = create_app(settings, label_studio=fake_ls)
    return TestClient(app), fake_ls


def _predict(client: TestClient, sample_id: str | None = "cord_train_0026") -> dict:
    url = "/predict" + (f"?sample_id={sample_id}" if sample_id else "")
    resp = client.post(url, files={"file": ("receipt.png", _png_bytes(), "image/png")})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_predict_and_upload_roundtrip(tmp_path: Path) -> None:
    client, _ = _new_app(tmp_path)
    health = client.get("/health").json()
    assert health["service"] == "ok"
    assert health["model"]["ready"] is True
    assert health["deployment"]["model_version"] == "R0-mock"

    payload = _predict(client)
    assert payload["prediction_id"].startswith("pred-")
    assert payload["model_version"] == "R0-mock"
    assert payload["deployment_id"] == health["deployment"]["deployment_id"]
    assert payload["lines"] == [] and payload["total_amount"] is None

    image = client.get(payload["image_url"])
    assert image.status_code == 200
    assert image.content == _png_bytes()

    assert client.get("/").status_code == 200
    assert "识别与反馈" in client.get("/").text


def test_predict_rejects_non_image(tmp_path: Path) -> None:
    client, _ = _new_app(tmp_path)
    resp = client.post("/predict", files={"file": ("a.txt", b"hello", "text/plain")})
    assert resp.status_code == 415


def test_feedback_dedupe_merge_and_conflicts(tmp_path: Path) -> None:
    client, _ = _new_app(tmp_path)
    pred = _predict(client)

    # 1) retry with the same idempotency key -> no new row
    body = {"prediction_id": pred["prediction_id"], "idempotency_key": "k1",
            "correct": False, "error_type": "total_amount", "corrected_text": "16500"}
    first = client.post("/feedback", json=body).json()
    assert first["queued"] is True and first["duplicate"] is False and first["merged"] is False
    retry = client.post("/feedback", json=body).json()
    assert retry["duplicate"] is True
    assert retry["feedback"]["feedback_id"] == first["feedback"]["feedback_id"]
    assert retry["feedback"]["duplicate_count"] == 1
    assert len(client.get("/queue").json()["items"]) == 1

    # 2) a different request for the same image + same issue merges the count
    second = client.post("/feedback", json={
        "prediction_id": pred["prediction_id"], "idempotency_key": "k2",
        "correct": False, "error_type": "total_amount", "corrected_text": "16500",
    }).json()
    assert second["merged"] is True and second["conflict"] is False
    assert second["feedback"]["report_count"] == 2
    assert second["feedback"]["priority"] > first["feedback"]["priority"]
    assert len(client.get("/queue").json()["items"]) == 1

    # 3) a different correction for the same issue is preserved as a conflict record
    third = client.post("/feedback", json={
        "prediction_id": pred["prediction_id"], "idempotency_key": "k3",
        "correct": False, "error_type": "total_amount", "corrected_text": "17000",
    }).json()
    assert third["merged"] is True and third["conflict"] is True
    conflicts = client.get(f"/queue/{first['feedback']['feedback_id']}/conflicts").json()["conflicts"]
    assert [c["corrected_text"] for c in conflicts] == ["17000"]

    # 4) "correct" feedback is stored but kept out of the review queue
    ok = client.post("/feedback", json={"prediction_id": pred["prediction_id"],
                                        "idempotency_key": "ok1", "correct": True}).json()
    assert ok["queued"] is False
    queue = client.get("/queue").json()
    assert queue["counts"]["pending"] == 1
    assert queue["counts"]["correct"] == 1
    assert len(queue["items"]) == 1

    # 5) missing fields rejected
    assert client.post("/feedback", json={"prediction_id": pred["prediction_id"],
                                          "idempotency_key": "x", "correct": False}).status_code == 422
    assert client.post("/feedback", json={"prediction_id": "nope", "idempotency_key": "y",
                                          "correct": False, "error_type": "wrong_text"}).status_code == 404


def test_push_retry_and_export(tmp_path: Path) -> None:
    client, fake_ls = _new_app(tmp_path)
    pred = _predict(client)
    fb = client.post("/feedback", json={
        "prediction_id": pred["prediction_id"], "idempotency_key": "p1",
        "correct": False, "error_type": "missing_box", "corrected_text": "漏了一行 TOTAL",
    }).json()["feedback"]

    # Label Studio outage -> retry state, nothing created
    fake_ls.fail_next = True
    failed = client.post(f"/queue/{fb['feedback_id']}/push")
    assert failed.status_code == 503
    counts = client.get("/queue").json()["counts"]
    assert counts["retry"] == 1 and counts["pushed"] == 0

    # retry works and creates exactly one task
    ok = client.post(f"/queue/{fb['feedback_id']}/push").json()
    assert ok["pushed"] is True and ok["duplicate"] is False
    assert ok["label_studio_task_id"] == "1001"
    again = client.post(f"/queue/{fb['feedback_id']}/push").json()
    assert again["duplicate"] is True and len(fake_ls.tasks) == 1
    task_data = fake_ls.tasks[0]["data"]
    assert task_data["feedback_id"] == fb["feedback_id"]
    assert task_data["image"].endswith(pred["image_url"])
    assert task_data["error_type"] == "missing_box"

    # review transition
    assert client.post(f"/queue/{fb['feedback_id']}/review").status_code == 200
    assert client.get("/queue").json()["counts"]["reviewed"] == 1

    # export contains the error event with protocol_sha256 and excludes correct feedback
    client.post("/feedback", json={"prediction_id": pred["prediction_id"],
                                   "idempotency_key": "c1", "correct": True})
    exported = client.get("/feedback/export", params={"model_version": "R0-mock"}).json()
    assert exported["count"] == 1
    lines = Path(exported["path"]).read_text(encoding="utf-8").strip().splitlines()
    record = json.loads(lines[0])
    assert record["feedback_id"] == fb["feedback_id"]
    assert "protocol_sha256" in record and record["protocol_sha256"] is None
    assert record["review_status"] == "reviewed"


def test_switch_requires_admin_and_rolls_back(tmp_path: Path) -> None:
    client, _ = _new_app(tmp_path)
    initial = client.get("/health").json()["deployment"]

    body = {"model_version": "R1-mock", "backend": "torch", "threshold": 0.5}
    assert client.post("/models/switch", json=body).status_code == 401
    assert client.post("/models/switch", json=body, headers={"X-Admin-Token": "wrong"}).status_code == 401

    switched = client.post("/models/switch", json=body, headers={"X-Admin-Token": "secret-token"})
    assert switched.status_code == 200, switched.text
    data = switched.json()
    assert data["switched"] is True
    assert data["deployment"]["model_version"] == "R1-mock"
    assert data["deployment"]["threshold"] == 0.5
    assert data["previous_deployment_id"] == initial["deployment_id"]

    missing = client.post("/models/switch", json={"model_version": "does-not-exist"},
                          headers={"X-Admin-Token": "secret-token"})
    assert missing.status_code == 404
    assert client.get("/health").json()["model"]["model_version"] == "R1-mock"

    rolled = client.post("/models/rollback", headers={"X-Admin-Token": "secret-token"})
    assert rolled.status_code == 200, rolled.text
    assert rolled.json()["deployment"]["model_version"] == "R0-mock"
    assert client.get("/health").json()["model"]["model_version"] == "R0-mock"

    history = client.get("/deployments").json()
    active = [d for d in history["items"] if d["active"]]
    assert len(active) == 1 and active[0]["model_version"] == "R0-mock"
    rejected = [e for e in history["events"] if e["status"] in {"rejected", "failed"}]
    assert rejected  # failed/rejected attempts are audited


def test_integration_only_bundle_requires_development_mode(tmp_path: Path) -> None:
    client, _ = _new_app(tmp_path)
    manager = client.app.state.manager
    manager.describe_bundle = lambda version: {
        "model_version": version, "bundle_sha256": "a" * 64,
        "artifact_purpose": "integration_only", "admission_status": "integration_only_not_for_deployment",
    }
    manager.is_mock_version = lambda version: False
    body = {"model_version": "C-INTEGRATION-v000-e1", "backend": "torch", "threshold": 0.001}
    rejected = client.post("/models/switch", json=body, headers={"X-Admin-Token": "secret-token"})
    assert rejected.status_code == 403
    assert rejected.json()["detail"]["error"] == "integration_only_not_deployable"
    # the old deployment is untouched
    assert client.get("/health").json()["model"]["model_version"] == "R0-mock"