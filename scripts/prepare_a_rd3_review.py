"""把 B 冻结的 RD3 20 张候选池原图导入独立 Label Studio 项目。

只导入图片身份，不读取任何 pool 参考真值。运行：
  .venv\\Scripts\\python scripts\\prepare_a_rd3_review.py
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

from local_label_studio import ROOT, api, local_env, paged


SELECTION = ROOT / "docs/data/RD3_selection.json"
SELECTION_SHA256 = "17a64ef3625d22fcceff64e4dfa09c93c294cbfc2f39c428bb2dcee2004ee375"
PROTOCOL_SHA256 = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
PARENT = "ds-rd2-v1"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
MANIFEST = ROOT / "data/snapshots" / PARENT / "samples.jsonl"
TITLE = "CORD v2 RD3 随机对照增量复核 v1"
OUT = ROOT / "data/handoffs/a_rd3_review_plan.json"
TIMING = ROOT / "data/handoffs/a_rd3_timing_log_v1.csv"
REUSE_FROM_FB1 = "cord_train_0037"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if sha256(SELECTION) != SELECTION_SHA256:
        raise ValueError("RD3 selection file differs from B's frozen bytes")
    selection = json.loads(SELECTION.read_text(encoding="utf-8"))
    ids = selection["selected_ids"]
    if (selection["branch"], selection["round"], selection["protocol_sha256"]) != (
        "RD", 3, PROTOCOL_SHA256
    ) or len(ids) != 20 or len(set(ids)) != 20:
        raise ValueError("RD3 branch/round/protocol/identity mismatch")
    rows = {row["sample_id"]: row for line in MANIFEST.read_text(encoding="utf-8").splitlines()
            for row in [json.loads(line)]}
    for sample_id in ids:
        row = rows.get(sample_id)
        if row is None or row["usage"] != "pool" or row.get("annotation_path") is not None:
            raise ValueError(f"Not a truthless RD2 parent pool image: {sample_id}")
        if sha256(IMAGES / f"{sample_id}.png") != row["image_sha256"]:
            raise ValueError(f"Image differs from frozen RD2 parent: {sample_id}")

    settings = local_env()
    matches = [p for p in paged(settings, "/api/projects/?page_size=100") if p.get("title") == TITLE]
    if len(matches) > 1:
        raise ValueError("Duplicate RD3 project title")
    project_id = matches[0]["id"] if matches else api(settings, "POST", "/api/projects/", {
        "title": TITLE,
        "description": "仅 RD3 冻结 20 图；人工逐框复核；不得使用原始 pool 真值。0037 复用 FB1 已确认标注并复查。",
        "label_config": (ROOT / "label_studio/review_config.xml").read_text(encoding="utf-8"),
    })["id"]
    storages = api(settings, "GET", f"/api/storages/localfiles/?project={project_id}")
    if not any(s.get("path") == str(IMAGES.resolve()) for s in storages):
        api(settings, "POST", "/api/storages/localfiles/", {
            "project": project_id, "title": "rd3-candidate-images",
            "path": str(IMAGES.resolve()), "synchronizable": False,
        })
    existing = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    known = {task["data"].get("sample_id"): task for task in existing}
    if len(known) != len(existing) or set(known) - set(ids):
        raise ValueError("RD3 project has duplicate/unexpected tasks")
    missing = [{"data": {
        "image": f"/data/local-files/?d=candidate_images_v001/images/{sample_id}.png",
        "sample_id": sample_id, "selection_branch": "RD", "selection_round": 3,
    }} for sample_id in ids if sample_id not in known]
    if missing:
        api(settings, "POST", f"/api/projects/{project_id}/import?return_task_ids=true", missing)
    current = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    by_id = {task["data"].get("sample_id"): task for task in current}
    if len(current) != 20 or set(by_id) != set(ids):
        raise ValueError("RD3 project does not contain exactly the frozen 20 tasks")
    result = {
        "project_id": project_id,
        "project_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data",
        "selection_sha256": SELECTION_SHA256,
        "protocol_sha256": PROTOCOL_SHA256,
        "parent_snapshot": PARENT,
        "reuse_from_fb1": REUSE_FROM_FB1,
        "task_count": len(current), "newly_imported": len(missing),
        "tasks": [{"sample_id": sample_id, "task_id": by_id[sample_id]["id"]} for sample_id in ids],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if not TIMING.exists():
        with TIMING.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(["sample_id", "task_id", "branch_round", "operator_code", "start_time",
                             "end_time", "pause_start_time", "pause_end_time", "effective_manual_seconds",
                             "model_wait_seconds", "load_idle_seconds", "notes"])
            for item in result["tasks"]:
                writer.writerow([item["sample_id"], item["task_id"], "RD3", "A"] + [""] * 8)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
