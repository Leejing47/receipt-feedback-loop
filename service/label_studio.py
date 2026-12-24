from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


class LabelStudioClient:
    """Small public-API client. It stays disabled until C configures an endpoint/token."""

    def __init__(self, base_url: str | None = None, token: str | None = None, project_id: str | None = None) -> None:
        self.base_url = (base_url or os.getenv("LABEL_STUDIO_URL", "")).rstrip("/")
        self.token = token or os.getenv("LABEL_STUDIO_TOKEN")
        self.project_id = project_id or os.getenv("LABEL_STUDIO_PROJECT_ID")

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.token and self.project_id)

    def create_task(self, payload: dict[str, Any]) -> str:
        if not self.configured:
            raise RuntimeError("Label Studio is not configured")
        url = f"{self.base_url}/api/projects/{self.project_id}/import"
        request = urllib.request.Request(
            url,
            data=json.dumps([payload], ensure_ascii=False).encode("utf-8"),
            headers={"Authorization": f"Token {self.token}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as exc:
            raise RuntimeError(f"Label Studio request failed: {exc}") from exc
        task = result[0] if isinstance(result, list) else result
        task_id = task.get("id") or task.get("task_id")
        if not task_id:
            raise RuntimeError("Label Studio response has no task id")
        return str(task_id)
