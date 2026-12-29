"""Summarize Label Studio import state without exposing local credentials."""

from __future__ import annotations

import json
from pathlib import Path

from local_label_studio import ROOT, api, local_env, paged


def main() -> None:
    settings = local_env()
    projects = paged(settings, "/api/projects/?page_size=100")
    matches = [p for p in projects if p.get("title") == "CORD v2 小票文本行冷启动 v000"]
    if len(matches) != 1:
        raise RuntimeError("Expected one cold-start project")
    project_id = matches[0]["id"]
    tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    detailed = [api(settings, "GET", f"/api/tasks/{task['id']}/") for task in tasks]
    predictions = [p for task in detailed for p in task.get("predictions", [])]
    summary = {
        "project_id": project_id,
        "project_title": matches[0]["title"],
        "task_count": len(detailed),
        "prediction_count": len(predictions),
        "annotation_count": sum(len(task.get("annotations", [])) for task in detailed),
        "model_versions": sorted({p.get("model_version", "") for p in predictions}),
        "tasks_without_prediction": [task["data"]["sample_id"] for task in detailed
                                     if not task.get("predictions")],
    }
    target = ROOT / "docs" / "evidence" / "A_api_import_summary.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((json.dumps(summary, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
