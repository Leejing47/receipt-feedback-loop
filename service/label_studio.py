from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class LabelStudioClient:
    """Minimal client for Label Studio's public REST API.

    The service only talks to Label Studio through HTTP (task import and prediction upload);
    it never touches Label Studio's database. It stays disabled until endpoint/token/project
    are configured, and callers translate ``RuntimeError`` into a retry state.

    Task creation is idempotent per ``data.feedback_id``:
    - Before importing, existing project tasks are searched for the same ``feedback_id``.
    - Import uses ``POST /api/projects/{id}/import?return_task_ids=true`` (Label Studio
      1.22 returns only statistics unless task ids are requested explicitly).
    - If the response carries no usable task id (or the request outcome is uncertain),
      the task is looked up by ``feedback_id`` before raising, so a created task is never
      reported as failed and a retry does not create a duplicate.
    """

    def __init__(self, base_url: str | None = None, token: str | None = None, project_id: str | None = None,
                 timeout: float = 15.0) -> None:
        self.base_url = (base_url or os.getenv("LABEL_STUDIO_URL", "")).rstrip("/")
        self.token = token or os.getenv("LABEL_STUDIO_TOKEN")
        self.project_id = project_id or os.getenv("LABEL_STUDIO_PROJECT_ID")
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.token and self.project_id)

    def _request(self, method: str, url: str, payload: Any | None = None) -> Any:
        data = None
        headers = {"Authorization": f"Token {self.token}"}
        if payload is not None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Label Studio {method} request failed: {exc}") from exc
        if not raw.strip():
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Label Studio {method} response is not JSON: {exc}") from exc

    def _post(self, url: str, payload: Any) -> Any:
        return self._request("POST", url, payload)

    def _get(self, url: str) -> Any:
        return self._request("GET", url)

    @staticmethod
    def _task_id(task: Any) -> str | None:
        if isinstance(task, dict):
            task_id = task.get("id") or task.get("task_id")
            if task_id is not None:
                return str(task_id)
        return None

    @staticmethod
    def _page_items(result: Any) -> list[dict[str, Any]]:
        if isinstance(result, list):
            return [item for item in result if isinstance(item, dict)]
        if isinstance(result, dict):
            for key in ("tasks", "results"):
                items = result.get(key)
                if isinstance(items, list):
                    return [item for item in items if isinstance(item, dict)]
        return []

    def _list_tasks_page(self, page: int, page_size: int) -> list[dict[str, Any]]:
        query = urllib.parse.urlencode({"page": page, "page_size": page_size})
        endpoints = (
            f"{self.base_url}/api/projects/{self.project_id}/tasks?{query}",
            f"{self.base_url}/api/tasks?{urllib.parse.urlencode({'project': self.project_id, 'page': page, 'page_size': page_size})}",
        )
        last_error: RuntimeError | None = None
        for url in endpoints:
            try:
                return self._page_items(self._get(url))
            except RuntimeError as exc:
                last_error = exc
        raise last_error or RuntimeError("Label Studio task listing failed")

    def find_task_by_feedback_id(self, feedback_id: str, page_size: int = 100, max_pages: int = 50) -> str | None:
        """Return the id of an existing project task carrying ``data.feedback_id``."""
        if not self.configured:
            raise RuntimeError("Label Studio is not configured")
        if not feedback_id:
            return None
        for page in range(1, max_pages + 1):
            tasks = self._list_tasks_page(page, page_size)
            for task in tasks:
                data = task.get("data") or {}
                if str(data.get("feedback_id", "")) == feedback_id:
                    task_id = self._task_id(task)
                    if task_id:
                        return task_id
            if len(tasks) < page_size:
                break
        return None

    @classmethod
    def _import_task_id(cls, result: Any) -> str | None:
        """Extract the unique task id from an import response.

        Label Studio 1.22 with ``return_task_ids=true`` returns
        ``{"task_count": 1, "task_ids": [123], ...}``; older versions return a list of
        tasks. Returns ``None`` when the response has no id, raises when counts disagree.
        """
        if isinstance(result, list):
            if len(result) == 1:
                return cls._task_id(result[0])
            if not result:
                raise RuntimeError("Label Studio import created no task (empty response list)")
            raise RuntimeError(f"Label Studio import returned {len(result)} list items, expected 1")
        if isinstance(result, dict):
            task_count = result.get("task_count")
            task_ids = result.get("task_ids")
            if task_count is not None and int(task_count) != 1:
                raise RuntimeError(f"Label Studio import created task_count={task_count}, expected 1")
            if isinstance(task_ids, list):
                if len(task_ids) == 1 and task_ids[0] is not None:
                    return str(task_ids[0])
                if len(task_ids) > 1:
                    raise RuntimeError(f"Label Studio import returned {len(task_ids)} task_ids, expected 1")
                if task_count is None:
                    raise RuntimeError("Label Studio import created no task (empty task_ids)")
                return None
            legacy_id = cls._task_id(result)
            if legacy_id:
                return legacy_id
        return None

    def create_task(self, payload: dict[str, Any]) -> str:
        if not self.configured:
            raise RuntimeError("Label Studio is not configured")
        data = payload.get("data") if isinstance(payload, dict) else None
        feedback_id = str((data or {}).get("feedback_id") or "")
        # Idempotency guard: an earlier attempt may have created the task without returning
        # its id (lost response / client timeout), or the caller may be retrying after 503.
        if feedback_id:
            try:
                existing = self.find_task_by_feedback_id(feedback_id)
            except RuntimeError:
                existing = None  # lookup is best-effort before creation; import errors still surface
            if existing:
                return existing
        url = f"{self.base_url}/api/projects/{self.project_id}/import?return_task_ids=true"
        try:
            result = self._post(url, [payload])
        except RuntimeError:
            # Outcome unknown: the task may exist already; look it up before reporting failure.
            if feedback_id:
                try:
                    existing = self.find_task_by_feedback_id(feedback_id)
                except RuntimeError:
                    existing = None
                if existing:
                    return existing
            raise
        task_id = self._import_task_id(result)
        if task_id:
            return task_id
        # Import reported success without a usable id: reconcile via feedback_id lookup.
        if feedback_id:
            try:
                existing = self.find_task_by_feedback_id(feedback_id)
            except RuntimeError:
                existing = None
            if existing:
                return existing
        raise RuntimeError("Label Studio import response has no task id and feedback_id lookup found no task")

    def create_prediction(self, task_id: str | int, payload: dict[str, Any]) -> dict[str, Any]:
        """Attach a pre-annotation (old prediction) to an existing task."""
        if not self.configured:
            raise RuntimeError("Label Studio is not configured")
        url = f"{self.base_url}/api/predictions"
        body = {"task": int(task_id), **{k: v for k, v in payload.items() if k != "task"}}
        result = self._post(url, body)
        return result if isinstance(result, dict) else {"result": result}