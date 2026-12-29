"""Apply A's filled RD2 confirmation CSVs to Label Studio project 8 and export/audit.

Inputs are the three user-filled CSVs at workspace root (never modified).
Outputs refuse to overwrite: private final plan/export/audit, tracked evidence.
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT, api, local_env, paged

BASE = ROOT.parent
DRAFT = ROOT / "data/handoffs/a_rd2_ai_draft_plan.json"
REVIEW = ROOT / "data/handoffs/a_rd2_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
SELECTION = ROOT / "docs/data/RD2_selection_gpu_runtime.json"
AMT_CONFIRM = ROOT / "data/audits/a_rd2_amount_confirm_v1.csv"
AMT_BLIND = ROOT / "data/audits/a_rd2_amount_review_blind_v1.csv"
ARCHIVE = ROOT / "data/handoffs/received_from_user/rd2_confirm_20261227"
FINAL_PLAN = ROOT / "data/handoffs/a_rd2_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_rd2_review_export_final_v1.json"
AMT_CSV = ROOT / "data/audits/a_rd2_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_rd2_amount_apply_v1.json"
APPLY_AUDIT = ROOT / "data/audits/a_rd2_review_apply_v1.json"
SUMMARY = ROOT / "docs/evidence/A_rd2_review_export_summary_v1.json"
CONFIRM_EVIDENCE = ROOT / "docs/evidence/A_rd2_human_confirmation_v1.json"
FILES = {
    "text": BASE / "a_rd2_text_confirm_v1_filled.csv",
    "image": BASE / "a_rd2_image_check_v1_filled.csv",
    "amount": BASE / "a_rd2_amount_confirm_v1_filled.csv",
}
REVIEWER = "陈泳锟"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")

# Image-check notes, transcribed to explicit line sets (validated against notes below).
IMAGE_DELETIONS = {
    "cord_train_0373": set(),
    "cord_train_0183": {1, 2, 3, 16, 17},
    "cord_train_0706": set(range(1, 9)) | set(range(18, 23)),
    "cord_train_0030": set(range(18, 26)),
    "cord_train_0381": {1, 2, 3, 4, 5, 6, 19, 20},
    "cord_train_0374": {1, 2},
    "cord_train_0271": set(),
    "cord_train_0158": {15},
    "cord_train_0634": {1, 12},
    "cord_train_0015": {1},
    "cord_train_0195": {1, 2, 8, 10, 12, 14, 19},
    "cord_train_0320": {1},
    "cord_train_0595": set(),
    "cord_train_0589": {20, 21},
    "cord_train_0541": set(),
    "cord_train_0009": {1, 2},
    "cord_train_0557": {1, 2, 3, 4, 13, 14, 15, 16},
    "cord_train_0536": {1, 2, 3, 4, 5},
    "cord_train_0552": {1, 2},
    "cord_train_0060": {1},
}

ADDITIONS = {
    "cord_train_0183": [{
        "bbox_px": [1490, 2645, 1775, 2765], "text": "15,000", "anchor": 10,
        "where": "after", "source": "A 2026-12-27 确认补框（AskUserQuestion）；bbox 原建议来自 AI 漏框提示，已放大预览核对",
    }],
    "cord_train_0541": [{
        "bbox_px": [329, 610, 351, 651], "text": "0", "anchor": 8,
        "where": "after", "source": "整图检查备注：第八个右边有一个0漏框；按像素/放大预览核对 bbox",
    }],
    "cord_train_0557": [{
        "bbox_px": [107, 770, 124, 813], "text": "1", "anchor": 7,
        "where": "before", "source": "整图检查备注：第七个左边有一个1忘记标；按像素/放大预览核对 bbox",
    }],
    "cord_train_0536": [{
        "bbox_px": [67, 763, 85, 794], "text": "1", "anchor": 6,
        "where": "before", "source": "整图检查备注：6和8左边各有一个1忘记标；按像素/放大预览核对 bbox",
    }, {
        "bbox_px": [67, 797, 86, 829], "text": "1", "anchor": 8,
        "where": "before", "source": "整图检查备注：6和8左边各有一个1忘记标；按像素/放大预览核对 bbox",
    }],
}

TEXT_OVERRIDES = {
    ("cord_train_0374", 15): ("Total Item:", "A 2026-12-27 确认：放大原图清晰为 Total Item:，修正确认表保留的 OCR 笔误"),
    ("cord_train_0595", 32): ("Kembalian", "A 2026-12-27 确认：放大原图清晰为 Kembalian，修正确认表保留的 OCR 笔误"),
    ("cord_train_0060", 6): ("Pocky Chocolate", "A 2026-12-27 确认：放大原图清晰为 Pocky Chocolate，修正确认表保留的 OCR 笔误"),
}


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def pct_box(px: list[int], width: int, height: int) -> dict[str, float]:
    x1, y1, x2, y2 = px
    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
        raise ValueError(f"Out-of-bounds pixel box {px} for {width}x{height}")
    return {"x": x1 / width * 100, "y": y1 / height * 100,
            "width": (x2 - x1) / width * 100, "height": (y2 - y1) / height * 100}


def make_region(region_id: str, box: dict[str, float], text: str, legible: bool,
                width: int, height: int) -> list[dict]:
    value = {**box, "rotation": 0}
    return [
        {"original_width": width, "original_height": height, "image_rotation": 0,
         "value": {**value, "rectanglelabels": ["text_line"]}, "id": region_id,
         "from_name": "label", "to_name": "image", "type": "rectanglelabels"},
        {"original_width": width, "original_height": height, "image_rotation": 0,
         "value": {**value, "text": [text]}, "id": region_id,
         "from_name": "transcription", "to_name": "image", "type": "textarea"},
        {"original_width": width, "original_height": height, "image_rotation": 0,
         "value": {**value, "choices": ["可读" if legible else "不可读"]}, "id": region_id,
         "from_name": "legibility", "to_name": "image", "type": "choices"},
    ]


def normalized(lines: list[dict]) -> list[tuple]:
    return sorted((l["line_id"], tuple(l["bbox"]), l["text"], bool(l["legible"])) for l in lines)


def validate_inputs() -> dict:
    selection_bytes = SELECTION.read_bytes()
    selection = json.loads(selection_bytes)
    selected = list(selection["selected_ids"])
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    if review["selection_gpu_runtime_sha256"] != sha_bytes(selection_bytes) or len(selected) != 20:
        raise ValueError("GPU runtime selection hash/order mismatch")
    task_ids = {x["sample_id"]: x["task_id"] for x in review["tasks"]}
    draft = json.loads(DRAFT.read_text(encoding="utf-8"))["samples"]
    if [s["sample_id"] for s in draft] != selected:
        raise ValueError("Draft order differs from GPU runtime RD2 selection")
    if len(task_ids) != 20 or set(task_ids) != set(selected):
        raise ValueError("Review plan task mismatch")

    text_rows = read_csv(FILES["text"])
    image_rows = read_csv(FILES["image"])
    amount_rows = read_csv(FILES["amount"])
    if len(text_rows) != 146 or len(image_rows) != 20 or len(amount_rows) != 20:
        raise ValueError("Unexpected filled CSV row counts")
    if [r["sample_id"] for r in image_rows] != selected or [r["sample_id"] for r in amount_rows] != selected:
        raise ValueError("Image/amount filled CSV order differs from RD2 selection")
    if [int(r["rank"]) for r in text_rows] != list(range(1, 147)):
        raise ValueError("Text confirmation ranks are not 1..146")
    if any(r["reviewer"].strip() for f in ("text", "image", "amount") for r in read_csv(FILES[f])):
        raise ValueError("Expected blank reviewer columns in raw filled CSVs (recorded separately)")
    if any(not r["reviewed_at"].strip() for f in ("text", "image", "amount") for r in read_csv(FILES[f])):
        raise ValueError("Missing reviewed_at in filled CSVs")

    draft_by_sid = {s["sample_id"]: s for s in draft}
    line_map = {(s["sample_id"], l["line_no"]): l for s in draft for l in s["lines"]}
    uncertain_keys = {k for k, l in line_map.items() if l["status"] == "uncertain"}
    text_map: dict[tuple[str, int], dict] = {}
    for row in text_rows:
        key = (row["sample_id"], int(row["line_no"]))
        if key in text_map or key not in uncertain_keys:
            raise ValueError(f"Unexpected/duplicate text row {key}")
        line = line_map[key]
        if row["ocr_text"] != line["ocr_text"] or [int(x) for x in row["bbox_px"].split(",")] != line["bbox_px"]:
            raise ValueError(f"Text CSV OCR/bbox mismatch at {key}")
        decision = row["decision"].strip()
        if decision not in {"确认可读", "删除框", "标记不可读"}:
            raise ValueError(f"Bad text decision at {key}: {decision!r}")
        final = row["final_text"].strip()
        if (decision == "确认可读") != bool(final):
            raise ValueError(f"Text/legibility mismatch at {key}")
        if any(ch in final for ch in "\t\n\r"):
            raise ValueError(f"Control character in final text at {key}")
        text_map[key] = {**row, "decision": decision, "final_text": final}
    if set(text_map) != uncertain_keys:
        raise ValueError(f"Text confirmation covers {len(text_map)} of {len(uncertain_keys)} uncertain rows")

    additions_by_sid = {sid: [dict(a) for a in ADDITIONS.get(sid, [])] for sid in selected}
    image_map = {r["sample_id"]: r for r in image_rows}
    for sid in selected:
        row = image_map[sid]
        decision, note = row["decision"].strip(), row["note"].strip()
        dels = IMAGE_DELETIONS[sid]
        if decision == "通过":
            if note or dels or ADDITIONS.get(sid):
                raise ValueError(f"Pass image has edits/additions: {sid}")
        elif decision == "需修正":
            if not note:
                raise ValueError(f"Needs-fix image without note: {sid}")
        else:
            raise ValueError(f"Bad image decision for {sid}: {decision!r}")
        max_line = max(l["line_no"] for l in draft_by_sid[sid]["lines"])
        if any(n < 1 or n > max_line for n in dels):
            raise ValueError(f"Deletion line out of range for {sid}")
        for add in additions_by_sid[sid]:
            if add["anchor"] in dels or add["anchor"] not in {l["line_no"] for l in draft_by_sid[sid]["lines"]}:
                raise ValueError(f"Addition anchor is missing/deleted for {sid}")
    if set(ADDITIONS) != {"cord_train_0183", "cord_train_0541", "cord_train_0557", "cord_train_0536"}:
        raise ValueError("Unexpected addition sample set")

    confirm = {r["sample_id"]: r for r in read_csv(AMT_CONFIRM)}
    blind = {r["sample_id"]: r for r in read_csv(AMT_BLIND)}
    amount_map: dict[str, dict] = {}
    for row in amount_rows:
        sid = row["sample_id"]
        decision = row["decision"].strip()
        final = row["final_amount"].strip()
        if decision not in {"确认", "不可靠(null)"}:
            raise ValueError(f"Amount not finalised: {sid}")
        if decision == "确认" and not AMOUNT_RE.match(final):
            raise ValueError(f"Bad amount for {sid}: {final!r}")
        if decision == "不可靠(null)":
            if row["review_note"].strip() == "":
                raise ValueError(f"Null amount lacks reason: {sid}")
            final = "null"
        if sid not in confirm or sid not in blind:
            raise ValueError(f"Amount evidence missing for {sid}")
        amount_map[sid] = {
            "sample_id": sid, "visual_total_amount": final, "decision": decision,
            "reviewer": REVIEWER, "reviewed_at": row["reviewed_at"].strip(),
            "review_note": row["review_note"].strip() or confirm[sid]["ai_evidence_line"],
            "task_url": blind[sid]["task_url"], "ai_candidate_amount": confirm[sid]["ai_candidate_amount"],
            "ai_confidence": confirm[sid]["ai_confidence"],
            "raw_review_note": row["review_note"].strip(),
        }
    return {
        "selected": selected, "selection_sha256": sha_bytes(selection_bytes),
        "selection_json": selection, "review": review, "task_ids": task_ids,
        "draft_by_sid": draft_by_sid, "line_map": line_map, "text_map": text_map,
        "image_map": image_map, "additions_by_sid": additions_by_sid,
        "amount_map": amount_map, "text_rows": text_rows,
    }


def build_sample(ctx: dict, sid: str) -> dict:
    task_id = ctx["task_ids"][sid]
    draft = ctx["draft_by_sid"][sid]
    width, height = draft["width"], draft["height"]
    image_path = IMAGES / f"{sid}.png"
    with Image.open(image_path) as im:
        if im.size != (width, height):
            raise ValueError(f"Image size differs from draft for {sid}")
    deleted = IMAGE_DELETIONS[sid]
    additions = ctx["additions_by_sid"][sid]
    text_map = ctx["text_map"]
    items, dropped, added_used = [], [], set()
    lines_by_no = {l["line_no"]: l for l in draft["lines"]}

    def add_new(add: dict, index: int) -> None:
        rid = hashlib.sha256(f"{sid}|NEW{index}|{add['bbox_px']}|{add['text']}".encode()).hexdigest()[:12]
        items.append({"line_id": rid, "bbox": list(add["bbox_px"]), "text": add["text"],
                      "legible": True, "origin": "added", "new_no": index,
                      "source_note": add["source"]})

    for ln in sorted(lines_by_no):
        before = [a for a in additions if a["anchor"] == ln and a["where"] == "before"]
        after = [a for a in additions if a["anchor"] == ln and a["where"] == "after"]
        if ln not in deleted:
            for add in before:
                add_new(add, additions.index(add) + 1)
                added_used.add(additions.index(add) + 1)
            line = lines_by_no[ln]
            if line["status"] == "uncertain":
                row = text_map[(sid, ln)]
                if row["decision"] != "删除框":
                    text = row["final_text"] if row["decision"] == "确认可读" else ""
                    legible = row["decision"] == "确认可读"
                    override_note = None
                    if (sid, ln) in TEXT_OVERRIDES:
                        if not legible:
                            raise ValueError(f"Override on non-readable line {sid} L{ln}")
                        text, override_note = TEXT_OVERRIDES[(sid, ln)]
                    rid = hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                    items.append({"line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                                  "legible": legible, "origin": "draft", "line_no": ln,
                                  "draft_status": "uncertain", "text_confirm_decision": row["decision"],
                                  "override_note": override_note})
                else:
                    dropped.append({"line_no": ln, "reason": "text_confirm_delete_box",
                                    "ocr_text": line["ocr_text"]})
            else:
                rid = hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                items.append({"line_id": rid, "bbox": list(line["bbox_px"]),
                              "text": line["ocr_text"].strip(), "legible": True,
                              "origin": "draft", "line_no": ln, "draft_status": "auto"})
            for add in after:
                add_new(add, additions.index(add) + 1)
                added_used.add(additions.index(add) + 1)
        if ln in deleted:
            line = lines_by_no[ln]
            row = text_map.get((sid, ln))
            dropped.append({"line_no": ln, "reason": "image_check_extra",
                            "draft_status": line["status"],
                            "text_confirm_decision": row["decision"] if row else None,
                            "ocr_text": line["ocr_text"]})
    if added_used != set(range(1, len(additions) + 1)):
        raise ValueError(f"Not all additions inserted for {sid}: {added_used}")

    seen_boxes = set()
    for item in items:
        b = item["bbox"]
        if not (0 <= b[0] < b[2] <= width and 0 <= b[1] < b[3] <= height):
            raise ValueError(f"Out-of-bounds box in {sid}: {b}")
        if tuple(b) in seen_boxes:
            raise ValueError(f"Duplicate bbox in {sid}: {b}")
        seen_boxes.add(tuple(b))
        if item["legible"] and not item["text"]:
            raise ValueError(f"Readable line without text in {sid}")
        if not item["legible"] and item["text"]:
            raise ValueError(f"Unreadable line with text in {sid}")
    for item in [x for x in items if x["origin"] == "added"]:
        b = item["bbox"]
        for other in [x for x in items if x is not item]:
            o = other["bbox"]
            if b[0] < o[2] and b[2] > o[0] and b[1] < o[3] and b[3] > o[1]:
                raise ValueError(f"Added box overlaps existing box in {sid}: {b} vs {o}")
    result = []
    for item in items:
        result.extend(make_region(item["line_id"], pct_box(item["bbox"], width, height),
                                  item["text"], item["legible"], width, height))
    after = reviewed_lines({"id": task_id, "annotations": [{"result": result}]}, width, height)
    if len(after) != len(items):
        raise ValueError(f"Line count changed during region build for {sid}")
    for expected, actual in zip(items, after):
        if (actual["line_id"], actual["bbox"], actual["text"], actual["legible"]) != (
                expected["line_id"], expected["bbox"], expected["text"], expected["legible"]):
            raise ValueError(f"Percent round-trip mismatch in {sid}: {expected} vs {actual}")
    amount = ctx["amount_map"][sid]
    return {
        "sample_id": sid, "task_id": task_id, "width": width, "height": height,
        "result": result, "lines": after, "line_meta": items, "dropped": dropped,
        "additions": additions, "total_amount": amount["visual_total_amount"],
        "amount_review": amount,
        "stats": {"boxes": len(after), "legible": sum(l["legible"] for l in after),
                  "unreadable": sum(not l["legible"] for l in after)},
    }


def main() -> None:
    outputs = [ARCHIVE, AMT_CSV, AMT_JSON, APPLY_AUDIT, FINAL_PLAN, EXPORT, SUMMARY, CONFIRM_EVIDENCE]
    for path in outputs:
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    ARCHIVE.mkdir(parents=True, exist_ok=False)
    raw_shas = {}
    for kind, src in FILES.items():
        raw_shas[kind] = sha_file(src)
        dst = ARCHIVE / src.name
        shutil.copyfile(src, dst)
        if sha_file(dst) != raw_shas[kind]:
            raise RuntimeError(f"Archive copy changed bytes: {src}")
    ctx = validate_inputs()
    samples = [build_sample(ctx, sid) for sid in ctx["selected"]]
    by_sid = {s["sample_id"]: s for s in samples}
    totals = Counter()
    for s in samples:
        totals.update(s["stats"])

    settings = local_env()
    live_tasks = {t["data"]["sample_id"]: t for t in paged(settings, "/api/tasks/?project=8&page_size=100")}
    if len(live_tasks) != 20 or set(live_tasks) != set(ctx["selected"]):
        raise ValueError("Project 8 tasks differ from RD2 selection")
    live_details = {}
    for sid in ctx["selected"]:
        task = api(settings, "GET", f"/api/tasks/{live_tasks[sid]['id']}/")
        if task["id"] != ctx["task_ids"][sid]:
            raise ValueError(f"Task ID mismatch for {sid}")
        if task["data"].get("selection_branch") != "RD" or task["data"].get("selection_round") != 2:
            raise ValueError(f"Task branch metadata changed for {sid}")
        if [a for a in task.get("annotations", []) if not a.get("was_cancelled")]:
            raise ValueError(f"Task already has annotation: {sid}")
        if not task.get("predictions"):
            raise ValueError(f"Task has no PaddleOCR prediction: {sid}")
        live_details[sid] = task

    annotation_ids = {}
    for s in samples:
        sid = s["sample_id"]
        response = api(settings, "POST", f"/api/tasks/{s['task_id']}/annotations/", {"result": s["result"]})
        task = api(settings, "GET", f"/api/tasks/{s['task_id']}/")
        anns = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(anns) != 1:
            raise ValueError(f"Expected one annotation after POST for {sid}, got {len(anns)}")
        checked = reviewed_lines(task, s["width"], s["height"])
        if normalized(checked) != normalized(s["lines"]):
            raise ValueError(f"Live annotation differs from plan for {sid}")
        annotation_ids[sid] = anns[0]["id"]
        if isinstance(response, dict) and response.get("id") not in (None, anns[0]["id"]):
            raise ValueError(f"POST response annotation id differs for {sid}")

    exported = api(settings, "GET", f"/api/projects/8/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(exported, list) or len(exported) != 20:
        raise ValueError("Expected 20 exported tasks")
    export_by_sid = {t["data"].get("sample_id"): t for t in exported}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(ctx["selected"]):
        raise ValueError("Export sample identities differ")
    export_counts = Counter()
    for s in samples:
        sid = s["sample_id"]
        task = export_by_sid[sid]
        if task["id"] != s["task_id"]:
            raise ValueError(f"Export task ID differs for {sid}")
        if task["data"].get("selection_branch") != "RD" or task["data"].get("selection_round") != 2:
            raise ValueError(f"Export branch metadata changed for {sid}")
        anns = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(anns) != 1:
            raise ValueError(f"Export annotation count differs for {sid}")
        lines = reviewed_lines(task, s["width"], s["height"])
        if normalized(lines) != normalized(s["lines"]):
            raise ValueError(f"Export differs from plan for {sid}")
        export_counts["images"] += 1
        export_counts["boxes"] += len(lines)
        export_counts["legible"] += sum(l["legible"] for l in lines)
        export_counts["unreadable"] += sum(not l["legible"] for l in lines)

    applied_at = datetime.now(timezone.utc).isoformat()
    export_bytes = (json.dumps(exported, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    EXPORT.write_bytes(export_bytes)

    amount_rows = []
    for sid in ctx["selected"]:
        a = by_sid[sid]["amount_review"]
        amount_rows.append({
            "sample_id": sid, "split": "train_new", "task_url": a["task_url"],
            "visual_total_amount": a["visual_total_amount"], "reviewer": a["reviewer"],
            "reviewed_at": a["reviewed_at"], "review_note": a["review_note"],
        })
    with AMT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["sample_id", "split", "task_url",
                                                    "visual_total_amount", "reviewer",
                                                    "reviewed_at", "review_note"])
        writer.writeheader()
        writer.writerows(amount_rows)
    reviewer_blank_note = "三份原始 CSV 的 reviewer 列均为空；提交者/操作者为 A 本人陈泳锟，故在规范化审计记录中补记 reviewer=陈泳锟，原始 CSV 未修改。"
    amount_audit = {
        "applied_at": applied_at,
        "filled_csv_source": str(FILES["amount"]),
        "filled_csv_sha256": raw_shas["amount"],
        "audit_csv_sha256": sha_file(AMT_CSV),
        "reviewer": REVIEWER, "reviewed_at": amount_rows[0]["reviewed_at"],
        "reviewer_source": reviewer_blank_note,
        "total_rows": len(amount_rows),
        "reliable_non_null": sum(1 for r in amount_rows if r["visual_total_amount"] != "null"),
        "null_rows": sum(1 for r in amount_rows if r["visual_total_amount"] == "null"),
        "method": "A 在本地金额确认页对照原图/总额区放大裁图逐行选择确认；20/20 均为“确认”。"
                  "确认表 reviewer 未填，按 A 本人操作补记；review_note 空白处在审计中引用确认页证据行。",
        "rows": [{
            "sample_id": r["sample_id"], "visual_total_amount": r["visual_total_amount"],
            "decision": by_sid[r["sample_id"]]["amount_review"]["decision"],
            "reviewer": r["reviewer"], "reviewed_at": r["reviewed_at"],
            "review_note": r["review_note"],
            "ai_candidate_amount": by_sid[r["sample_id"]]["amount_review"]["ai_candidate_amount"],
            "ai_confidence": by_sid[r["sample_id"]]["amount_review"]["ai_confidence"],
        } for r in amount_rows],
        "value_changes_vs_ai_candidate": [],
        "reviewer_blank_in_raw_csv": reviewer_blank_note,
    }
    for r in amount_rows:
        if by_sid[r["sample_id"]]["amount_review"]["ai_candidate_amount"] != r["visual_total_amount"]:
            amount_audit["value_changes_vs_ai_candidate"].append({
                "sample_id": r["sample_id"],
                "ai_candidate": by_sid[r["sample_id"]]["amount_review"]["ai_candidate_amount"],
                "final": r["visual_total_amount"]})
    AMT_JSON.write_text(json.dumps(amount_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    text_decisions = Counter(r["decision"] for r in ctx["text_map"].values())
    text_edits = [
        {"sample_id": sid, "line_no": ln,
         "ocr_text": ctx["line_map"][(sid, ln)]["ocr_text"],
         "final_text": r["final_text"], "note": r.get("note", "")}
        for (sid, ln), r in ctx["text_map"].items()
        if r["decision"] == "确认可读" and r["final_text"] != ctx["line_map"][(sid, ln)]["ocr_text"]
    ]
    overrides = [
        {"sample_id": sid, "line_no": ln, "final_text": text, "note": note,
         "source": "A 2026-12-27 AskUserQuestion 确认按原图改正"}
        for (sid, ln), (text, note) in TEXT_OVERRIDES.items()
    ]
    image_summary = []
    for sid in ctx["selected"]:
        row = ctx["image_map"][sid]
        image_summary.append({
            "sample_id": sid, "decision": row["decision"], "note": row["note"],
            "deleted_lines": sorted(IMAGE_DELETIONS[sid]),
            "added_boxes": ADDITIONS.get(sid, []),
        })
    conflicts = []
    for sid in ctx["selected"]:
        for d in by_sid[sid]["dropped"]:
            if d["reason"] == "image_check_extra" and d.get("text_confirm_decision"):
                conflicts.append({"sample_id": sid, **d})
    superseded_readable = [c for c in conflicts if c.get("text_confirm_decision") == "确认可读"]
    additions_flat = [{
        "sample_id": sid, "text": a["text"], "bbox_px": a["bbox_px"],
        "anchor_line_no": a["anchor"], "where": a["where"], "source": a["source"],
        "user_confirmed": sid == "cord_train_0183",
    } for sid in ctx["selected"] for a in ADDITIONS.get(sid, [])]

    apply_audit = {
        "applied_at": applied_at, "project_id": 8,
        "raw_filled_csvs": {k: {"source": str(FILES[k]), "sha256": raw_shas[k],
                                "archived_copy": str(ARCHIVE / FILES[k].name)}
                            for k in FILES},
        "reviewer_source": reviewer_blank_note,
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "edited_rows": text_edits, "overrides": overrides,
            "reviewed_at_values": sorted({r["reviewed_at"].strip() for r in ctx["text_map"].values()}),
        },
        "image_check": image_summary,
        "overlap_text_confirm_vs_image_delete": conflicts,
        "superseded_readable_by_image_check": superseded_readable,
        "additions": additions_flat,
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewed_at": amount_audit["reviewed_at"],
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "values": {r["sample_id"]: r["visual_total_amount"] for r in amount_rows},
        },
        "per_sample": {s["sample_id"]: {
            "task_id": s["task_id"], "annotation_id": annotation_ids[s["sample_id"]],
            "stats": s["stats"], "total_amount": s["total_amount"],
            "dropped": s["dropped"], "additions": s["additions"],
            "lines": s["lines"],
        } for s in samples},
    }
    APPLY_AUDIT.write_text(json.dumps(apply_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    final_plan = {
        "kind": "a_rd2_final_plan_v1", "applied_at": applied_at, "project_id": 8,
        "selection_sha256_old_protocol": ctx["review"]["selection_sha256"],
        "selection_sha256_gpu_runtime": ctx["selection_sha256"],
        "protocol_sha256_old": ctx["review"]["protocol_sha256"],
        "protocol_sha256_gpu_runtime": ctx["review"]["gpu_runtime_protocol_sha256"],
        "parent_intended": "ds-rd1-v1-dotfix1",
        "raw_filled_csvs": {k: {"sha256": raw_shas[k], "source": str(FILES[k])} for k in FILES},
        "export_sha256": sha_file(EXPORT),
        "timing": {"actual_manual_seconds": None,
                   "timing_log_csv": "data/handoffs/a_rd2_timing_log_v1.csv",
                   "timing_log_sha256": sha_file(ROOT / "data/handoffs/a_rd2_timing_log_v1.csv"),
                   "note": "A 在本地 HTML 确认页批量填写，未逐图记录起止/暂停时间；模板保持空白，不估算、不倒填。"},
        "samples": [{
            "sample_id": s["sample_id"], "task_id": s["task_id"],
            "annotation_id": annotation_ids[s["sample_id"]],
            "width": s["width"], "height": s["height"],
            "total_amount": s["total_amount"], "amount_review": s["amount_review"],
            "stats": s["stats"], "lines": s["lines"],
            "line_meta": s["line_meta"], "dropped": s["dropped"], "additions": s["additions"],
        } for s in samples],
    }
    FINAL_PLAN.write_text(json.dumps(final_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = {
        "kind": "A_rd2_review_export_summary_v1",
        "dataset_branch": "RD", "round": 2, "project_id": 8,
        "selection_sha256_gpu_runtime": ctx["selection_sha256"],
        "protocol_sha256_gpu_runtime": ctx["review"]["gpu_runtime_protocol_sha256"],
        "export_sha256": sha_file(EXPORT),
        "counts": {k: export_counts[k] for k in ("images", "boxes", "legible", "unreadable")},
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "PaddleOCR 预标注草稿经 A 填写确认表分层复核：146 条不确定行全部确认（含改字/删框/标不可读），20 张整图检查并删多余框/补漏框，另由 A 确认补 0183 15,000 与 3 处明显 OCR 笔误改正；自动行中高置信行未逐字人工复读，不宣称全量视觉文字准确率已认证。",
        "amount_review_complete": True,
        "amount_review": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_audit["reviewed_at"],
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "note": "20/20 由 A 在金额确认页对照放大裁图确认；原始 CSV reviewer 列空白，按 A 本人提交补记。",
        },
        "human_confirmation": {
            "source_csvs": {k: {"source": str(FILES[k]), "sha256": raw_shas[k],
                                "archived_copy": str(ARCHIVE / FILES[k].name)} for k in FILES},
            "text_rows": len(ctx["text_map"]), "text_decisions": dict(text_decisions),
            "text_edited_rows": len(text_edits), "overrides": overrides,
            "image_check_rows": len(image_summary), "additions": additions_flat,
            "image_deleted_boxes_total": sum(len(IMAGE_DELETIONS[s]) for s in ctx["selected"]),
            "overlap_text_confirm_vs_image_delete": len(conflicts),
            "superseded_readable_by_image_check": superseded_readable,
            "reviewer_source": reviewer_blank_note,
        },
        "timing": {
            "actual_manual_seconds": None,
            "timing_log_sha256": sha_file(ROOT / "data/handoffs/a_rd2_timing_log_v1.csv"),
            "note": "A 使用本地确认页批量填写 3 份表；未知逐图耗时，前瞻计时模板保持空白，未估算或倒填。",
        },
        "per_sample_counts": {s["sample_id"]: s["stats"] for s in samples},
        "note": "项目 8 最终 20/20 人工标注经公开 API 写入并导出回读核对；预标注来源为 PaddleOCR 预训练模型，不是 R0/RD1 模型推理。",
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    confirm_evidence = {
        "kind": "A_rd2_human_confirmation_v1", "created_at": applied_at,
        "project_id": 8, "selection_sha256_gpu_runtime": ctx["selection_sha256"],
        "protocol_sha256_gpu_runtime": ctx["review"]["gpu_runtime_protocol_sha256"],
        "source_csvs": summary["human_confirmation"]["source_csvs"],
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "edited_rows": len(text_edits),
            "overrides": overrides,
            "reviewed_at": sorted({r["reviewed_at"].strip() for r in ctx["text_map"].values()}),
        },
        "image_check": {
            "rows": len(image_summary),
            "passed": [r["sample_id"] for r in image_summary if r["decision"] == "通过"],
            "needs_fix": [r["sample_id"] for r in image_summary if r["decision"] == "需修正"],
            "total_extra_boxes_deleted": summary["human_confirmation"]["image_deleted_boxes_total"],
            "overlap_text_confirm_vs_image_delete": len(conflicts),
            "superseded_readable_by_image_check": superseded_readable,
            "added_boxes": additions_flat,
        },
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_audit["reviewed_at"],
            "audit_csv": "data/audits/a_rd2_amount_review_v1.csv",
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
        },
        "reviewer_source": reviewer_blank_note,
        "timing": summary["timing"],
        "final_counts": summary["counts"],
        "note": "所有最终文字/框/可读性以项目 8 最终导出与私有最终计划为准；原始用户 CSV 归档副本未修改。",
    }
    CONFIRM_EVIDENCE.write_text(json.dumps(confirm_evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "export": str(EXPORT), "export_sha256": final_plan["export_sha256"],
        "counts": summary["counts"], "text_decisions": dict(text_decisions),
        "text_edited_rows": len(text_edits), "overrides": len(overrides),
        "extra_deleted_total": summary["human_confirmation"]["image_deleted_boxes_total"],
        "additions": len(additions_flat), "amounts_reliable": amount_audit["reliable_non_null"],
        "conflicts": conflicts, "final_plan": str(FINAL_PLAN),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
