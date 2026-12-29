"""Prepare A's local FB1 (local-gpu-v1) review workspace in Label Studio project 4.

Verifies B's frozen handoff archive, the applied project-4 import audit, and the
20 live project-4 tasks; writes the private review plan, original-image previews,
the blank blind amount sheet and the forward-looking timing template.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from local_label_studio import ROOT, api, local_env, paged

RECEIVED = ROOT / "data/handoffs/received_from_B/FB1_local_gpu_v1_20261227"
EXTRACTED = RECEIVED / "extracted"
IMPORT_AUDIT = ROOT / "data/audits/a_fb1_import_apply_v1.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
PLAN = ROOT / "data/handoffs/a_fb1_review_plan.json"
PREVIEWS = ROOT / "data/handoffs/a_fb1_previews"
BLIND = ROOT / "data/audits/a_fb1_amount_review_blind_v1.csv"
TIMING = ROOT / "data/handoffs/a_fb1_timing_log_v1.csv"
SETUP = ROOT / "docs/evidence/A_fb1_setup_summary_v1.json"
PROJECT_ID = 4
FB1_SHA256 = "5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05"
EVENTS_SHA256 = "a571b8bd373aa86a4e6d21e35bf6213bbf5aee546b8e579b5557fd26a81fae6e"
PRED_SHA256 = "d38bf7033617d035a484d85f51ef76e92a96ec27237566ec3b75a8501317eacf"
MAP_SHA256 = "5471fa3afd15639532e3ad730d9d705830be1bbe43a661dd1d554c522ea90456"
PROTOCOL_SHA256 = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
BUNDLE_SHA256 = "ee521eae6f80d47d988beddd42878bbc6c6bb4d9a815fa2da584d897ef6ee71c"
REUSED = {
    "cord_train_0012": ("ds-rd1-v1", "RD1"),
    "cord_train_0070": ("ds-rd1-v1", "RD1"),
    "cord_train_0080": ("ds-rd1-v1", "RD1"),
    "cord_train_0244": ("ds-rd1-v1", "RD1"),
    "cord_train_0030": ("ds-rd2-v1", "RD2"),
    "cord_train_0183": ("ds-rd2-v1", "RD2"),
    "cord_train_0195": ("ds-rd2-v1", "RD2"),
    "cord_train_0015": ("ds-rd2-v1", "RD2"),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    for path in (PLAN, PREVIEWS, BLIND, TIMING, SETUP):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing FB1 artifact: {path}")
    # 1. Verify the received archive against SHA256SUMS.txt.
    sums = {}
    for line in (EXTRACTED / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            sums[name.strip()] = digest
    for name, digest in sums.items():
        if sha256(EXTRACTED / name) != digest:
            raise ValueError(f"Handoff file hash mismatch: {name}")
    for name, digest in (("FB1.json", FB1_SHA256), ("R0_official_events.jsonl", EVENTS_SHA256),
                         ("R0_official_predictions.jsonl", PRED_SHA256),
                         ("R0_image_digest_map.jsonl", MAP_SHA256)):
        if sums.get(name) != digest:
            raise ValueError(f"Unexpected frozen hash for {name}")
    selection = json.loads((EXTRACTED / "FB1.json").read_text(encoding="utf-8"))
    selected = list(selection["selected_ids"])
    if (selection["branch"], selection["round"], selection["protocol_sha256"]) != (
            "FB", 1, PROTOCOL_SHA256) or len(selected) != 20 or len(set(selected)) != 20:
        raise ValueError("FB1 selection identity mismatch")
    events = [json.loads(line) for line in (EXTRACTED / "R0_official_events.jsonl").read_text(encoding="utf-8").splitlines()]
    by_sid = {ev["sample_id"]: ev for ev in events}
    if set(by_sid) != set(selected):
        raise ValueError("Events differ from FB1 selection")
    predictions = {row["sample_id"]: row for row in (
        json.loads(line) for line in (EXTRACTED / "R0_official_predictions.jsonl").read_text(encoding="utf-8").splitlines())}
    digest_map = {row["sample_id"]: row for row in (
        json.loads(line) for line in (EXTRACTED / "R0_image_digest_map.jsonl").read_text(encoding="utf-8").splitlines())}
    if set(predictions) != set(selected) or set(digest_map) != set(selected):
        raise ValueError("Predictions/image map differ from FB1 selection")

    # 2. Import audit and live project 4 identity.
    audit = json.loads(IMPORT_AUDIT.read_text(encoding="utf-8"))
    if (not audit["validation"]["passed"] or not audit["apply"]["performed"]
            or len(audit["apply"]["tasks"]) != 20):
        raise ValueError("FB1 import audit is incomplete")
    task_by_sid = {row["sample_id"]: row for row in audit["apply"]["tasks"]}
    if set(task_by_sid) != set(selected):
        raise ValueError("Import audit tasks differ from FB1 selection")
    settings = local_env()
    live = {}
    for sid in selected:
        info = task_by_sid[sid]
        task = api(settings, "GET", f"/api/tasks/{info['task_id']}/")
        data = task["data"]
        if (task["id"] != info["task_id"] or data.get("sample_id") != sid
                or data.get("feedback_id") != by_sid[sid]["feedback_id"]
                or data.get("prediction_id") != by_sid[sid]["prediction_id"]
                or data.get("error_type") != by_sid[sid]["error_type"]
                or data.get("corrected_text") != by_sid[sid]["corrected_text"]):
            raise ValueError(f"Live task identity differs for {sid}")
        if [a for a in task.get("annotations", []) if not a.get("was_cancelled")]:
            raise ValueError(f"Task already annotated: {sid}")
        if len(task.get("predictions") or []) != 1:
            raise ValueError(f"Task should have exactly one R0 prediction: {sid}")
        if sha256(IMAGES / f"{sid}.png") != by_sid[sid]["image_sha256"]:
            raise ValueError(f"Pool image hash mismatch: {sid}")
        live[sid] = task

    # 3. Preview JPEGs, review plan, blind amount sheet, blank timing template.
    PREVIEWS.mkdir(parents=True, exist_ok=False)
    tasks = []
    for rank, sid in enumerate(selected, 1):
        ev = by_sid[sid]
        with Image.open(IMAGES / f"{sid}.png") as image:
            width, height = image.size
            image.convert("RGB").save(PREVIEWS / f"{sid}.jpg", quality=92)
        if (digest_map[sid]["width"], digest_map[sid]["height"]) != (width, height):
            raise ValueError(f"Image size differs from B map: {sid}")
        origin = "new"
        prior_snapshot = None
        prior_branch = None
        if sid in REUSED:
            prior_snapshot, prior_branch = REUSED[sid]
            origin = "reused"
            ann = json.loads((ROOT / "data/snapshots" / prior_snapshot / "annotations" / f"{sid}.json").read_text(encoding="utf-8"))
            prior_annotation = {
                "snapshot": prior_snapshot, "branch": prior_branch,
                "annotation_sha256": sha256(ROOT / "data/snapshots" / prior_snapshot / "annotations" / f"{sid}.json"),
                "total_amount": ann["total_amount"], "boxes": len(ann["lines"]),
            }
        else:
            prior_annotation = None
        tasks.append({
            "rank": rank, "sample_id": sid, "task_id": task_by_sid[sid]["task_id"],
            "task_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{PROJECT_ID}/data?task={task_by_sid[sid]['task_id']}",
            "feedback_id": ev["feedback_id"], "prediction_id": ev["prediction_id"],
            "idempotency_key": ev["idempotency_key"], "error_type": ev["error_type"],
            "corrected_text": ev["corrected_text"], "image_sha256": ev["image_sha256"],
            "width": width, "height": height, "origin": origin,
            "prior_annotation": prior_annotation,
        })
    plan = {
        "kind": "a_fb1_review_plan_v1", "created_at": datetime.now(timezone.utc).isoformat(),
        "project_id": PROJECT_ID, "project_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{PROJECT_ID}/data",
        "runtime": "local-gpu-v1", "model_version": "R0",
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": FB1_SHA256,
        "source_files": {"events_sha256": EVENTS_SHA256, "predictions_sha256": PRED_SHA256,
                         "image_map_sha256": MAP_SHA256},
        "archive": "data/handoffs/received_from_B/FB1_local_gpu_v1_20261227/",
        "parent_intended": "ds-r0-v1",
        "task_count": len(tasks), "tasks": tasks,
    }
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with BLIND.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "split", "task_url", "preview",
                         "visual_total_amount", "reviewer", "reviewed_at", "review_note"])
        for item in tasks:
            writer.writerow([item["sample_id"], "train_new", item["task_url"],
                             f"a_fb1_previews/{item['sample_id']}.jpg", "", "", "", ""])
    with TIMING.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "task_id", "branch_round", "operator_code", "start_time",
                         "end_time", "pause_start_time", "pause_end_time", "effective_manual_seconds",
                         "model_wait_seconds", "load_idle_seconds", "notes"])
        for item in tasks:
            writer.writerow([item["sample_id"], item["task_id"], "FB1", "A", "", "", "", "", "", "", "", ""])

    summary = {
        "kind": "a_fb1_setup_summary_v1",
        "created_at": plan["created_at"],
        "project_id": PROJECT_ID,
        "project_title": "CORD v2 反馈回流复核 v1",
        "project_url": plan["project_url"],
        "runtime": "local-gpu-v1",
        "protocol_sha256": PROTOCOL_SHA256,
        "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": FB1_SHA256,
        "task_count": len(tasks),
        "project4_total_tasks": len(paged(settings, f"/api/tasks/?project={PROJECT_ID}&page_size=100")),
        "error_type_counts": {kind: sum(1 for t in tasks if t["error_type"] == kind)
                              for kind in ("total_amount", "wrong_text")},
        "new_samples": [t["sample_id"] for t in tasks if t["origin"] == "new"],
        "reused_samples": {t["sample_id"]: t["prior_annotation"]["snapshot"]
                           for t in tasks if t["origin"] == "reused"},
        "note": "B 冻结 FB1 20 图已以 20 条新任务(234-253)幂等导入项目 4 并附 R0 预测；8 张与 RD1/RD2 重叠可复用既有标注但必须复核反馈位置，12 张新图需完整 text_line-v1 复核；金额与人工确认尚未开始。",
    }
    SETUP.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
