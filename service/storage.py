from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Storage:
    def __init__(self, db_path: str = "service/data/service.sqlite3") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS predictions (
                    prediction_id TEXT PRIMARY KEY, sample_id TEXT NOT NULL,
                    image_sha256 TEXT NOT NULL, model_version TEXT NOT NULL,
                    deployment_id TEXT NOT NULL, payload_json TEXT NOT NULL,
                    image_path TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    feedback_id TEXT PRIMARY KEY, prediction_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE, sample_id TEXT NOT NULL,
                    model_version TEXT NOT NULL, image_sha256 TEXT NOT NULL,
                    deployment_id TEXT NOT NULL, error_type TEXT NOT NULL,
                    corrected_text TEXT NOT NULL, duplicate_count INTEGER NOT NULL DEFAULT 0,
                    priority INTEGER NOT NULL DEFAULT 0, review_status TEXT NOT NULL DEFAULT 'pending',
                    label_studio_task_id TEXT, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS deployments (
                    deployment_id TEXT PRIMARY KEY, model_version TEXT NOT NULL,
                    bundle_sha256 TEXT, threshold REAL NOT NULL, switched_at TEXT NOT NULL,
                    previous_deployment_id TEXT, active INTEGER NOT NULL DEFAULT 1
                );
                """
            )

    def insert_prediction(self, payload: dict[str, Any], image_path: str, deployment_id: str) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO predictions
                (prediction_id, sample_id, image_sha256, model_version, deployment_id,
                 payload_json, image_path, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (payload["prediction_id"], payload["sample_id"], payload["image_sha256"],
                 payload["model_version"], deployment_id, json.dumps(payload, ensure_ascii=False),
                 image_path, utc_now()),
            )

    def get_prediction(self, prediction_id: str) -> sqlite3.Row | None:
        with self.connect() as db:
            return db.execute("SELECT * FROM predictions WHERE prediction_id = ?", (prediction_id,)).fetchone()

    def insert_feedback(self, item: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        with self.connect() as db:
            existing = db.execute("SELECT * FROM feedback WHERE idempotency_key = ?", (item["idempotency_key"],)).fetchone()
            if existing:
                db.execute("UPDATE feedback SET duplicate_count = duplicate_count + 1 WHERE feedback_id = ?", (existing["feedback_id"],))
                row = db.execute("SELECT * FROM feedback WHERE feedback_id = ?", (existing["feedback_id"],)).fetchone()
                return dict(row), True
            db.execute(
                """INSERT INTO feedback
                (feedback_id, prediction_id, idempotency_key, sample_id, model_version,
                 image_sha256, deployment_id, error_type, corrected_text, priority, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                tuple(item[k] for k in ("feedback_id", "prediction_id", "idempotency_key", "sample_id", "model_version",
                                        "image_sha256", "deployment_id", "error_type", "corrected_text", "priority", "created_at")),
            )
            return item, False

    def queue(self, status: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as db:
            if status:
                rows = db.execute("SELECT * FROM feedback WHERE review_status = ? ORDER BY priority DESC, created_at", (status,)).fetchall()
            else:
                rows = db.execute("SELECT * FROM feedback ORDER BY priority DESC, created_at").fetchall()
            return [dict(row) for row in rows]

    def get_feedback(self, feedback_id: str) -> sqlite3.Row | None:
        with self.connect() as db:
            return db.execute("SELECT * FROM feedback WHERE feedback_id = ?", (feedback_id,)).fetchone()

    def update_feedback(self, feedback_id: str, **fields: Any) -> None:
        allowed = {"review_status", "label_studio_task_id"}
        values = {key: value for key, value in fields.items() if key in allowed}
        if not values:
            return
        assignments = ", ".join(f"{key} = ?" for key in values)
        with self.connect() as db:
            db.execute(f"UPDATE feedback SET {assignments} WHERE feedback_id = ?", (*values.values(), feedback_id))

    def add_deployment(self, item: dict[str, Any]) -> None:
        with self.connect() as db:
            db.execute("UPDATE deployments SET active = 0 WHERE active = 1")
            db.execute(
                """INSERT INTO deployments
                (deployment_id, model_version, bundle_sha256, threshold, switched_at, previous_deployment_id, active)
                VALUES (?, ?, ?, ?, ?, ?, 1)""",
                tuple(item[k] for k in ("deployment_id", "model_version", "bundle_sha256", "threshold", "switched_at", "previous_deployment_id")),
            )

    def active_deployment(self) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM deployments WHERE active = 1 ORDER BY switched_at DESC LIMIT 1").fetchone()
            return dict(row) if row else None
