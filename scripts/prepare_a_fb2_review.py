"""Prepare A's FB2 review workspace in a new Label Studio project.

Verifies B's frozen FB2 selection and handoff package, the C raw events/predictions
and FB1 parent pool identities, imports exactly the 20 frozen images into an
independent project, and writes the private review plan, previews, blank blind
amount sheet and forward-looking timing template. No human annotation is written.
"""

from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from local_label_studio import ROOT, api, local_env, paged

RECEIVED = ROOT / "data/handoffs/received_from_B/FB2_local_gpu_v1_20261227"
EXTRACTED = RECEIVED / "extracted"
ARCHIVE = RECEIVED / "FB2-local-gpu-v1-for-A.zip"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
PARENT_MANIFEST = ROOT / "data/snapshots/ds-fb1-v1/samples.jsonl"
TITLE = "CORD v2 FB2 反馈回流复核 v1"
PLAN = ROOT / "data/handoffs/a_fb2_review_plan.json"
PREVIEWS = ROOT / "data/handoffs/a_fb2_previews"
BLIND = ROOT / "data/audits/a_fb2_amount_review_blind_v1.csv"
TIMING = ROOT / "data/handoffs/a_fb2_timing_log_v1.csv"
SETUP = ROOT / "docs/evidence/A_fb2_setup_summary_v1.json"

PROTOCOL_SHA256 = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
FB2_SHA256 = "7fc6c0b7c19f035cc4870a2a80429ae63c2e6f855ae72b93007537db8c61beeb"
ARCHIVE_BYTES = 400765
ARCHIVE_SHA256 = "35512cebd8e96fde433215da14d2562f1e3db66b7392a7f0788683d1a5ff0cff"
EVENTS_SHA256 = "cf35820a5549eba6dcd2918f23ec98d2e72e55441ca89e34c2349d8d834245a6"
FB1_SHA256 = "5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05"
BUNDLE_SHA256 = "4946de60599f309d1888d6e0e590135c5ff75592a3af91faee5d8e0cf0dc6313"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    for path in (PLAN, PREVIEWS, BLIND, TIMING, SETUP):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing FB2 artifact: {path}")

    # 1. Verify B's downloaded archive and extracted internal checksums.
    if ARCHIVE.stat().st_size != ARCHIVE_BYTES or sha256(ARCHIVE) != ARCHIVE_SHA256:
        raise ValueError("B FB2 handoff archive bytes/SHA256 mismatch")
    sums = {}
    for line in (EXTRACTED / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            sums[name.strip()] = digest
    for name, digest in sums.items():
        if sha256(EXTRACTED / name) != digest:
            raise ValueError(f"Handoff internal file mismatch: {name}")
    if sha256(EXTRACTED / "FB2.json") != FB2_SHA256:
        raise ValueError("FB2.json hash mismatch")
    fb2 = json.loads((EXTRACTED / "FB2.json").read_text(encoding="utf-8"))
    selected = list(fb2["selected_ids"])
    if (fb2["branch"], fb2["round"], fb2["protocol_sha256"]) != ("FB", 2, PROTOCOL_SHA256):
        raise ValueError("FB2 selection branch/round/protocol mismatch")
    if len(selected) != 20 or len(set(selected)) != 20:
        raise ValueError("FB2 must select exactly 20 unique images")
    if fb2.get("previous_selection_sha256") is None or FB1_SHA256 not in fb2["previous_selection_sha256"]:
        raise ValueError("FB2 frozen file does not bind FB1 history")

    # 2. Verify C raw delivery and event/prediction/image mapping.
    events = [json.loads(line) for line in (EXTRACTED / "C-delivery/FB1_official_events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    predictions = [json.loads(line) for line in (EXTRACTED / "C-delivery/FB1_official_predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    digest_map = {row["sample_id"]: row for row in (json.loads(line) for line in (EXTRACTED / "C-delivery/FB1_image_digest_map.jsonl").read_text(encoding="utf-8").splitlines() if line.strip())}
    selected_predictions = [json.loads(line) for line in (EXTRACTED / "FB2_selected_predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(events) != 20 or len(predictions) != 100 or len(selected_predictions) != 20 or len(digest_map) != 100:
        raise ValueError("Unexpected C delivery counts")
    if set(selected) != {ev["sample_id"] for ev in events}:
        raise ValueError("C events differ from FB2 frozen selection")
    if set(selected) != {row["sample_id"] for row in selected_predictions}:
        raise ValueError("Selected predictions differ from FB2 frozen selection")
    if any(ev.get("model_version") != "FB1" for ev in events):
        raise ValueError("C event model_version is not FB1")
    if any(ev.get("bundle_sha256") != BUNDLE_SHA256 for ev in events):
        raise ValueError("C event bundle differs from FB1 bundle")
    if any(ev.get("protocol_sha256") != PROTOCOL_SHA256 for ev in events):
        raise ValueError("C event protocol differs")
    if sha256(EXTRACTED / "C-delivery/FB1_official_events.jsonl") != EVENTS_SHA256:
        raise ValueError("C raw events SHA256 mismatch")

    # 3. Verify parent ds-fb1-v1 pool identity: all 20 must be truthless pool images.
    parent_rows = {}
    for line in PARENT_MANIFEST.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            parent_rows[row["sample_id"]] = row
    for sid in selected:
        row = parent_rows.get(sid)
        if row is None or row["usage"] != "pool" or row.get("annotation_path") is not None:
            raise ValueError(f"Not a truthless FB1 parent pool image: {sid}")
        if sha256(IMAGES / f"{sid}.png") != row["image_sha256"]:
            raise ValueError(f"Image hash differs from FB1 parent pool: {sid}")
        if digest_map[sid]["image_sha256"] != row["image_sha256"]:
            raise ValueError(f"C image map differs from FB1 parent: {sid}")

    # 4. Create or reuse the dedicated FB2 Label Studio project.
    settings = local_env()
    matches = [p for p in paged(settings, "/api/projects/?page_size=100") if p.get("title") == TITLE]
    if len(matches) > 1:
        raise ValueError("Duplicate FB2 project title")
    project_id = matches[0]["id"] if matches else api(settings, "POST", "/api/projects/", {
        "title": TITLE,
        "description": "仅 FB2 冻结 20 图；逐框复核 text_line、可读性与金额；9 张可复用并复查 RD2/RD3 已复核标注，11 张新图需完整复核。",
        "label_config": (ROOT / "label_studio/review_config.xml").read_text(encoding="utf-8"),
    })["id"]
    storages = api(settings, "GET", f"/api/storages/localfiles/?project={project_id}")
    if not any(s.get("path") == str(IMAGES.resolve()) for s in storages):
        api(settings, "POST", "/api/storages/localfiles/", {
            "project": project_id, "title": "fb2-candidate-images",
            "path": str(IMAGES.resolve()), "synchronizable": False,
        })
    existing = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    known = {task["data"].get("sample_id"): task for task in existing}
    if len(known) != len(existing) or set(known) - set(selected):
        raise ValueError("FB2 project has duplicate/unexpected tasks")
    ev_by_sid = {ev["sample_id"]: ev for ev in events}
    missing = []
    for sid in selected:
        if sid in known:
            continue
        ev = ev_by_sid[sid]
        missing.append({"data": {
            "image": f"/data/local-files/?d=candidate_images_v001/images/{sid}.png",
            "sample_id": sid, "selection_branch": "FB", "selection_round": 2,
            "feedback_id": ev["feedback_id"], "prediction_id": ev["prediction_id"],
            "error_type": ev["error_type"], "corrected_text": ev["corrected_text"],
        }})
    if missing:
        api(settings, "POST", f"/api/projects/{project_id}/import?return_task_ids=true", missing)
    current = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    by_id = {task["data"].get("sample_id"): task for task in current}
    if len(current) != 20 or set(by_id) != set(selected):
        raise ValueError("FB2 project does not contain exactly the frozen 20 tasks")
    for sid in selected:
        task = by_id[sid]
        if task.get("total_annotations", 0):
            raise ValueError(f"FB2 task already has human annotation: {sid}")
        data = task["data"]
        ev = ev_by_sid[sid]
        if (data.get("feedback_id") != ev["feedback_id"] or data.get("prediction_id") != ev["prediction_id"]
                or data.get("error_type") != ev["error_type"]
                or data.get("corrected_text") != ev["corrected_text"]):
            raise ValueError(f"FB2 task metadata mismatch: {sid}")

    # 5. Previews, review plan, blind amount sheet, blank timing template.
    PREVIEWS.mkdir(parents=True, exist_ok=False)
    tasks = []
    reused = {}
    for rank, sid in enumerate(selected, 1):
        ev = ev_by_sid[sid]
        with Image.open(IMAGES / f"{sid}.png") as image:
            width, height = image.size
            image.convert("RGB").save(PREVIEWS / f"{sid}.jpg", quality=92)
        origin = "new"
        prior = None
        # ds-rd3-v1 contains all RD2 train images plus its own 20; check current snapshots.
        for snap in ("ds-rd3-v1", "ds-rd2-v1", "ds-rd1-v1"):
            ann_path = ROOT / "data/snapshots" / snap / "annotations" / f"{sid}.json"
            if ann_path.exists():
                ann = json.loads(ann_path.read_text(encoding="utf-8"))
                if ann["lines"]:
                    origin = "reused"
                    reused[sid] = snap
                    prior = {
                        "snapshot": snap,
                        "annotation_sha256": sha256(ann_path),
                        "total_amount": ann.get("total_amount"),
                        "boxes": len(ann["lines"]),
                        "readable_boxes": sum(1 for line in ann["lines"] if line.get("legible")),
                        "unreadable_boxes": sum(1 for line in ann["lines"] if not line.get("legible")),
                    }
                    break
        tasks.append({
            "rank": rank, "sample_id": sid, "task_id": by_id[sid]["id"],
            "task_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data?task={by_id[sid]['id']}",
            "feedback_id": ev["feedback_id"], "prediction_id": ev["prediction_id"],
            "idempotency_key": ev.get("idempotency_key"), "error_type": ev["error_type"],
            "corrected_text": ev["corrected_text"], "image_sha256": ev["image_sha256"],
            "width": width, "height": height, "origin": origin, "prior_annotation": prior,
        })
    plan = {
        "kind": "a_fb2_review_plan_v1", "created_at": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id, "project_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data",
        "runtime": "local-gpu-v1", "branch": "FB", "round": 2, "model_version": "FB1",
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": FB2_SHA256, "archive_sha256": ARCHIVE_SHA256,
        "events_sha256": EVENTS_SHA256, "fb1_history_sha256": FB1_SHA256,
        "archive": "data/handoffs/received_from_B/FB2_local_gpu_v1_20261227/",
        "parent_intended": "ds-fb1-v1", "task_count": len(tasks), "tasks": tasks,
    }
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with BLIND.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "split", "task_url", "preview", "visual_total_amount",
                         "reviewer", "reviewed_at", "review_note"])
        for item in tasks:
            writer.writerow([item["sample_id"], "train_new", item["task_url"],
                             f"a_fb2_previews/{item['sample_id']}.jpg", "", "", "", ""])
    with TIMING.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "task_id", "branch_round", "operator_code", "start_time",
                         "end_time", "pause_start_time", "pause_end_time", "effective_manual_seconds",
                         "model_wait_seconds", "load_idle_seconds", "notes"])
        for item in tasks:
            writer.writerow([item["sample_id"], item["task_id"], "FB2", "A", "", "", "", "", "", "", "", ""])

    summary = {
        "kind": "a_fb2_setup_summary_v1", "created_at": plan["created_at"],
        "project_id": project_id, "project_title": TITLE, "project_url": plan["project_url"],
        "runtime": "local-gpu-v1", "branch": "FB", "round": 2, "model_version": "FB1",
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": FB2_SHA256, "archive_sha256": ARCHIVE_SHA256, "events_sha256": EVENTS_SHA256,
        "task_count": len(tasks),
        "parent_snapshot": "ds-fb1-v1",
        "error_type_counts": {kind: sum(1 for t in tasks if t["error_type"] == kind)
                              for kind in sorted({t["error_type"] for t in tasks})},
        "new_samples": [t["sample_id"] for t in tasks if t["origin"] == "new"],
        "reused_samples": {t["sample_id"]: t["prior_annotation"]["snapshot"] for t in tasks if t["origin"] == "reused"},
        "note": "B 冻结 FB2 20 图已导入独立项目；9 张可复用并复查既有 RD2/RD3 已复核标注，11 张新图需完整复核；金额与人工确认尚未开始，项目 0 条人工标注。",
    }
    SETUP.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
