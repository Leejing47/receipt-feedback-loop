"""Create a second Label Studio project for v1 legibility review via public API."""

from __future__ import annotations

import copy
import json

from local_label_studio import ROOT, api, local_env, paged


TITLE = "CORD v2 可读性复核 v1"
SOURCE_EXPORT = ROOT / "datasets" / "a_v0" / "label_studio" / "reviewed_export_v000.json"
OUT = ROOT / "datasets" / "a_v0" / "label_studio" / "review_v1_project.json"


def main() -> None:
    settings = local_env()
    source_tasks = json.loads(SOURCE_EXPORT.read_text(encoding="utf-8"))
    if len(source_tasks) != 30:
        raise RuntimeError("Expected 30 submitted source annotations")
    projects = paged(settings, "/api/projects/?page_size=100")
    matches = [project for project in projects if project.get("title") == TITLE]
    if len(matches) > 1:
        raise RuntimeError("Duplicate review project titles")
    if matches:
        project_id = matches[0]["id"]
    else:
        config = (ROOT / "label_studio" / "review_config.xml").read_text(encoding="utf-8")
        project_id = api(settings, "POST", "/api/projects/", {
            "title": TITLE,
            "description": "A 组第二次复核：不可读真实文字行保框；金额单独核对。",
            "label_config": config,
        })["id"]
    tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    by_sample = {task["data"]["sample_id"]: task for task in tasks}
    missing = [{"data": source["data"]} for source in source_tasks
               if source["data"]["sample_id"] not in by_sample]
    if missing:
        api(settings, "POST", f"/api/projects/{project_id}/import?return_task_ids=true", missing)
    tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    by_sample = {task["data"]["sample_id"]: task for task in tasks}
    if len(by_sample) != 30:
        raise RuntimeError("Expected 30 review tasks")
    predictions = []
    for source in source_tasks:
        sample_id = source["data"]["sample_id"]
        target = api(settings, "GET", f"/api/tasks/{by_sample[sample_id]['id']}/")
        if target.get("total_predictions", 0):
            continue
        annotation = [a for a in source["annotations"] if not a.get("was_cancelled")]
        if len(annotation) != 1:
            raise ValueError(f"Expected one old annotation for {sample_id}")
        result = copy.deepcopy(annotation[0]["result"])
        rectangles = [r for r in result if r.get("type") == "rectanglelabels" and r.get("from_name") == "label"]
        if not rectangles:
            raise ValueError(f"Missing old boxes for {sample_id}")
        for rectangle in rectangles:
            result.append({"id": rectangle["id"], "from_name": "legibility", "to_name": "image",
                           "type": "choices", "value": {"choices": ["可读"]}})
        predictions.append({"task": target["id"], "model_version": "human-reviewed-v000-for-v1-review",
                            "result": result})
    if predictions:
        response = api(settings, "POST", f"/api/projects/{project_id}/import/predictions", predictions)
        if response.get("created") != len(predictions):
            raise RuntimeError(f"Prediction import mismatch: {response}")
    evidence = {"project_id": project_id, "title": TITLE, "task_count": 30,
                "newly_imported_predictions": len(predictions),
                "url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data"}
    OUT.write_bytes((json.dumps(evidence, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps(evidence, ensure_ascii=False))


if __name__ == "__main__":
    main()
