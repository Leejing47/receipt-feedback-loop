from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class LabelStudioClient:
    """Minimal client for Label Studio's public REST API.

    The service only talks to Label Studio through HTTP (task import and prediction upload);
    it never touches Label Studio's database. It stays disabled until endpoint/token/project
    are configured, and callers translate ``RuntimeError`` into a retry state.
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

    def _post(self, url: str, payload: Any) -> Any:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Token {self.token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Label Studio request failed: {exc}") from exc

    def create_task(self, payload: dict[str, Any]) -> str:
        if not self.configured:
            raise RuntimeError("Label Studio is not configured")
        url = f"{self.base_url}/api/projects/{self.project_id}/import"
        result = self._post(url, [payload])
        task = result[0] if isinstance(result, list) else result
        task_id = task.get("id") or task.get("task_id") if isinstance(task, dict) else None
        if not task_id:
            raise RuntimeError("Label Studio response has no task id")
        return str(task_id)

    def create_prediction(self, task_id: str | int, payload: dict[str, Any]) -> dict[str, Any]:
        """Attach a pre-annotation (old prediction) to an existing task."""
        if not self.configured:
            raise RuntimeError("Label Studio is not configured")
        url = f"{self.base_url}/api/predictions"
        body = {"task": int(task_id), **{k: v for k, v in payload.items() if k != "task"}}
        result = self._post(url, body)
        return result if isinstance(result, dict) else {"result": result}