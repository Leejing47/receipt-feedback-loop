"""Create isolated manual/prelabel timing tasks through Label Studio public API.

The images come from the already reviewed cold-start train set. Reference labels
are used only to balance difficulty and are never imported into either project.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from local_label_studio import ROOT, api, local_env, paged


SOURCE = ROOT / "datasets/a_v0/label_studio/reviewed_export_v000.json"
SNAPSHOT = ROOT / "data/snapshots/ds-r0-v1"
IMAGES = ROOT / "datasets/a_v0/a_cold_start_source_v000/images"
OUT = ROOT / "data/handoffs/a_annotation_timing_v1_plan.json"
TITLES = {
    "manual": "A 标注耗时对照 v1 纯人工",
    "prelabel": "A 标注耗时对照 v1 PaddleOCR 预标注",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    settings = local_env()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (SNAPSHOT / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    train = {row["sample_id"]: row for row in rows if row["usage"] == "train"}
    eligible = [task for task in source if task["data"].get("sample_id") in train]
    if len(eligible) != 24 or any(len(task.get("predictions", [])) != 1 for task in eligible):
        raise ValueError("Expected 24 train images with one pretrained prediction each")
    # Pair adjacent images by existing reference box count, then alternate
    # treatment across pairs. No image appears in both arms.
    eligible.sort(key=lambda task: (
        sum(item.get("type") == "rectanglelabels" for item in task["annotations"][0]["result"]),
        task["data"]["sample_id"],
    ))
    pairs = [(eligible[i], eligible[i + 1]) for i in range(0, 24, 4)]
    selected: dict[str, list[dict]] = {"manual": [], "prelabel": []}
    for index, pair in enumerate(pairs):
        selected["manual"].append(pair[index % 2])
        selected["prelabel"].append(pair[1 - index % 2])
    if {x["data"]["sample_id"] for group in selected.values() for x in group} - set(train):
        raise ValueError("Non-train sample selected")

    projects = paged(settings, "/api/projects/?page_size=100")
    config = (ROOT / "label_studio/review_config.xml").read_text(encoding="utf-8")
    result = {"design": "six matched cold-start train images per arm; prior annotator exposure is a limitation",
              "arms": {}}
    for mode, title in TITLES.items():
        matches = [project for project in projects if project.get("title") == title]
        if len(matches) > 1:
            raise ValueError(f"Duplicate project title: {title}")
        project_id = matches[0]["id"] if matches else api(settings, "POST", "/api/projects/", {
            "title": title, "description": "独立计时演练；与正式训练、验证、测试和回流隔离", "label_config": config,
        })["id"]
        storages = api(settings, "GET", f"/api/storages/localfiles/?project={project_id}")
        image_root = str(IMAGES.resolve())
        if not any(item.get("path") == image_root for item in storages):
            api(settings, "POST", "/api/storages/localfiles/", {
                "project": project_id, "title": "timing-cold-start-images",
                "path": image_root, "synchronizable": False,
            })
        existing = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
        known = {task["data"].get("sample_id"): task for task in existing}
        expected = {task["data"]["sample_id"] for task in selected[mode]}
        if set(known) - expected:
            raise ValueError(f"Unexpected task in {title}")
        missing = []
        for source_task in selected[mode]:
            sample_id = source_task["data"]["sample_id"]
            row = train[sample_id]
            image = IMAGES / "train" / f"{sample_id}.png"
            if digest(image) != row["image_sha256"]:
                raise ValueError(f"Image differs from frozen train snapshot: {sample_id}")
            if sample_id not in known:
                missing.append({"data": {"image": source_task["data"]["image"],
                                         "sample_id": sample_id, "timing_mode": mode}})
        if missing:
            api(settings, "POST", f"/api/projects/{project_id}/import?return_task_ids=true", missing)
        current = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
        by_id = {task["data"].get("sample_id"): task for task in current}
        if len(current) != 6 or set(by_id) != expected:
            raise ValueError(f"Task identity/count mismatch: {title}")
        predictions = []
        for source_task in selected[mode]:
            sample_id = source_task["data"]["sample_id"]
            target = api(settings, "GET", f"/api/tasks/{by_id[sample_id]['id']}/")
            if target.get("total_annotations", 0):
                raise ValueError(f"Timing task already annotated: {sample_id}")
            if mode == "prelabel" and not target.get("total_predictions", 0):
                old_id = source_task["predictions"][0]
                old = api(settings, "GET", f"/api/predictions/{old_id}/")
                predictions.append({"task": target["id"], "model_version": old["model_version"],
                                    "result": old["result"]})
            if mode == "manual" and target.get("total_predictions", 0):
                raise ValueError("Manual arm must have no prediction")
        if predictions:
            response = api(settings, "POST", f"/api/projects/{project_id}/import/predictions", predictions)
            if response.get("created") != len(predictions):
                raise ValueError(f"Prediction import mismatch: {response}")
        result["arms"][mode] = {"project_id": project_id, "task_count": 6,
                                "prediction_count": 6 if mode == "prelabel" else 0,
                                "samples": [{"sample_id": item["data"]["sample_id"],
                                             "task_id": by_id[item["data"]["sample_id"]]["id"]}
                                            for item in selected[mode]]}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
