"""Generate a synthetic feedback export sample for B's 21-candidate / 22-event check.

Runs the real C service against a temporary SQLite DB with MockReceiptModel, submits
22 independent error events over 21 distinct synthetic candidate images (cand_20 gets
two independent events), plus one retry and one correct feedback that must not add
export rows, then writes the JSONL export produced by ``/feedback/export``.

Usage (from repo root, with .venv-c):
    python scripts/make_feedback_export_sample.py docs/evidence/feedback_export_21cand_22events_v1.jsonl
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from service.app import create_app  # noqa: E402
from service.config import Settings  # noqa: E402


def _png(seed: int) -> bytes:
    buffer = io.BytesIO()
    image = Image.new("RGB", (64, 96), (seed % 256, (seed * 7) % 256, (seed * 13) % 256))
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "docs" / "evidence" / "feedback_export_21cand_22events_v1.jsonl"
    tmp_path = Path(tempfile.mkdtemp(prefix="c_feedback_sample_"))
    client = TestClient(create_app(Settings(
        data_dir=tmp_path / "data", model_root=tmp_path / "models",
        artifacts_root=tmp_path / "artifacts", admin_token="synthetic",
        initial_model_version="R0-mock",
    )))
    for i in range(21):
        sample_id = f"cand_{i:02d}"
        pred = client.post(f"/predict?sample_id={sample_id}",
                           files={"file": (f"{sample_id}.png", _png(i), "image/png")}).json()
        reports = 2 if i == 20 else 1
        for j in range(reports):
            resp = client.post("/feedback", json={
                "prediction_id": pred["prediction_id"],
                "idempotency_key": f"{sample_id}-key{j + 1}",
                "correct": False, "error_type": "total_amount",
                "corrected_text": "25000.00",
            }).json()
            assert resp["accepted"] and resp["queued"], resp
        if i == 20:
            # A retry of cand_20's second request is a duplicate, not a 23rd event.
            retry = client.post("/feedback", json={
                "prediction_id": pred["prediction_id"], "idempotency_key": "cand_20-key2",
                "correct": False, "error_type": "total_amount", "corrected_text": "25000.00",
            }).json()
            assert retry["duplicate"] is True and retry["merged"] is False, retry
            assert retry["feedback"]["report_count"] == 2, retry

    exported = client.get("/feedback/export", params={"model_version": "R0-mock"}).json()
    first = json.loads(Path(exported["path"]).read_text(encoding="utf-8").splitlines()[0])
    # A correct feedback on cand_00 must stay out of the default error export.
    ok = client.post("/feedback", json={"prediction_id": first["prediction_id"],
                                        "idempotency_key": "cand_00-ok", "correct": True}).json()
    assert ok["accepted"] and ok["queued"] is False, ok
    exported = client.get("/feedback/export", params={"model_version": "R0-mock"}).json()
    queue = client.get("/queue").json()

    assert exported["count"] == 22, exported
    records = [json.loads(line) for line in Path(exported["path"]).read_text(encoding="utf-8").splitlines()]
    assert len(records) == 22
    counts: dict[str, int] = {}
    for record in records:
        counts[record["sample_id"]] = counts.get(record["sample_id"], 0) + 1
    assert sum(counts.values()) == 22 and counts["cand_20"] == 2 and len(counts) == 21
    assert len(queue["items"]) == 21

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
    summary = {
        "description": "Synthetic sample: 21 candidate images, 22 independent feedback events, 1 retry, 1 correct feedback",
        "model_version": "R0-mock",
        "candidate_images": 21,
        "independent_events_submitted": 22,
        "retries": 1,
        "correct_feedback_submitted": 1,
        "queue_rows": len(queue["items"]),
        "export_rows": len(records),
        "sample_event_counts": {k: counts[k] for k in sorted(counts) if counts[k] > 1},
        "export_sha256": exported["sha256"],
    }
    (out.with_suffix(".summary.json")).write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    client.close()


if __name__ == "__main__":
    main()