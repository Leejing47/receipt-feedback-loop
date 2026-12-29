from __future__ import annotations

import hashlib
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


def _unique_png(seed: int) -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGB", (60, 80), (seed % 256, (seed * 7) % 256, (seed * 13) % 256))
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class FakeLabelStudio:
    configured = True

    def __init__(self) -> None:
        self.tasks: list[dict] = []
        self.predictions: list[tuple[str, dict]] = []
        self.fail_next = False
        self.fail_prediction = False

    def create_task(self, payload: dict) -> str:
        if self.fail_next:
            self.fail_next = False
            raise RuntimeError("simulated outage")
        self.tasks.append(payload)
        return str(1000 + len(self.tasks))

    def create_prediction(self, task_id, payload: dict) -> dict:
        if self.fail_prediction:
            raise RuntimeError("simulated prediction outage")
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
    assert health["experiment_mode"] is False
    assert client.get("/api/config").json()["experiment_mode"] is False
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
    # Label Studio (another origin) must be able to fetch uploaded images.
    cross_origin = client.get(payload["image_url"], headers={"Origin": "http://localhost:8080"})
    assert cross_origin.status_code == 200
    assert cross_origin.headers.get("access-control-allow-origin") in {"*", "http://localhost:8080"}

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
    assert ok["prediction_status"] == "attached"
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
    assert record["label_studio_prediction_status"] == "attached"
    assert record["label_studio_prediction_error"] is None


def test_preannotation_failure_is_recorded_without_marking_reviewed(tmp_path: Path) -> None:
    client, fake_ls = _new_app(tmp_path)
    pred = _predict(client)
    fb = client.post("/feedback", json={
        "prediction_id": pred["prediction_id"], "idempotency_key": "pf1",
        "correct": False, "error_type": "wrong_text", "corrected_text": "25000",
    }).json()["feedback"]

    fake_ls.fail_prediction = True
    pushed = client.post(f"/queue/{fb['feedback_id']}/push").json()
    assert pushed["pushed"] is True and pushed["label_studio_task_id"] == "1001"
    assert pushed["prediction_attached"] is False
    assert pushed["prediction_status"] == "failed"
    assert "simulated prediction outage" in pushed["prediction_error"]

    # Task exists and is pushed for review, but never auto-marked reviewed.
    item = client.get("/queue").json()["items"][0]
    assert item["review_status"] == "pushed"
    assert item["ls_prediction_status"] == "failed"
    assert "simulated prediction outage" in item["ls_prediction_error"]

    exported = client.get("/feedback/export", params={"model_version": "R0-mock"}).json()
    record = json.loads(Path(exported["path"]).read_text(encoding="utf-8").splitlines()[0])
    assert record["label_studio_prediction_status"] == "failed"
    assert "simulated prediction outage" in record["label_studio_prediction_error"]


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


def test_merged_request_retry_keeps_idempotency_and_raw_events(tmp_path: Path) -> None:
    """B reproduction: key1, key2, key2 -> 2 raw events, 1 queue row, report_count=2, 1 retry."""
    client, _ = _new_app(tmp_path)
    pred = _predict(client)

    def submit(key: str):
        return client.post("/feedback", json={
            "prediction_id": pred["prediction_id"], "idempotency_key": key,
            "correct": False, "error_type": "total_amount", "corrected_text": "16500",
        }).json()

    first, second, retry = submit("key1"), submit("key2"), submit("key2")
    assert (first["merged"], first["duplicate"]) == (False, False)
    assert (second["merged"], second["duplicate"]) == (True, False)
    # The retry of the merged request must be a duplicate, not a third report.
    assert (retry["merged"], retry["duplicate"]) == (False, True)
    assert retry["feedback"]["report_count"] == 2
    assert retry["feedback"]["duplicate_count"] == 1
    assert retry["event_id"] == second["event_id"]

    queue = client.get("/queue").json()
    assert len(queue["items"]) == 1
    item = queue["items"][0]
    assert item["report_count"] == 2 and item["duplicate_count"] == 1

    exported = client.get("/feedback/export", params={"model_version": "R0-mock"}).json()
    assert exported["count"] == 2
    lines = [json.loads(line) for line in Path(exported["path"]).read_text(encoding="utf-8").splitlines()]
    assert len({line["feedback_id"] for line in lines}) == 2
    assert {line["idempotency_key"] for line in lines} == {"key1", "key2"}
    assert len({line["queue_feedback_id"] for line in lines}) == 1
    assert sorted(line["retry_count"] for line in lines) == [0, 1]
    assert all(line["queue_report_count"] == 2 for line in lines)


def test_raw_export_21_candidates_22_events_keeps_duplicate_candidate_visible(tmp_path: Path) -> None:
    """B reproduction: 21 candidates, 22 independent events -> export has 22 raw events."""
    client, _ = _new_app(tmp_path)
    sample_events: dict[str, int] = {}
    for i in range(21):
        resp = client.post(f"/predict?sample_id=cand_{i:02d}",
                           files={"file": (f"c{i}.png", _unique_png(i), "image/png")})
        assert resp.status_code == 200, resp.text
        pred = resp.json()
        count = 2 if i == 20 else 1
        for j in range(count):
            fb = client.post("/feedback", json={
                "prediction_id": pred["prediction_id"], "idempotency_key": f"cand-{i}-{j}",
                "correct": False, "error_type": "total_amount",
                "corrected_text": "25000",
            }).json()
            assert fb["queued"] is True
            sample_events[pred["sample_id"]] = sample_events.get(pred["sample_id"], 0) + 1
    assert sum(sample_events.values()) == 22

    queue = client.get("/queue").json()
    assert len(queue["items"]) == 21
    doubled = [item for item in queue["items"] if item["sample_id"] == "cand_20"][0]
    assert doubled["report_count"] == 2

    exported = client.get("/feedback/export", params={"model_version": "R0-mock"}).json()
    assert exported["count"] == 22
    records = [json.loads(line) for line in Path(exported["path"]).read_text(encoding="utf-8").splitlines()]
    by_sample: dict[str, int] = {}
    for record in records:
        by_sample[record["sample_id"]] = by_sample.get(record["sample_id"], 0) + 1
    assert by_sample["cand_20"] == 2
    assert len({r["feedback_id"] for r in records}) == 22
    assert len({r["idempotency_key"] for r in records}) == 22
    # B's ranking sees 2 independent events for cand_20; severity is equal for all here.
    top = sorted(by_sample.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    assert top == ("cand_20", 2)


def test_export_filters_correct_version_and_protocol(tmp_path: Path) -> None:
    client, _ = _new_app(tmp_path)
    pred = _predict(client)
    client.post("/feedback", json={"prediction_id": pred["prediction_id"], "idempotency_key": "ok",
                                   "correct": True})
    # Correct-only submission produces no export row.
    assert client.get("/feedback/export", params={"model_version": "R0-mock"}).json()["count"] == 0

    client.post("/feedback", json={"prediction_id": pred["prediction_id"], "idempotency_key": "err1",
                                   "correct": False, "error_type": "wrong_text", "corrected_text": "A"})
    # Mock event has protocol_sha256=null, so formal-only export rejects it.
    assert client.get("/feedback/export", params={
        "model_version": "R0-mock", "official_only": True}).json()["count"] == 0

    # Another model version does not leak into this round's export.
    client.post("/models/switch", json={"model_version": "R1-mock", "threshold": 0.25},
                headers={"X-Admin-Token": "secret-token"})
    pred_r1 = _predict(client)
    client.post("/feedback", json={"prediction_id": pred_r1["prediction_id"], "idempotency_key": "err2",
                                   "correct": False, "error_type": "wrong_text", "corrected_text": "B"})
    only_r0 = client.get("/feedback/export", params={"model_version": "R0-mock"}).json()
    only_r1 = client.get("/feedback/export", params={"model_version": "R1-mock"}).json()
    assert only_r0["count"] == 1 and only_r1["count"] == 1

    # A frozen-protocol event passes official_only + protocol digest filter.
    storage = client.app.state.storage
    storage.insert_feedback({
        "feedback_id": "feedback-official-1", "prediction_id": "pred-x", "idempotency_key": "official-1",
        "sample_id": "cand_99", "model_version": "R0", "image_sha256": "f" * 64,
        "protocol_sha256": "p" * 64, "deployment_id": "dep-x", "bundle_sha256": "b" * 64,
        "backend": "torch", "threshold": 0.25, "error_type": "wrong_text", "corrected_text": "C",
        "correct": False, "priority": 50, "created_at": "2026-12-25T00:00:00+00:00",
    })
    official = client.get("/feedback/export", params={
        "model_version": "R0", "protocol_sha256": "p" * 64, "official_only": True}).json()
    assert official["count"] == 1
    line = json.loads(Path(official["path"]).read_text(encoding="utf-8").splitlines()[0])
    assert line["bundle_sha256"] == "b" * 64 and line["backend"] == "torch"
    assert line["confidence_threshold"] == 0.25 and line["protocol_sha256"] == "p" * 64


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


def test_predictions_export_for_feedback_events(tmp_path: Path) -> None:
    client, _ = _new_app(tmp_path)
    pred = _predict(client)
    client.post("/feedback", json={"prediction_id": pred["prediction_id"], "idempotency_key": "pred-export-1",
                                   "correct": False, "error_type": "wrong_text", "corrected_text": "A"})
    exported = client.get("/predictions/export", params={
        "model_version": "R0-mock", "only_feedback": True}).json()
    assert exported["count"] == 1
    path = Path(exported["path"])
    assert exported["sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    payload = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
    assert payload["prediction_id"] == pred["prediction_id"]
    assert payload["sample_id"] == pred["sample_id"]
    assert payload["model_version"] == "R0-mock"
    assert "lines" in payload and "total_amount" in payload
    # a prediction without any feedback event is excluded when only_feedback=true
    pred2 = _predict(client)
    exported2 = client.get("/predictions/export", params={
        "model_version": "R0-mock", "only_feedback": True}).json()
    assert exported2["count"] == 1
    all_predictions = client.get("/predictions/export", params={"model_version": "R0-mock"}).json()
    assert all_predictions["count"] == 2
    assert pred2["prediction_id"] != pred["prediction_id"]