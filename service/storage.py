from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def base_priority(error_type: str) -> int:
    """Missing boxes and wrong totals are the most damaging errors."""
    return 100 if error_type in {"missing_box", "total_amount"} else 50


def combined_priority(error_type: str, report_count: int) -> int:
    """Base severity plus a capped bonus for independent reports of the same issue."""
    return base_priority(error_type) + min(max(report_count - 1, 0), 20) * 5


class Storage:
    def __init__(self, db_path: str | Path = "service/data/service.sqlite3") -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def initialize(self) -> None:
        with self.connect() as db:
            had_event_log = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'feedback_events'"
            ).fetchone() is not None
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
                    report_count INTEGER NOT NULL DEFAULT 1,
                    priority INTEGER NOT NULL DEFAULT 0, review_status TEXT NOT NULL DEFAULT 'pending',
                    label_studio_task_id TEXT, ls_prediction_status TEXT, ls_prediction_error TEXT,
                    created_at TEXT NOT NULL,
                    protocol_sha256 TEXT, backend TEXT, threshold REAL,
                    correct INTEGER NOT NULL DEFAULT 0, legacy INTEGER NOT NULL DEFAULT 0
                );
                -- Append-only log of independent logical feedback events.
                -- Every client idempotency_key lives here exactly once, including
                -- requests that were merged into an earlier queue issue row.
                CREATE TABLE IF NOT EXISTS feedback_events (
                    event_id TEXT PRIMARY KEY,
                    prediction_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    sample_id TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    image_sha256 TEXT NOT NULL,
                    protocol_sha256 TEXT,
                    deployment_id TEXT NOT NULL,
                    bundle_sha256 TEXT,
                    backend TEXT,
                    confidence_threshold REAL,
                    error_type TEXT NOT NULL,
                    corrected_text TEXT NOT NULL,
                    correct INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    queue_feedback_id TEXT,
                    retry_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS feedback_conflicts (
                    conflict_id TEXT PRIMARY KEY, feedback_id TEXT NOT NULL,
                    prediction_id TEXT NOT NULL, sample_id TEXT NOT NULL,
                    image_sha256 TEXT NOT NULL, model_version TEXT NOT NULL,
                    error_type TEXT NOT NULL, corrected_text TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL, created_at TEXT NOT NULL,
                    event_id TEXT
                );
                CREATE TABLE IF NOT EXISTS deployments (
                    deployment_id TEXT PRIMARY KEY, model_version TEXT NOT NULL,
                    bundle_sha256 TEXT, backend TEXT NOT NULL DEFAULT 'torch',
                    threshold REAL NOT NULL, switched_at TEXT NOT NULL,
                    previous_deployment_id TEXT, active INTEGER NOT NULL DEFAULT 1,
                    artifact_purpose TEXT, admission_status TEXT
                );
                CREATE TABLE IF NOT EXISTS deployment_events (
                    event_id TEXT PRIMARY KEY, model_version TEXT, backend TEXT,
                    threshold REAL, action TEXT NOT NULL, status TEXT NOT NULL,
                    reason TEXT, created_at TEXT NOT NULL
                );
                """
            )
            self._ensure_columns(db, "deployments", {
                "backend": "TEXT NOT NULL DEFAULT 'torch'",
                "artifact_purpose": "TEXT",
                "admission_status": "TEXT",
            })
            self._ensure_columns(db, "feedback", {
                "report_count": "INTEGER NOT NULL DEFAULT 1",
                "protocol_sha256": "TEXT",
                "backend": "TEXT",
                "threshold": "REAL",
                "correct": "INTEGER NOT NULL DEFAULT 0",
                "legacy": "INTEGER NOT NULL DEFAULT 0",
                "ls_prediction_status": "TEXT",
                "ls_prediction_error": "TEXT",
            })
            self._ensure_columns(db, "feedback_conflicts", {"event_id": "TEXT"})
            if not had_event_log:
                # Pre-event-log rows have no original request evidence; mark them as
                # development history so they are never exported as formal FB events.
                db.execute("UPDATE feedback SET legacy = 1")

    @staticmethod
    def _ensure_columns(db: sqlite3.Connection, table: str, columns: dict[str, str]) -> None:
        existing = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
        for name, definition in columns.items():
            if name not in existing:
                db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    # ----- predictions -----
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

    def list_predictions_for_export(self, *, model_version: str | None = None,
                                    protocol_sha256: str | None = None,
                                    official_only: bool = False,
                                    only_feedback: bool = False) -> list[sqlite3.Row]:
        if only_feedback:
            sql = ("SELECT DISTINCT p.* FROM predictions p "
                   "JOIN feedback_events e ON e.prediction_id = p.prediction_id "
                   "WHERE e.correct = 0")
            params: list[Any] = []
            if model_version:
                sql += " AND e.model_version = ?"
                params.append(model_version)
            if protocol_sha256:
                sql += " AND e.protocol_sha256 = ?"
                params.append(protocol_sha256)
            if official_only:
                sql += " AND e.protocol_sha256 IS NOT NULL AND e.protocol_sha256 != ''"
        else:
            sql = "SELECT p.* FROM predictions p WHERE 1 = 1"
            params = []
            if model_version:
                sql += " AND p.model_version = ?"
                params.append(model_version)
        sql += " ORDER BY p.created_at, p.prediction_id"
        with self.connect() as db:
            return db.execute(sql, params).fetchall()

    # ----- feedback -----
    def _feedback_row(self, db: sqlite3.Connection, feedback_id: str) -> sqlite3.Row | None:
        return db.execute("SELECT * FROM feedback WHERE feedback_id = ?", (feedback_id,)).fetchone()

    def get_feedback_event(self, idempotency_key: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM feedback_events WHERE idempotency_key = ?", (idempotency_key,)).fetchone()
            return dict(row) if row else None

    def insert_feedback(self, item: dict[str, Any]) -> tuple[dict[str, Any], dict[str, bool]]:
        """Record one feedback request.

        Two layers are kept:
        - ``feedback_events``: append-only log of independent logical events. Every
          ``idempotency_key`` is stored here once, including requests later merged into
          an existing queue issue row, so retries of merged requests are still detected.
        - ``feedback``: aggregated issue rows shown in the UI queue.

        Rules:
        - Same ``idempotency_key`` anywhere in the event log -> client retry only:
          bump the event and queue retry counters, never ``report_count``.
        - New key for the same image + error_type + model_version -> new raw event row,
          merged into the existing queue issue (``report_count`` +1).
        - A different correction text for the same issue is kept in ``feedback_conflicts``.
        """
        meta = {"duplicate": False, "merged": False, "conflict": False}
        correct = bool(item.get("correct"))
        with self.connect() as db:
            existing_event = db.execute(
                "SELECT * FROM feedback_events WHERE idempotency_key = ?", (item["idempotency_key"],)
            ).fetchone()
            if existing_event:
                db.execute(
                    "UPDATE feedback_events SET retry_count = retry_count + 1 WHERE event_id = ?",
                    (existing_event["event_id"],),
                )
                queue_id = existing_event["queue_feedback_id"] or existing_event["event_id"]
                if db.execute("SELECT 1 FROM feedback WHERE feedback_id = ?", (queue_id,)).fetchone():
                    db.execute(
                        "UPDATE feedback SET duplicate_count = duplicate_count + 1 WHERE feedback_id = ?",
                        (queue_id,),
                    )
                    meta["duplicate"] = True
                    saved = dict(self._feedback_row(db, queue_id))
                    saved["event_id"] = existing_event["event_id"]
                    return saved, meta
                meta["duplicate"] = True
                saved = dict(existing_event)
                saved["feedback_id"] = existing_event["event_id"]
                return saved, meta

            event_id = item["feedback_id"]
            if correct:
                queue_id = event_id
                db.execute(
                    """INSERT INTO feedback
                    (feedback_id, prediction_id, idempotency_key, sample_id, model_version,
                     image_sha256, deployment_id, error_type, corrected_text, priority, created_at,
                     protocol_sha256, backend, threshold, correct, review_status)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (event_id, item["prediction_id"], item["idempotency_key"], item["sample_id"],
                     item["model_version"], item["image_sha256"], item["deployment_id"],
                     "", "", 0, item["created_at"], item.get("protocol_sha256"),
                     item.get("backend"), item.get("threshold"), 1, "correct"),
                )
            else:
                target = db.execute(
                    """SELECT * FROM feedback
                    WHERE image_sha256 = ? AND error_type = ? AND model_version = ?
                      AND correct = 0 AND legacy = 0
                    ORDER BY created_at LIMIT 1""",
                    (item["image_sha256"], item["error_type"], item["model_version"]),
                ).fetchone()
                if target:
                    queue_id = target["feedback_id"]
                    report_count = int(target["report_count"]) + 1
                    priority = combined_priority(target["error_type"], report_count)
                    db.execute(
                        "UPDATE feedback SET report_count = ?, priority = ? WHERE feedback_id = ?",
                        (report_count, priority, queue_id),
                    )
                    corrected = (item.get("corrected_text") or "").strip()
                    if corrected and corrected != (target["corrected_text"] or "").strip():
                        duplicate_conflict = db.execute(
                            """SELECT 1 FROM feedback_conflicts
                            WHERE feedback_id = ? AND corrected_text = ?""",
                            (queue_id, corrected),
                        ).fetchone()
                        if not duplicate_conflict:
                            db.execute(
                                """INSERT INTO feedback_conflicts
                                (conflict_id, feedback_id, prediction_id, sample_id, image_sha256,
                                 model_version, error_type, corrected_text, idempotency_key,
                                 created_at, event_id)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                                (f"conflict-{uuid.uuid4().hex}", queue_id, item["prediction_id"],
                                 item["sample_id"], item["image_sha256"], item["model_version"],
                                 item["error_type"], corrected, item["idempotency_key"], utc_now(),
                                 event_id),
                            )
                            meta["conflict"] = True
                    meta["merged"] = True
                else:
                    queue_id = event_id
                    db.execute(
                        """INSERT INTO feedback
                        (feedback_id, prediction_id, idempotency_key, sample_id, model_version,
                         image_sha256, deployment_id, error_type, corrected_text, priority, created_at,
                         protocol_sha256, backend, threshold, correct, review_status)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (event_id, item["prediction_id"], item["idempotency_key"], item["sample_id"],
                         item["model_version"], item["image_sha256"], item["deployment_id"],
                         item["error_type"], item.get("corrected_text", ""), item["priority"],
                         item["created_at"], item.get("protocol_sha256"), item.get("backend"),
                         item.get("threshold"), 0, "pending"),
                    )

            db.execute(
                """INSERT INTO feedback_events
                (event_id, prediction_id, idempotency_key, sample_id, model_version,
                 image_sha256, protocol_sha256, deployment_id, bundle_sha256, backend,
                 confidence_threshold, error_type, corrected_text, correct, created_at,
                 queue_feedback_id, retry_count)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)""",
                (event_id, item["prediction_id"], item["idempotency_key"], item["sample_id"],
                 item["model_version"], item["image_sha256"], item.get("protocol_sha256"),
                 item["deployment_id"], item.get("bundle_sha256"), item.get("backend"),
                 item.get("threshold"), "" if correct else item["error_type"],
                 "" if correct else item.get("corrected_text", ""), 1 if correct else 0,
                 item["created_at"], queue_id),
            )
            saved = dict(self._feedback_row(db, queue_id))
            saved["event_id"] = event_id
            return saved, meta

    def queue(self, status: str | None = None, include_correct: bool = False) -> list[dict[str, Any]]:
        query = """SELECT f.*, (SELECT COUNT(*) FROM feedback_conflicts c WHERE c.feedback_id = f.feedback_id) AS conflict_count
                   FROM feedback f WHERE 1 = 1"""
        params: list[Any] = []
        if not include_correct:
            query += " AND f.correct = 0"
        if status:
            query += " AND f.review_status = ?"
            params.append(status)
        query += " ORDER BY f.priority DESC, f.created_at"
        with self.connect() as db:
            return [dict(row) for row in db.execute(query, params).fetchall()]

    def count_by_status(self) -> dict[str, int]:
        counts = {"pending": 0, "pushed": 0, "reviewed": 0, "retry": 0, "correct": 0}
        with self.connect() as db:
            for row in db.execute("SELECT review_status, COUNT(*) AS n FROM feedback GROUP BY review_status"):
                counts[row["review_status"]] = int(row["n"])
        return counts

    def get_feedback(self, feedback_id: str) -> sqlite3.Row | None:
        with self.connect() as db:
            return self._feedback_row(db, feedback_id)

    def update_feedback(self, feedback_id: str, **fields: Any) -> None:
        allowed = {"review_status", "label_studio_task_id", "ls_prediction_status", "ls_prediction_error"}
        values = {key: value for key, value in fields.items() if key in allowed}
        if not values:
            return
        assignments = ", ".join(f"{key} = ?" for key in values)
        with self.connect() as db:
            db.execute(f"UPDATE feedback SET {assignments} WHERE feedback_id = ?", (*values.values(), feedback_id))

    def list_conflicts(self, feedback_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM feedback_conflicts WHERE feedback_id = ? ORDER BY created_at", (feedback_id,)
            ).fetchall()
            return [dict(row) for row in rows]

    def list_feedback_events(self, model_version: str | None = None,
                             protocol_sha256: str | None = None,
                             include_correct: bool = False,
                             official_only: bool = False) -> list[dict[str, Any]]:
        """Return independent raw feedback events joined with their queue row metadata."""
        query = """SELECT e.*, f.review_status, f.label_studio_task_id, f.report_count,
                          f.ls_prediction_status, f.ls_prediction_error,
                          f.duplicate_count AS queue_duplicate_count, f.priority
                   FROM feedback_events e
                   LEFT JOIN feedback f ON f.feedback_id = e.queue_feedback_id
                   WHERE 1 = 1"""
        params: list[Any] = []
        if not include_correct:
            query += " AND e.correct = 0"
        if model_version:
            query += " AND e.model_version = ?"
            params.append(model_version)
        if protocol_sha256:
            query += " AND e.protocol_sha256 = ?"
            params.append(protocol_sha256)
        if official_only:
            query += " AND e.protocol_sha256 IS NOT NULL AND e.protocol_sha256 != ''"
        query += " ORDER BY e.created_at, e.event_id"
        with self.connect() as db:
            return [dict(row) for row in db.execute(query, params).fetchall()]

    # ----- deployments -----
    def add_deployment(self, item: dict[str, Any]) -> dict[str, Any]:
        with self.connect() as db:
            db.execute("UPDATE deployments SET active = 0 WHERE active = 1")
            db.execute(
                """INSERT INTO deployments
                (deployment_id, model_version, bundle_sha256, backend, threshold, switched_at,
                 previous_deployment_id, artifact_purpose, admission_status, active)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)""",
                (item["deployment_id"], item["model_version"], item["bundle_sha256"],
                 item.get("backend", "torch"), item["threshold"], item["switched_at"],
                 item["previous_deployment_id"], item.get("artifact_purpose"),
                 item.get("admission_status")),
            )
            row = db.execute("SELECT * FROM deployments WHERE deployment_id = ?", (item["deployment_id"],)).fetchone()
            return dict(row)

    def active_deployment(self) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM deployments WHERE active = 1 ORDER BY switched_at DESC LIMIT 1").fetchone()
            return dict(row) if row else None

    def get_deployment(self, deployment_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute("SELECT * FROM deployments WHERE deployment_id = ?", (deployment_id,)).fetchone()
            return dict(row) if row else None

    def list_deployments(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM deployments ORDER BY switched_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(row) for row in rows]

    # ----- deployment events (audit log for rejected / failed attempts) -----
    def log_event(self, action: str, status: str, model_version: str | None = None,
                  backend: str | None = None, threshold: float | None = None,
                  reason: str | None = None) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO deployment_events
                (event_id, model_version, backend, threshold, action, status, reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (f"evt-{uuid.uuid4().hex}", model_version, backend, threshold, action, status, reason, utc_now()),
            )

    def list_events(self, limit: int = 50) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM deployment_events ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(row) for row in rows]