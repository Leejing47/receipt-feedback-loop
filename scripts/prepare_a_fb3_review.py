"""Prepare A's FB3 review workspace in a new Label Studio project.

Verifies B's frozen FB3 selection and handoff package, the C raw events/predictions
and FB2-parent pool identities, imports exactly the 20 frozen images into an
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

RECEIVED = ROOT / "data/handoffs/received_from_B/FB3_20261228"
EXTRACTED = RECEIVED / "package"
ARCHIVE = RECEIVED / "FB3-local-gpu-v1-for-A.zip"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
PARENT_MANIFEST = ROOT / "data/snapshots/ds-fb2-v1/samples.jsonl"
TITLE = "CORD v2 FB3 反馈回流复核 v1"
PLAN = ROOT / "data/handoffs/a_fb3_review_plan.json"
PREVIEWS = ROOT / "data/handoffs/a_fb3_previews"
BLIND = ROOT / "data/audits/a_fb3_amount_review_blind_v1.csv"
TIMING = ROOT / "data/handoffs/a_fb3_timing_log_v1.csv"
SETUP = ROOT / "docs/evidence/A_fb3_setup_summary_v1.json"

PROTOCOL_SHA256 = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
FB1_SHA256 = "5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05"
FB2_SHA256 = "7fc6c0b7c19f035cc4870a2a80429ae63c2e6f855ae72b93007537db8c61beeb"
FB3_SHA256 = "0d0f857359a8e7f85d6b006b56385cabf0c6fa89cce194c125cd7ced6ff4231f"
ARCHIVE_BYTES = 73925
ARCHIVE_SHA256 = "75dae467ab105cd677edf0720c1547e81d2ed310724098d50bcdb49680dd3f5d"
EVENTS_SHA256 = "d927aab7381349cfd31a532172357e6064ce099affab4c601de1ec47bdb439c0"
BUNDLE_SHA256 = "9dcd08dc1975231dbc9f998aac081cc35dcfd620e0f2c6bd77e68283fae7ede3"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    for path in (PLAN, PREVIEWS, BLIND, TIMING, SETUP):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing FB3 artifact: {path}")

    # 1. Verify B's downloaded archive and extracted internal checksums.
    if ARCHIVE.stat().st_size != ARCHIVE_BYTES or sha256(ARCHIVE) != ARCHIVE_SHA256:
        raise ValueError("B FB3 handoff archive bytes/SHA256 mismatch")
    sums = {}
    for line in (EXTRACTED / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split(None, 1)
            sums[name.strip()] = digest
    for name, digest in sums.items():
        if sha256(EXTRACTED / name) != digest:
            raise ValueError(f"Handoff internal file mismatch: {name}")
    if sha256(EXTRACTED / "FB3.json") != FB3_SHA256:
        raise ValueError("FB3.json hash mismatch")
    fb3 = json.loads((EXTRACTED / "FB3.json").read_text(encoding="utf-8"))
    selected = list(fb3["selected_ids"])
    if (fb3["branch"], fb3["round"], fb3["protocol_sha256"]) != ("FB", 3, PROTOCOL_SHA256):
        raise ValueError("FB3 selection branch/round/protocol mismatch")
    if fb3.get("model_version") != "FB2":
        raise ValueError("FB3 selection model_version is not FB2")
    if len(selected) != 20 or len(set(selected)) != 20:
        raise ValueError("FB3 must select exactly 20 unique images")
    history = set(fb3.get("previous_selection_sha256") or [])
    if not ({FB1_SHA256, FB2_SHA256} <= history):
        raise ValueError("FB3 frozen file does not bind FB1/FB2 history")
    if fb3.get("feedback_sha256") != EVENTS_SHA256:
        raise ValueError("FB3 frozen file does not bind C raw events")

    # 2. Verify C raw delivery and event/prediction/image mapping.
    events = [json.loads(line) for line in (EXTRACTED / "C-delivery/FB2_official_events.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    predictions = [json.loads(line) for line in (EXTRACTED / "C-delivery/FB2_official_predictions.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    digest_map = {row["sample_id"]: row for row in (json.loads(line) for line in (EXTRACTED / "C-delivery/FB2_image_digest_map.jsonl").read_text(encoding="utf-8").splitlines() if line.strip())}
    if len(events) != 20 or len(predictions) != 20 or len(digest_map) < 20:
        raise ValueError("Unexpected C delivery counts")
    if set(selected) != {ev["sample_id"] for ev in events}:
        raise ValueError("C events differ from FB3 frozen selection")
    if set(selected) != {row["sample_id"] for row in predictions}:
        raise ValueError("C predictions differ from FB3 frozen selection")
    if any(ev.get("model_version") != "FB2" for ev in events):
        raise ValueError("C event model_version is not FB2")
    if any(ev.get("bundle_sha256") != BUNDLE_SHA256 for ev in events):
        raise ValueError("C event bundle differs from FB2 bundle")
    if any(ev.get("protocol_sha256") != PROTOCOL_SHA256 for ev in events):
        raise ValueError("C event protocol differs")
    if any(row.get("model_version") != "FB2" or row.get("bundle_sha256") != BUNDLE_SHA256 for row in predictions):
        raise ValueError("C prediction model/bundle differs from FB2")
    if sha256(EXTRACTED / "C-delivery/FB2_official_events.jsonl") != EVENTS_SHA256:
        raise ValueError("C raw events SHA256 mismatch")

    # 3. Verify parent ds-fb2-v1 pool identity: all 20 must be truthless pool images.
    parent_rows = {}
    for line in PARENT_MANIFEST.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            parent_rows[row["sample_id"]] = row
    for sid in selected:
        row = parent_rows.get(sid)
        if row is None or row["usage"] != "pool" or row.get("annotation_path") is not None:
            raise ValueError(f"Not a truthless FB2 parent pool image: {sid}")
        if sha256(IMAGES / f"{sid}.png") != row["image_sha256"]:
            raise ValueError(f"Image hash differs from FB2 parent pool: {sid}")
        if digest_map[sid]["image_sha256"] != row["image_sha256"]:
            raise ValueError(f"C image map differs from FB2 parent: {sid}")

    # 4. Create or reuse the dedicated FB3 Label Studio project.
    settings = local_env()
    matches = [p for p in paged(settings, "/api/projects/?page_size=100") if p.get("title") == TITLE]
    if len(matches) > 1:
        raise ValueError("Duplicate FB3 project title")
    project_id = matches[0]["id"] if matches else api(settings, "POST", "/api/projects/", {
        "title": TITLE,
        "description": "仅 FB3 冻结 20 图；逐框复核 text_line、可读性与金额；12 张复用并复查 RD 已复核标注，8 张新图需完整复核。",
        "label_config": (ROOT / "label_studio/review_config.xml").read_text(encoding="utf-8"),
    })["id"]
    storages = api(settings, "GET", f"/api/storages/localfiles/?project={project_id}")
    if not any(s.get("path") == str(IMAGES.resolve()) for s in storages):
        api(settings, "POST", "/api/storages/localfiles/", {
            "project": project_id, "title": "fb3-candidate-images",
            "path": str(IMAGES.resolve()), "synchronizable": False,
        })
    existing = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    known = {task["data"].get("sample_id"): task for task in existing}
    if len(known) != len(existing) or set(known) - set(selected):
        raise ValueError("FB3 project has duplicate/unexpected tasks")
    ev_by_sid = {ev["sample_id"]: ev for ev in events}
    missing = []
    for sid in selected:
        if sid in known:
            continue
        ev = ev_by_sid[sid]
        missing.append({"data": {
            "image": f"/data/local-files/?d=candidate_images_v001/images/{sid}.png",
            "sample_id": sid, "selection_branch": "FB", "selection_round": 3,
            "feedback_id": ev["feedback_id"], "prediction_id": ev["prediction_id"],
            "error_type": ev["error_type"], "corrected_text": ev["corrected_text"],
        }})
    if missing:
        api(settings, "POST", f"/api/projects/{project_id}/import?return_task_ids=true", missing)
    current = paged(settings, f"/api/tasks/?project={project_id}&page_size=100")
    by_id = {task["data"].get("sample_id"): task for task in current}
    if len(current) != 20 or set(by_id) != set(selected):
        raise ValueError("FB3 project does not contain exactly the frozen 20 tasks")
    for sid in selected:
        task = by_id[sid]
        if task.get("total_annotations", 0):
            raise ValueError(f"FB3 task already has human annotation: {sid}")
        data = task["data"]
        ev = ev_by_sid[sid]
        if (data.get("feedback_id") != ev["feedback_id"] or data.get("prediction_id") != ev["prediction_id"]
                or data.get("error_type") != ev["error_type"]
                or data.get("corrected_text") != ev["corrected_text"]):
            raise ValueError(f"FB3 task metadata mismatch: {sid}")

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
        # Check previously reviewed RD snapshots for cross-branch overlap.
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
        "kind": "a_fb3_review_plan_v1", "created_at": datetime.now(timezone.utc).isoformat(),
        "project_id": project_id, "project_url": f"http://127.0.0.1:{settings['LS_PORT']}/projects/{project_id}/data",
        "runtime": "local-gpu-v1", "branch": "FB", "round": 3, "model_version": "FB2",
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": FB3_SHA256, "archive_sha256": ARCHIVE_SHA256,
        "events_sha256": EVENTS_SHA256, "fb1_history_sha256": FB1_SHA256,
        "fb2_history_sha256": FB2_SHA256,
        "archive": "data/handoffs/received_from_B/FB3_20261228/",
        "parent_intended": "ds-fb2-v1", "task_count": len(tasks), "tasks": tasks,
    }
    PLAN.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with BLIND.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "split", "task_url", "preview", "visual_total_amount",
                         "reviewer", "reviewed_at", "review_note"])
        for item in tasks:
            writer.writerow([item["sample_id"], "train_new", item["task_url"],
                             f"a_fb3_previews/{item['sample_id']}.jpg", "", "", "", ""])
    with TIMING.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "task_id", "branch_round", "operator_code", "start_time",
                         "end_time", "pause_start_time", "pause_end_time", "effective_manual_seconds",
                         "model_wait_seconds", "load_idle_seconds", "notes"])
        for item in tasks:
            writer.writerow([item["sample_id"], item["task_id"], "FB3", "A", "", "", "", "", "", "", "", ""])

    summary = {
        "kind": "a_fb3_setup_summary_v1", "created_at": plan["created_at"],
        "project_id": project_id, "project_title": TITLE, "project_url": plan["project_url"],
        "runtime": "local-gpu-v1", "branch": "FB", "round": 3, "model_version": "FB2",
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": FB3_SHA256, "archive_sha256": ARCHIVE_SHA256, "events_sha256": EVENTS_SHA256,
        "task_count": len(tasks),
        "parent_snapshot": "ds-fb2-v1",
        "error_type_counts": {kind: sum(1 for t in tasks if t["error_type"] == kind)
                              for kind in sorted({t["error_type"] for t in tasks})},
        "new_samples": [t["sample_id"] for t in tasks if t["origin"] == "new"],
        "reused_samples": {t["sample_id"]: t["prior_annotation"]["snapshot"] for t in tasks if t["origin"] == "reused"},
        "note": "B 冻结 FB3 20 图已导入独立项目；12 张可复用并复查既有 RD 已复核标注，8 张新图需完整复核；金额与人工确认尚未开始，项目 0 条人工标注。",
    }
    SETUP.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
