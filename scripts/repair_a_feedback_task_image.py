"""Serve one project-4 feedback image from A's verified local pool via public API.

The original C image URL is retained as source_image_url. This only changes the
image delivery path for the labeling UI; the task, prediction and image bytes
remain the same. Run after the candidate pool and hash have been verified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from local_label_studio import ROOT, api, local_env


POOL_MANIFEST = ROOT / "data" / "handoffs" / "a_to_c_pool_v1" / "pool_images.jsonl"
IMAGES = ROOT / "datasets" / "a_v0" / "candidate_images_v001" / "images"
PROJECT_ID = 4


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("task_id", type=int)
    args = parser.parse_args()
    settings = local_env()
    task = api(settings, "GET", f"/api/tasks/{args.task_id}/")
    if task.get("project") != PROJECT_ID:
        raise ValueError("Only feedback project 4 is supported")
    data = dict(task.get("data") or {})
    sample_id = data.get("sample_id")
    if not sample_id or not data.get("feedback_id"):
        raise ValueError("Task lacks the expected feedback identity")
    pool = {row["sample_id"]: row for line in POOL_MANIFEST.read_text(encoding="utf-8").splitlines()
            if line.strip() for row in [json.loads(line)]}
    if sample_id not in pool or pool[sample_id]["image_sha256"] != data.get("image_sha256"):
        raise ValueError("Feedback identity or image hash differs from the frozen pool")
    image = IMAGES / f"{sample_id}.png"
    if not image.is_file() or digest(image) != data["image_sha256"]:
        raise ValueError("A local original image is missing or differs in bytes")

    storages = api(settings, "GET", f"/api/storages/localfiles/?project={PROJECT_ID}")
    image_root = str(IMAGES.resolve())
    if not any(item.get("path") == image_root for item in storages):
        api(settings, "POST", "/api/storages/localfiles/", {
            "project": PROJECT_ID,
            "title": "feedback-candidate-pool-images",
            "path": image_root,
            "synchronizable": False,
        })

    local_url = f"/data/local-files/?d=candidate_images_v001/images/{sample_id}.png"
    if data["image"] != local_url:
        data.setdefault("source_image_url", data["image"])
        data["image"] = local_url
        api(settings, "PATCH", f"/api/tasks/{args.task_id}/", {"data": data})
    checked = api(settings, "GET", f"/api/tasks/{args.task_id}/")
    result = {
        "task_id": args.task_id,
        "project_id": PROJECT_ID,
        "sample_id": sample_id,
        "image_sha256": data["image_sha256"],
        "image": checked["data"]["image"],
        "source_image_url_retained": bool(checked["data"].get("source_image_url")),
        "prediction_count": len(checked.get("predictions") or []),
        "annotation_count": len(checked.get("annotations") or []),
    }
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
