"""Prepare the isolated 100-image test review project through Label Studio API.

CORD valid_line is only a starting prediction. Every test image still needs
review before the locked test manifest is created. No test labels enter Git.
"""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

from local_label_studio import ROOT, api, local_env, paged


TITLE = "CORD v2 锁定测试集逐图复核 v1"
SOURCE_ROOT = ROOT.parent / "datasets" / "cord-v2" / "converted"
SOURCE_RECORDS = SOURCE_ROOT / "annotations" / "locked_test.jsonl"
TEST_ROOT = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1"
IMAGES = TEST_ROOT / "images"
EVIDENCE = TEST_ROOT / "project_import_evidence.json"
AMOUNTS = TEST_ROOT / "test_amount_review_blind_v1.csv"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prediction_result(record: dict) -> list[dict]:
    width, height = record["width"], record["height"]
    result = []
    for index, line in enumerate(record["text_lines"], start=1):
        x1, y1, x2, y2 = line["box"]
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError(f"Invalid source box: {record['image_id']} line {index}")
        region_id = f"source-{index:04d}"
        value = {"x": x1 * 100 / width, "y": y1 * 100 / height,
                 "width": (x2 - x1) * 100 / width,
                 "height": (y2 - y1) * 100 / height, "rotation": 0}
        result.extend([
            {"id": region_id, "from_name": "label", "to_name": "image",
             "type": "rectanglelabels", "value": {**value, "rectanglelabels": ["text_line"]}},
            {"id": region_id, "from_name": "transcription", "to_name": "image",
             "type": "textarea", "value": {**value, "text": [line["text"]]}},
            {"id": region_id, "from_name": "legibility", "to_name": "image",
             "type": "choices", "value": {"choices": ["可读"]}},
        ])
    return result


def main() -> None:
    records = [json.loads(line) for line in SOURCE_RECORDS.read_text(encoding="utf-8").splitlines()]
    by_id = {record["image_id"]: record for record in records}
    if len(records) != 100 or len(by_id) != 100 or not all(id.startswith("cord_test_") for id in by_id):
        raise ValueError("Expected the fixed 100 unique CORD test images")
    IMAGES.mkdir(parents=True, exist_ok=True)
    for record in records:
        source = SOURCE_ROOT / record["image"]
        target = IMAGES / f"{record['image_id']}.png"
        if digest(source) != record["image_sha256"]:
            raise ValueError(f"Source image digest changed: {record['image_id']}")
        if target.exists() and digest(target) != record["image_sha256"]:
            raise ValueError(f"Staged test image changed: {target}")
        if not target.exists():
            shutil.copy2(source, target)
    if not AMOUNTS.exists():
        with AMOUNTS.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["sample_id", "task_url", "visual_total_amount", "reviewer",
                             "reviewed_at", "review_note"])
            for image_id in sorted(by_id):
                writer.writerow([image_id, "", "", "", "", ""])
    settings = local_env()
    projects = paged(settings, "/api/projects/?page_size=100")
    matches = [project for project in projects if project.get("title") == TITLE]
    if len(matches) > 1:
        raise RuntimeError("Multiple test review projects share the title")
    if matches:
        project_id = matches[0]["id"]
    else:
        config = (ROOT / "label_studio" / "review_config.xml").read_text(encoding="utf-8")
        project_id = api(settings, "POST", "/api/projects/", {
            "title": TITLE,
            "description": "A 独立复核固定 100 张 CORD test；暂不对 B/C 开放测试图或真值。",
            "label_config": config,
        })["id"]
    # The local-files URL requires a project-scoped storage permission. Merely
    # importing tasks with such URLs is insufficient in current Label Studio.
    storages = api(settings, "GET", f"/api/storages/localfiles/?project={project_id}")
    image_root = str(IMAGES.resolve())
    if not any(storage.get("path") == image_root for storage in storages):
        api(settings, "POST", "/api/storages/localfiles/", {
            "project": project_id,
            "title": "locked-test-review-images",
            "path": image_root,
            "synchronizable": False,
        })
    tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    existing = {task["data"].get("sample_id"): task for task in tasks}
    missing = [{"data": {"image": f"/data/local-files/?d=a_locked_test_review_v1/images/{image_id}.png",
                         "sample_id": image_id, "source_split": "test"}}
               for image_id in sorted(by_id) if image_id not in existing]
    if missing:
        api(settings, "POST", f"/api/projects/{project_id}/import?return_task_ids=true", missing)
    tasks = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    task_by_id = {task["data"].get("sample_id"): task for task in tasks}
    if len(tasks) != 100 or set(task_by_id) != set(by_id):
        raise ValueError("Test review task identities differ from fixed CORD test")
    predictions = []
    for image_id in sorted(by_id):
        task_id = task_by_id[image_id]["id"]
        task = api(settings, "GET", f"/api/tasks/{task_id}/")
        if task.get("total_predictions", 0):
            continue
        predictions.append({"task": task_id, "model_version": "cord-valid-line-review-start-v1",
                            "result": prediction_result(by_id[image_id])})
    if predictions:
        response = api(settings, "POST", f"/api/projects/{project_id}/import/predictions", predictions)
        if response.get("created") != len(predictions):
            raise RuntimeError(f"Prediction import mismatch: {response}")
    with AMOUNTS.open(encoding="utf-8", newline="") as stream:
        amount_rows = list(csv.DictReader(stream))
    if len(amount_rows) != 100 or {row["sample_id"] for row in amount_rows} != set(by_id):
        raise ValueError("Amount review sheet does not cover fixed CORD test")
    for row in amount_rows:
        row["task_url"] = f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data?tab=2&task={task_by_id[row['sample_id']]['id']}"
    with AMOUNTS.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(amount_rows[0]))
        writer.writeheader()
        writer.writerows(amount_rows)
    evidence = {"project_id": project_id, "title": TITLE, "tasks": 100,
                "source_prediction_boxes": sum(len(record["text_lines"]) for record in records),
                "new_predictions": len(predictions),
                "source_records_sha256": digest(SOURCE_RECORDS),
                "url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data"}
    EVIDENCE.write_bytes((json.dumps(evidence, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(evidence, ensure_ascii=False))


if __name__ == "__main__":
    main()
