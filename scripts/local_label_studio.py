"""Start local Label Studio and import the 30 blind cold-start tasks via API.

Credentials stay in ignored .env. Only public Label Studio REST endpoints are
used for project and task management; this script never writes its database.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
PROJECT_TITLE = "CORD v2 小票文本行冷启动 v000"


def local_env() -> dict[str, str]:
    if not ENV_PATH.exists():
        values = {
            "LS_USERNAME": "a@localhost",
            "LS_PASSWORD": secrets.token_urlsafe(24),
            "LS_API_TOKEN": secrets.token_hex(24),
            "LS_PORT": "8080",
        }
        ENV_PATH.write_bytes("".join(f"{k}={v}\n" for k, v in values.items()).encode())
    values = {}
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            key, value = line.split("=", 1)
            values[key] = value
    return values


def start() -> None:
    settings = local_env()
    env = os.environ.copy()
    env.update({
        "LABEL_STUDIO_USERNAME": settings["LS_USERNAME"],
        "LABEL_STUDIO_PASSWORD": settings["LS_PASSWORD"],
        "LABEL_STUDIO_USER_TOKEN": settings["LS_API_TOKEN"],
        "LABEL_STUDIO_ENABLE_LEGACY_API_TOKEN": "true",
        "LABEL_STUDIO_PORT": settings["LS_PORT"],
        "LABEL_STUDIO_BASE_DATA_DIR": str(ROOT / "label-studio-data"),
        "LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED": "true",
        "LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT": str(ROOT / "datasets" / "a_v0"),
        "LOCAL_FILES_SERVING_ENABLED": "true",
        "LOCAL_FILES_DOCUMENT_ROOT": str(ROOT / "datasets" / "a_v0"),
    })
    executable = ROOT / ".venv" / "Scripts" / "label-studio.exe"
    print(f"Starting Label Studio at http://127.0.0.1:{settings['LS_PORT']}", flush=True)
    subprocess.run([str(executable), "start", "--no-browser"], cwd=ROOT, env=env, check=True)


def api(settings: dict, method: str, path: str, payload: object | None = None) -> object:
    base = f"http://127.0.0.1:{settings['LS_PORT']}"
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Token {settings['LS_API_TOKEN']}",
            "Content-Type": "application/json",
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:1000]
        raise RuntimeError(f"Label Studio API {method} {path}: HTTP {exc.code}: {body}") from exc


def paged(settings: dict, path: str) -> list[dict]:
    results = []
    next_path = path
    while next_path:
        response = api(settings, "GET", next_path)
        if isinstance(response, list):
            results.extend(response)
            break
        results.extend(response.get("results", response.get("tasks", [])))
        next_url = response.get("next")
        next_path = urllib.parse.urlparse(next_url).path + "?" + urllib.parse.urlparse(next_url).query if next_url else ""
    return results


def import_tasks() -> None:
    settings = local_env()
    projects = paged(settings, "/api/projects/?page_size=100")
    matches = [project for project in projects if project.get("title") == PROJECT_TITLE]
    if len(matches) > 1:
        raise RuntimeError("Multiple projects share the expected title")
    if matches:
        project_id = matches[0]["id"]
    else:
        config = (ROOT / "label_studio" / "config.xml").read_text(encoding="utf-8")
        project = api(settings, "POST", "/api/projects/", {
            "title": PROJECT_TITLE,
            "description": "A 组冷启动：仅从原图标注，人工复核后导出。",
            "label_config": config,
        })
        project_id = project["id"]
    storages = api(settings, "GET", f"/api/storages/localfiles/?project={project_id}")
    if not any(storage.get("project") == project_id for storage in storages):
        api(settings, "POST", "/api/storages/localfiles/", {
            "project": project_id,
            "title": "cold-start-images",
            "path": str(ROOT / "datasets" / "a_v0" / "a_cold_start_source_v000" / "images"),
            "synchronizable": False,
        })
    tasks_path = ROOT / "datasets" / "a_v0" / "label_studio" / "tasks_v000.json"
    desired = json.loads(tasks_path.read_text(encoding="utf-8"))
    existing = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    by_id = {task.get("data", {}).get("sample_id"): task["id"] for task in existing}
    missing = [task for task in desired if task["data"]["sample_id"] not in by_id]
    import_response = None
    if missing:
        import_response = api(
            settings, "POST", f"/api/projects/{project_id}/import?return_task_ids=true", missing
        )
    all_tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    mapping = {task.get("data", {}).get("sample_id"): task["id"] for task in all_tasks}
    if len(mapping) != 30 or set(mapping) != {task["data"]["sample_id"] for task in desired}:
        raise RuntimeError(f"Expected 30 unique tasks, found {len(mapping)}")
    evidence = {
        "project_id": project_id,
        "project_title": PROJECT_TITLE,
        "project_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data",
        "task_count": len(mapping),
        "newly_imported": len(missing),
        "task_ids": mapping,
        "import_response": import_response,
    }
    evidence_path = ROOT / "datasets" / "a_v0" / "label_studio" / "api_import_evidence.json"
    evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({key: evidence[key] for key in ("project_id", "task_count", "newly_imported", "project_url")}, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["start", "import"])
    args = parser.parse_args()
    if args.command == "start":
        start()
    else:
        import_tasks()
