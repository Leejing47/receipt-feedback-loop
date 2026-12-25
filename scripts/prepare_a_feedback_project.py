"""Create A's isolated feedback review project through Label Studio's API.

The project contains no tasks until C pushes real feedback. Credentials stay
in the ignored .env; the recorded handoff omits the token.
"""

from __future__ import annotations

import json

from local_label_studio import ROOT, api, local_env, paged


TITLE = "CORD v2 反馈回流复核 v1"
CONFIG = ROOT / "label_studio" / "review_config.xml"
RECORD = ROOT / "data" / "handoffs" / "a_feedback_project_v1.json"


def main() -> None:
    settings = local_env()
    config = CONFIG.read_text(encoding="utf-8")
    projects = paged(settings, "/api/projects/?page_size=100")
    matches = [project for project in projects if project.get("title") == TITLE]
    if len(matches) > 1:
        raise ValueError("More than one project has the feedback review title")
    if matches:
        project = api(settings, "GET", f"/api/projects/{matches[0]['id']}/")
        if project.get("label_config", "").strip() != config.strip():
            raise ValueError("Existing feedback project label config differs")
        created = False
    else:
        project = api(settings, "POST", "/api/projects/", {
            "title": TITLE,
            "description": "A/C 反馈回流专用；用户反馈和旧预测经 A 复核后才能导出为训练真值。",
            "label_config": config,
        })
        created = True
    project_id = project["id"]
    tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    record = {
        "project_id": project_id,
        "title": TITLE,
        "label_config_path": str(CONFIG.relative_to(ROOT)).replace("\\", "/"),
        "label_studio_url": f"http://127.0.0.1:{settings['LS_PORT']}",
        "project_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data",
        "task_count_at_check": len(tasks),
        "newly_created": created,
        "token_recorded": False,
    }
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_bytes((json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(record, ensure_ascii=False))


if __name__ == "__main__":
    main()
