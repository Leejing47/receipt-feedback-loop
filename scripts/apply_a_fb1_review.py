"""Apply A's filled FB1 confirmation CSVs to Label Studio project 4 and export/audit.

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
DRAFT = ROOT / "data/audits/a_fb1_ai_draft_plan_v1.json"
REVIEW = ROOT / "data/handoffs/a_fb1_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
SNAPSHOTS = ROOT / "data/snapshots"
ARCHIVE = ROOT / "data/handoffs/received_from_user/fb1_confirm_20261227"
FINAL_PLAN = ROOT / "data/handoffs/a_fb1_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_fb1_review_export_final_v1.json"
FULL_EXPORT = ROOT / "data/handoffs/a_fb1_project4_export_full_v1.json"
AMT_CSV = ROOT / "data/audits/a_fb1_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_fb1_amount_apply_v1.json"
APPLY_AUDIT = ROOT / "data/audits/a_fb1_review_apply_v1.json"
SUMMARY = ROOT / "docs/evidence/A_fb1_review_export_summary_v1.json"
CONFIRM_EVIDENCE = ROOT / "docs/evidence/A_fb1_human_confirmation_v1.json"
TASK_MAPPING_CSV = ROOT / "docs/evidence/A_fb1_task_mapping_v1.csv"
TIMING_LOG = ROOT / "data/handoffs/a_fb1_timing_log_v1.csv"
TEMPLATES = {
    "text": ROOT / "data/audits/a_fb1_text_confirm_v1.csv",
    "image": ROOT / "data/audits/a_fb1_image_check_v1.csv",
    "amount": ROOT / "data/audits/a_fb1_amount_confirm_v1.csv",
}
FILES = {
    "text": BASE / "a_fb1_text_confirm_v1_filled.csv",
    "image": BASE / "a_fb1_image_check_v1_filled.csv",
    "amount": BASE / "a_fb1_amount_confirm_v1_filled.csv",
}
REVIEWER = "陈泳锟"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")
PROTOCOL_SHA256 = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
BUNDLE_SHA256 = "ee521eae6f80d47d988beddd42878bbc6c6bb4d9a815fa2da584d897ef6ee71c"
SELECTION_SHA256 = "5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05"

# Image-check notes, transcribed to explicit line sets / additions (validated below).
IMAGE_DELETIONS = {
    "cord_train_0012": set(),
    "cord_train_0017": {1, 2, 3, 4, 21},
    "cord_train_0030": set(),
    "cord_train_0037": {1},
    "cord_train_0059": {1, 2, 3, 4, 5},
    "cord_train_0182": {1},
    "cord_train_0183": set(),
    "cord_train_0205": {1, 2, 3, 4},
    "cord_train_0214": {1, 2, 3, 4, 22, 23, 24},
    "cord_train_0058": set(),
    "cord_train_0069": set(),
    "cord_train_0070": set(),
    "cord_train_0074": set(),
    "cord_train_0080": set(),
    "cord_train_0114": {1, 2, 3, 4, 5},
    "cord_train_0120": {1},
    "cord_train_0157": {1},
    "cord_train_0195": set(),
    "cord_train_0244": set(),
    "cord_train_0015": set(),
}

ADDITIONS = {
    "cord_train_0183": [{
        "bbox_px": [340, 2126, 428, 2204], "text": "1", "anchor": 1,
        "where": "before",
        "source": "整图检查备注：第一个的左边有个1没有框；按原图放大与像素定位核对 bbox（复用既有框留白风格）",
    }],
    "cord_train_0015": [{
        "bbox_px": [330, 2130, 405, 2211], "text": "1", "anchor": 1,
        "where": "before",
        "source": "整图检查备注：第一个和第三个的左边都有一个1没有标；按原图放大与像素定位核对 bbox（复用既有框留白风格）",
    }, {
        "bbox_px": [329, 2220, 403, 2306], "text": "1", "anchor": 3,
        "where": "before",
        "source": "整图检查备注：第一个和第三个的左边都有一个1没有标；按原图放大与像素定位核对 bbox（复用既有框留白风格）",
    }],
    "cord_train_0205": [{
        "bbox_px": [86, 786, 138, 830], "text": "1", "anchor": 8,
        "where": "before",
        "source": "整图检查备注：1到4多余，8和12的左边都有1没有标；按原图放大与像素定位核对 bbox",
    }, {
        "bbox_px": [84, 832, 136, 872], "text": "1", "anchor": 12,
        "where": "before",
        "source": "整图检查备注：1到4多余，8和12的左边都有1没有标；按原图放大与像素定位核对 bbox",
    }],
    "cord_train_0114": [{
        "bbox_px": [800, 1120, 834, 1168], "text": "0", "anchor": 26,
        "where": "after",
        "source": "整图检查备注：CHANGE 同行右侧清晰印有 0，与左侧 GRAND TOTAL/DEBIT 金额列右对齐；建议补可读框 '0'；按放大预览/像素定位核对 bbox",
    }],
}

NOTE_MUST_CONTAIN = {
    "cord_train_0017": ["1到4", "21"],
    "cord_train_0037": ["1多余"],
    "cord_train_0059": ["1到5"],
    "cord_train_0182": ["1多余"],
    "cord_train_0183": ["1"],
    "cord_train_0205": ["1到4", "8和12"],
    "cord_train_0214": ["1到4", "22到24"],
    "cord_train_0114": ["1到5", "CHANGE", "0"],
    "cord_train_0120": ["1多余"],
    "cord_train_0157": ["1多余"],
    "cord_train_0015": ["第一个和第三个", "1"],
}

REUSED_PRIOR_SNAPSHOT = {
    "cord_train_0012": "ds-rd1-v1",
    "cord_train_0070": "ds-rd1-v1",
    "cord_train_0080": "ds-rd1-v1",
    "cord_train_0244": "ds-rd1-v1",
    "cord_train_0030": "ds-rd2-v1",
    "cord_train_0183": "ds-rd2-v1",
    "cord_train_0195": "ds-rd2-v1",
    "cord_train_0015": "ds-rd2-v1",
}
REUSED_TEXT_ROWS = {("cord_train_0080", 6), ("cord_train_0244", 3)}
REVIEWER_SOURCE = (
    "三份原始 CSV 由 A 本人在本地确认页填写并从工作区根目录回传；原始 CSV 无 reviewer 列"
    "且无 reviewed_at 列，归档副本字节未改；规范化审计按提交者补记 reviewer=陈泳锟，"
    "未知人工时间留空，不使用文件 mtime 或服务器提交时间冒充人工耗时。"
)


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


def validate_prior_reuse(draft_by_sid: dict, selected: list[str]) -> dict:
    info = {}
    for sid in selected:
        draft = draft_by_sid[sid]
        if draft["origin"] != "reused":
            continue
        if sid not in REUSED_PRIOR_SNAPSHOT:
            raise ValueError(f"Unexpected reused sample {sid}")
        prior = draft["prior_annotation"]
        snap = REUSED_PRIOR_SNAPSHOT[sid]
        if prior["snapshot"] != snap:
            raise ValueError(f"Reused snapshot differs for {sid}: {prior['snapshot']} vs {snap}")
        ann_path = SNAPSHOTS / snap / "annotations" / f"{sid}.json"
        ann_bytes = ann_path.read_bytes()
        if sha_bytes(ann_bytes) != prior["annotation_sha256"]:
            raise ValueError(f"Prior annotation SHA differs for {sid}")
        ann = json.loads(ann_bytes.decode("utf-8"))
        prior_lines = ann["lines"]
        if len(prior_lines) != len(draft["lines"]):
            raise ValueError(f"Prior line count differs for {sid}")
        if int(ann.get("total_amount")) != int(prior["total_amount"]):
            raise ValueError(f"Prior total amount differs for {sid}")
        for line in draft["lines"]:
            matched = [x for x in prior_lines if x["line_id"] == line["prior_line_id"]]
            if len(matched) != 1:
                raise ValueError(f"Prior line id missing/duplicate for {sid} L{line['line_no']}")
            old = matched[0]
            if (old["bbox"] != line["bbox_px"] or old["text"] != (line["source_text"] or "")
                    or bool(old["legible"]) != bool(line["legible"])):
                raise ValueError(f"Draft reused line differs from prior for {sid} L{line['line_no']}")
        info[sid] = {
            "prior_snapshot": snap,
            "prior_annotation_sha256": sha_bytes(ann_bytes),
            "prior_total_amount": ann.get("total_amount"),
            "prior_box_count": len(prior_lines),
            "prior_line_ids": [x["line_id"] for x in prior_lines],
        }
    if set(info) != set(REUSED_PRIOR_SNAPSHOT):
        raise ValueError("Reused sample set differs from expected 8 overlap images")
    return info


def validate_inputs() -> dict:
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    if (review.get("runtime") != "local-gpu-v1" or review.get("model_version") != "R0"
            or review.get("protocol_sha256") != PROTOCOL_SHA256
            or review.get("bundle_sha256") != BUNDLE_SHA256
            or review.get("selection_sha256") != SELECTION_SHA256
            or review.get("parent_intended") != "ds-r0-v1"):
        raise ValueError("FB1 review plan identity mismatch")
    tasks = review["tasks"]
    if len(tasks) != 20:
        raise ValueError("Expected 20 FB1 review tasks")
    selected = [t["sample_id"] for t in tasks]
    if len(set(selected)) != 20:
        raise ValueError("Duplicate FB1 selected sample")
    task_ids = {t["sample_id"]: int(t["task_id"]) for t in tasks}
    draft_samples = json.loads(DRAFT.read_text(encoding="utf-8"))["samples"]
    if [s["sample_id"] for s in draft_samples] != selected:
        raise ValueError("Draft order differs from FB1 selection")
    draft_by_sid = {s["sample_id"]: s for s in draft_samples}
    for t in tasks:
        d = draft_by_sid[t["sample_id"]]
        if (int(d["task_id"]) != int(t["task_id"]) or d["feedback_id"] != t["feedback_id"]
                or d["prediction_id"] != t["prediction_id"] or d["origin"] != t["origin"]
                or d["error_type"] != t["error_type"]):
            raise ValueError(f"Draft/review metadata mismatch for {t['sample_id']}")
    prior_info = validate_prior_reuse(draft_by_sid, selected)
    if {s for s in selected if draft_by_sid[s]["origin"] == "reused"} != set(REUSED_PRIOR_SNAPSHOT):
        raise ValueError("Draft reused origin set differs from expected overlap")

    tpl_text, tpl_image, tpl_amount = (read_csv(TEMPLATES[k]) for k in ("text", "image", "amount"))
    fill_text, fill_image, fill_amount = (read_csv(FILES[k]) for k in ("text", "image", "amount"))
    for kind, tpl, fill, ident_cols in (
        ("text", tpl_text, fill_text, ["rank", "sample_id", "line_no", "source", "bbox_px",
                                        "ocr_text", "ocr_score", "flag_reason", "suggestion"]),
        ("image", tpl_image, fill_image, ["rank", "sample_id", "origin"]),
        ("amount", tpl_amount, fill_amount, ["rank", "sample_id", "task_url", "preview",
                                             "amount_crop", "crop_px", "candidate_amount",
                                             "alt_candidate", "evidence_line", "confidence", "ai_note"]),
    ):
        if not tpl or list(tpl[0].keys()) != list(fill[0].keys()):
            raise ValueError(f"Filled {kind} CSV header differs from template")
        if len(tpl) != len(fill):
            raise ValueError(f"Filled {kind} CSV row count differs from template")
        for i, (a, b) in enumerate(zip(tpl, fill), 1):
            for col in ident_cols:
                if a[col] != b[col]:
                    raise ValueError(f"Filled {kind} row {i} column {col} changed from template")

    line_map = {(s["sample_id"], l["line_no"]): l for s in draft_samples for l in s["lines"]}
    expected_text_keys = {
        (s["sample_id"], l["line_no"]) for s in draft_samples if s["origin"] == "new"
        for l in s["lines"] if l["status"] == "uncertain"
    } | REUSED_TEXT_ROWS
    tpl_text_keys = [(r["sample_id"], int(r["line_no"])) for r in tpl_text]
    if len(tpl_text_keys) != 80 or len(set(tpl_text_keys)) != 80 or set(tpl_text_keys) != expected_text_keys:
        raise ValueError("Text confirm template roster differs from expected 80 rows")
    text_map: dict[tuple[str, int], dict] = {}
    for row in fill_text:
        key = (row["sample_id"], int(row["line_no"]))
        if key in text_map or key not in expected_text_keys:
            raise ValueError(f"Unexpected/duplicate text row {key}")
        line = line_map[key]
        origin = draft_by_sid[key[0]]["origin"]
        expected_source = "ocr_draft" if origin == "new" else "reused"
        if row["source"] != expected_source:
            raise ValueError(f"Unexpected text source at {key}: {row['source']!r}")
        expected_text = line["ocr_text"].strip() if origin == "new" else (line["source_text"] or "").strip()
        if row["ocr_text"].strip() != expected_text:
            raise ValueError(f"Text CSV OCR text mismatch at {key}")
        if [int(x) for x in row["bbox_px"].split(",")] != line["bbox_px"]:
            raise ValueError(f"Text CSV bbox mismatch at {key}")
        decision = row["decision"].strip()
        allowed = {"确认可读", "标记不可读", "删除框"} if origin == "new" else {
            "保留原标注", "确认可读", "标记不可读", "删除框"}
        if decision not in allowed:
            raise ValueError(f"Bad text decision at {key}: {decision!r}")
        final = row["final_text"].strip()
        if decision == "确认可读":
            if not final:
                raise ValueError(f"Confirmed readable row lacks text at {key}")
        elif decision == "保留原标注":
            if origin != "reused" or final != (line["source_text"] or "").strip():
                raise ValueError(f"Keep-prior row mismatch at {key}")
        elif final:
            raise ValueError(f"Deleted/unreadable row has text at {key}")
        if any(ch in final for ch in "\t\n\r"):
            raise ValueError(f"Control character in final text at {key}")
        text_map[key] = {**row, "decision": decision, "final_text": final}
    if set(text_map) != expected_text_keys:
        raise ValueError("Text confirmation does not cover the exact 80-row roster")

    additions_by_sid = {sid: [dict(a) for a in ADDITIONS.get(sid, [])] for sid in selected}
    image_map = {r["sample_id"]: r for r in fill_image}
    if [r["sample_id"] for r in fill_image] != selected:
        raise ValueError("Image check CSV order differs from FB1 selection")
    for sid in selected:
        row = image_map[sid]
        origin = draft_by_sid[sid]["origin"]
        decision, note = row["decision"].strip(), row["note"].strip()
        dels = IMAGE_DELETIONS[sid]
        if decision in {"通过", "复用通过"}:
            expected_pass = "通过" if origin == "new" else "复用通过"
            if decision != expected_pass:
                raise ValueError(f"Unexpected pass decision for {sid}: {decision!r}")
            if note or dels or additions_by_sid[sid]:
                raise ValueError(f"Pass image has edits/additions: {sid}")
        elif decision == "需修正":
            if not note:
                raise ValueError(f"Needs-fix image without note: {sid}")
            for keyword in NOTE_MUST_CONTAIN.get(sid, []):
                if keyword not in note:
                    raise ValueError(f"Image note missing keyword {keyword!r} for {sid}")
            if not dels and not additions_by_sid[sid]:
                raise ValueError(f"Needs-fix image has no encoded edits: {sid}")
        else:
            raise ValueError(f"Bad image decision for {sid}: {decision!r}")
        max_line = max(l["line_no"] for l in draft_by_sid[sid]["lines"])
        if any(n < 1 or n > max_line for n in dels):
            raise ValueError(f"Deletion line out of range for {sid}")
        for add in additions_by_sid[sid]:
            line_nos = {l["line_no"] for l in draft_by_sid[sid]["lines"]}
            if add["anchor"] in dels or add["anchor"] not in line_nos:
                raise ValueError(f"Addition anchor missing/deleted for {sid}")
            if add["where"] not in {"before", "after"} or not add["text"].strip():
                raise ValueError(f"Bad addition for {sid}")
            width, height = draft_by_sid[sid]["width"], draft_by_sid[sid]["height"]
            pct_box(list(add["bbox_px"]), width, height)
    if set(ADDITIONS) != {"cord_train_0015", "cord_train_0183", "cord_train_0205", "cord_train_0114"}:
        raise ValueError("Unexpected addition sample set")
    if not set(ADDITIONS) <= set(selected):
        raise ValueError("Addition sample outside FB1 selection")

    # Deletions come from both the image-check note and explicit text-page 删除框
    # decisions; they must not contradict each other.
    for sid in selected:
        origin = draft_by_sid[sid]["origin"]
        text_deleted = {ln for (s, ln), r in text_map.items()
                        if s == sid and r["decision"] == "删除框"}
        if origin == "new":
            uncertain_lines = {l["line_no"] for l in draft_by_sid[sid]["lines"]
                               if l["status"] == "uncertain"}
            missing = (IMAGE_DELETIONS[sid] & uncertain_lines) - text_deleted
            if missing:
                raise ValueError(f"Image-note deletion not deleted in text page for {sid}: {sorted(missing)}")
            if image_map[sid]["decision"] == "通过" and (text_deleted or IMAGE_DELETIONS[sid]):
                raise ValueError(f"Pass image cannot delete boxes: {sid}")
        elif text_deleted or IMAGE_DELETIONS[sid]:
            raise ValueError(f"Reused sample deletion not expected: {sid}")

    if [r["sample_id"] for r in fill_amount] != selected:
        raise ValueError("Amount CSV order differs from FB1 selection")
    amount_map: dict[str, dict] = {}
    for idx, (row, tpl) in enumerate(zip(fill_amount, tpl_amount), 1):
        sid = row["sample_id"]
        if int(row["rank"]) != idx:
            raise ValueError(f"Amount rank mismatch at {sid}")
        decision = row["decision"].strip()
        final = row["final_amount"].strip()
        if decision not in {"确认金额", "金额不可靠(null)"}:
            raise ValueError(f"Amount not finalised for {sid}: {decision!r}")
        if decision == "确认金额":
            if not AMOUNT_RE.match(final):
                raise ValueError(f"Bad amount for {sid}: {final!r}")
        else:
            if row["review_note"].strip() == "":
                raise ValueError(f"Null amount lacks reason: {sid}")
            final = "null"
        raw_note = row["review_note"].strip()
        if sid == "cord_train_0182" and final == "18000":
            audit_note = (
                "A 独立核对原图金额区：TOTAL SALES 22,500 − T-CASH DISC 4,500 = T-CASH 18,000；"
                "确认最终应付 18000，未采用反馈候选 22500"
            )
        else:
            audit_note = raw_note or f"确认页对照放大裁图确认 {final}；模板证据行：{tpl['evidence_line']}"
        amount_map[sid] = {
            "sample_id": sid, "visual_total_amount": final, "decision": decision,
            "reviewer": REVIEWER, "reviewed_at": "", "review_note": audit_note,
            "raw_review_note": raw_note, "task_url": tpl["task_url"],
            "ai_candidate_amount": tpl["candidate_amount"],
            "ai_confidence": tpl["confidence"], "ai_evidence_line": tpl["evidence_line"],
            "ai_note": tpl["ai_note"],
        }

    missing_not_added = []
    for s in draft_samples:
        for hint in s.get("missing_hints", []):
            if s["sample_id"] == "cord_train_0114" and hint["key"] == "change_zero":
                continue
            missing_not_added.append({
                "sample_id": s["sample_id"], "key": hint["key"], "title": hint["title"],
                "bbox_px": hint["bbox_px"], "suggested_text": hint["suggested_text"],
                "not_added_reason": "A 整图检查备注未要求加入该候选（仅明确要求补 0114 CHANGE 右侧 0）；按人工决定不补框",
            })
    return {
        "selected": selected, "review": review, "task_ids": task_ids,
        "task_by_sid": {t["sample_id"]: t for t in tasks},
        "draft_by_sid": draft_by_sid, "line_map": line_map, "text_map": text_map,
        "text_rows": fill_text, "image_map": image_map,
        "additions_by_sid": additions_by_sid, "amount_map": amount_map,
        "prior_info": prior_info, "missing_not_added": missing_not_added,
    }


def build_sample(ctx: dict, sid: str) -> dict:
    task_id = ctx["task_ids"][sid]
    task_meta = ctx["task_by_sid"][sid]
    draft = ctx["draft_by_sid"][sid]
    origin = draft["origin"]
    width, height = draft["width"], draft["height"]
    with Image.open(IMAGES / f"{sid}.png") as im:
        if im.size != (width, height):
            raise ValueError(f"Image size differs from draft for {sid}")
    additions = ctx["additions_by_sid"][sid]
    text_map = ctx["text_map"]
    text_deleted_set = {ln for (s, ln), r in text_map.items()
                        if s == sid and r["decision"] == "删除框"}
    deleted = set(IMAGE_DELETIONS[sid]) | text_deleted_set
    prior = ctx["prior_info"].get(sid)
    items, dropped, added_used = [], [], set()
    lines_by_no = {l["line_no"]: l for l in draft["lines"]}

    def add_new(add: dict, index: int) -> None:
        rid = hashlib.sha256(
            f"{sid}|NEW{index}|{add['bbox_px']}|{add['text']}".encode()).hexdigest()[:12]
        items.append({
            "line_id": rid, "bbox": list(add["bbox_px"]), "text": add["text"],
            "legible": True, "origin": "added", "new_no": index,
            "anchor_line_no": add["anchor"], "where": add["where"],
            "source_note": add["source"],
        })

    for ln in sorted(lines_by_no):
        before = [a for a in additions if a["anchor"] == ln and a["where"] == "before"]
        after = [a for a in additions if a["anchor"] == ln and a["where"] == "after"]
        if ln not in deleted:
            for add in before:
                idx = additions.index(add) + 1
                add_new(add, idx)
                added_used.add(idx)
            line = lines_by_no[ln]
            if origin == "new":
                if line["status"] == "uncertain":
                    row = text_map[(sid, ln)]
                    if row["decision"] == "删除框":
                        raise ValueError(f"Text-confirm delete conflicts with image check: {sid} L{ln}")
                    legible = row["decision"] == "确认可读"
                    text = row["final_text"] if legible else ""
                    rid = hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                    items.append({
                        "line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                        "legible": legible, "origin": "draft", "draft_line_id": line["line_id"],
                        "line_no": ln, "draft_status": "uncertain",
                        "text_confirm_decision": row["decision"], "ocr_text": line["ocr_text"],
                        "text_edited": text != line["ocr_text"].strip(),
                    })
                else:
                    text = line["ocr_text"].strip()
                    rid = hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                    items.append({
                        "line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                        "legible": True, "origin": "draft", "draft_line_id": line["line_id"],
                        "line_no": ln, "draft_status": "auto", "ocr_text": line["ocr_text"],
                        "text_edited": False,
                    })
            else:
                assert prior is not None
                base_text = line["source_text"] or ""
                legible = bool(line["legible"])
                text = base_text
                text_decision = None
                if (sid, ln) in text_map:
                    row = text_map[(sid, ln)]
                    text_decision = row["decision"]
                    if text_decision == "保留原标注":
                        pass
                    elif text_decision == "确认可读":
                        text = row["final_text"]
                        legible = True
                    elif text_decision == "标记不可读":
                        text = ""
                        legible = False
                    else:
                        raise ValueError(f"Unsupported reused text decision {text_decision} at {sid} L{ln}")
                rid = line["prior_line_id"]
                if not rid or rid not in prior["prior_line_ids"]:
                    raise ValueError(f"Missing prior line id for reused {sid} L{ln}")
                items.append({
                    "line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                    "legible": legible, "origin": "reused", "draft_line_id": line["line_id"],
                    "prior_line_id": rid, "prior_snapshot": prior["prior_snapshot"],
                    "prior_annotation_sha256": prior["prior_annotation_sha256"],
                    "line_no": ln, "draft_status": "reused",
                    "text_confirm_decision": text_decision, "prior_text": base_text,
                    "text_edited": text != base_text,
                })
            for add in after:
                idx = additions.index(add) + 1
                add_new(add, idx)
                added_used.add(idx)
        else:
            line = lines_by_no[ln]
            row = text_map.get((sid, ln))
            in_image_note = ln in IMAGE_DELETIONS[sid]
            in_text_confirm = ln in text_deleted_set
            reason = ("image_check_and_text_confirm" if in_image_note and in_text_confirm
                      else "image_check_extra" if in_image_note else "text_confirm_extra")
            dropped.append({
                "line_no": ln, "reason": reason,
                "in_image_note": in_image_note, "in_text_confirm": in_text_confirm,
                "draft_status": line["status"], "ocr_text": line["ocr_text"],
                "text_confirm_decision": row["decision"] if row else None,
                "bbox_px": line["bbox_px"],
            })
    if added_used != set(range(1, len(additions) + 1)):
        raise ValueError(f"Not all additions inserted for {sid}: {added_used}")

    seen_ids, seen_boxes = set(), set()
    for item in items:
        b = item["bbox"]
        if not (0 <= b[0] < b[2] <= width and 0 <= b[1] < b[3] <= height):
            raise ValueError(f"Out-of-bounds box in {sid}: {b}")
        if tuple(b) in seen_boxes:
            raise ValueError(f"Duplicate bbox in {sid}: {b}")
        if item["line_id"] in seen_ids:
            raise ValueError(f"Duplicate line_id in {sid}: {item['line_id']}")
        seen_ids.add(item["line_id"])
        seen_boxes.add(tuple(b))
        if item["legible"] and not item["text"]:
            raise ValueError(f"Readable line without text in {sid}")
        if not item["legible"] and item["text"]:
            raise ValueError(f"Unreadable line with text in {sid}")
        if item["origin"] == "added" and item["legible"] is not True:
            raise ValueError(f"Added box must be readable in {sid}")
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
    after_lines = reviewed_lines({"id": task_id, "annotations": [{"result": result}]}, width, height)
    if len(after_lines) != len(items):
        raise ValueError(f"Line count changed during region build for {sid}")
    for expected, actual in zip(items, after_lines):
        if (actual["line_id"], actual["bbox"], actual["text"], actual["legible"]) != (
                expected["line_id"], expected["bbox"], expected["text"], expected["legible"]):
            raise ValueError(f"Percent round-trip mismatch in {sid}: {expected} vs {actual}")
    amount = ctx["amount_map"][sid]
    text_deleted = sorted(text_deleted_set)
    image_note_deleted = sorted(IMAGE_DELETIONS[sid])
    return {
        "sample_id": sid, "task_id": task_id, "feedback_id": task_meta["feedback_id"],
        "prediction_id": task_meta["prediction_id"], "idempotency_key": task_meta["idempotency_key"],
        "error_type": task_meta["error_type"], "origin": origin,
        "width": width, "height": height, "result": result, "lines": after_lines,
        "line_meta": items, "dropped": dropped, "additions": additions,
        "prior_annotation": prior,
        "total_amount": amount["visual_total_amount"], "amount_review": amount,
        "stats": {
            "boxes": len(after_lines), "legible": sum(l["legible"] for l in after_lines),
            "unreadable": sum(not l["legible"] for l in after_lines),
            "added_boxes": len(additions),
            "deleted_draft_boxes": len(dropped),
            "reused_boxes": sum(1 for x in items if x["origin"] == "reused"),
            "new_draft_boxes": sum(1 for x in items if x["origin"] == "draft"),
            "text_edited_boxes": sum(1 for x in items if x.get("text_edited")),
        },
        "review_changes": {
            "deleted_draft_line_nos": sorted(deleted),
            "image_note_deleted_line_nos": image_note_deleted,
            "text_confirm_deleted_line_nos": text_deleted,
            "text_confirm_only_deleted_line_nos": sorted(text_deleted_set - IMAGE_DELETIONS[sid]),
            "added_boxes": [{
                "line_id": x["line_id"], "text": x["text"], "bbox_px": x["bbox"],
                "anchor_line_no": x["anchor_line_no"], "where": x["where"],
                "source_note": x["source_note"],
            } for x in items if x["origin"] == "added"],
            "text_edited_boxes": [{
                "line_id": x["line_id"], "line_no": x.get("line_no"),
                "old_text": x.get("prior_text") if x["origin"] == "reused" else x.get("ocr_text"),
                "new_text": x["text"], "origin": x["origin"],
            } for x in items if x.get("text_edited")],
        },
    }


def main() -> None:
    outputs = [AMT_CSV, AMT_JSON, APPLY_AUDIT, FINAL_PLAN, EXPORT, FULL_EXPORT,
               SUMMARY, CONFIRM_EVIDENCE, TASK_MAPPING_CSV]
    for path in outputs:
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    raw_shas, raw_mtimes = {}, {}
    for kind, src in FILES.items():
        raw_shas[kind] = sha_file(src)
        raw_mtimes[kind] = datetime.fromtimestamp(src.stat().st_mtime, tz=timezone.utc).isoformat()
    # Archive copies are immutable; a resumed run verifies existing archive instead of recopying.
    if not ARCHIVE.exists():
        ARCHIVE.mkdir(parents=True, exist_ok=False)
        for kind, src in FILES.items():
            dst = ARCHIVE / src.name
            shutil.copyfile(src, dst)
            if sha_file(dst) != raw_shas[kind]:
                raise RuntimeError(f"Archive copy changed bytes: {src}")
    else:
        for kind, src in FILES.items():
            archived = ARCHIVE / src.name
            if not archived.exists() or sha_file(archived) != raw_shas[kind]:
                raise RuntimeError(f"Existing archive differs from user CSV: {archived}")
    ctx = validate_inputs()
    samples = [build_sample(ctx, sid) for sid in ctx["selected"]]
    by_sid = {s["sample_id"]: s for s in samples}
    totals = Counter()
    for s in samples:
        totals.update(s["stats"])

    settings = local_env()
    all_tasks = paged(settings, "/api/tasks/?project=4&page_size=100")
    our_ids = set(int(x) for x in ctx["task_ids"].values())
    live_tasks = {t["data"]["sample_id"]: t for t in all_tasks
                  if int(t["id"]) in our_ids and t.get("data", {}).get("sample_id") in ctx["task_ids"]}
    if (len(live_tasks) != 20 or set(live_tasks) != set(ctx["selected"])
            or any(int(live_tasks[sid]["id"]) != ctx["task_ids"][sid] for sid in ctx["selected"])):
        raise ValueError("Project 4 FB1 tasks differ from FB1 selection")
    if len(all_tasks) != 41:
        raise ValueError(f"Expected 41 project-4 tasks (21 old + 20 FB1), got {len(all_tasks)}")
    old_annotations_before = {}
    for t in all_tasks:
        tid = int(t["id"])
        if tid in our_ids:
            continue
        full_old = api(settings, "GET", f"/api/tasks/{tid}/")
        old_annotations_before[tid] = sorted(
            a["id"] for a in full_old.get("annotations", []) if not a.get("was_cancelled"))
    live_details = {}
    for sid in ctx["selected"]:
        task = api(settings, "GET", f"/api/tasks/{live_tasks[sid]['id']}/")
        meta = ctx["task_by_sid"][sid]
        if int(task["id"]) != int(meta["task_id"]):
            raise ValueError(f"Task ID mismatch for {sid}")
        data = task["data"]
        if (data.get("feedback_id") != meta["feedback_id"]
                or data.get("prediction_id") != meta["prediction_id"]
                or data.get("idempotency_key") != meta["idempotency_key"]
                or data.get("error_type") != meta["error_type"]
                or data.get("model_version") != "R0"
                or data.get("protocol_sha256") != PROTOCOL_SHA256
                or data.get("bundle_sha256") != BUNDLE_SHA256):
            raise ValueError(f"Task metadata changed for {sid}")
        existing = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(existing) > 1:
            raise ValueError(f"Task has multiple annotations: {sid}")
        if existing:
            checked_existing = reviewed_lines(task, by_sid[sid]["width"], by_sid[sid]["height"])
            if normalized(checked_existing) != normalized(by_sid[sid]["lines"]):
                raise ValueError(f"Existing annotation differs from FB1 plan: {sid}")
        if len(task.get("predictions", [])) != 1:
            raise ValueError(f"Task prediction count differs for {sid}")
        live_details[sid] = task

    annotation_ids, ls_prediction_record_ids = {}, {}
    for s in samples:
        sid = s["sample_id"]
        task = api(settings, "GET", f"/api/tasks/{s['task_id']}/")
        anns = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(anns) > 1:
            raise ValueError(f"Multiple annotations present for {sid}")
        if not anns:
            response = api(settings, "POST", f"/api/tasks/{s['task_id']}/annotations/", {"result": s["result"]})
            task = api(settings, "GET", f"/api/tasks/{s['task_id']}/")
            anns = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
            if isinstance(response, dict) and anns and response.get("id") not in (None, anns[0]["id"]):
                raise ValueError(f"POST response annotation id differs for {sid}")
        if len(anns) != 1:
            raise ValueError(f"Expected one annotation for {sid}, got {len(anns)}")
        checked = reviewed_lines(task, s["width"], s["height"])
        if normalized(checked) != normalized(s["lines"]):
            raise ValueError(f"Live annotation differs from plan for {sid}")
        annotation_ids[sid] = anns[0]["id"]
        preds = task.get("predictions", [])
        if len(preds) != 1:
            raise ValueError(f"Task prediction count differs/lost for {sid}")
        ls_prediction_record_ids[sid] = preds[0].get("id")

    exported = api(settings, "GET", "/api/projects/4/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(exported, list) or len(exported) != 41:
        raise ValueError(f"Expected 41 exported project-4 tasks (21 old + 20 FB1), got {len(exported) if isinstance(exported, list) else type(exported)}")
    export_by_task_id = {int(t["id"]): t for t in exported}
    if len(export_by_task_id) != 41:
        raise ValueError("Duplicate/missing task id in project 4 export")
    # Old R0 tasks share some sample_ids with FB1 tasks, so filter by our task ids first.
    export_by_sid = {t["data"].get("sample_id"): t for t in exported if int(t["id"]) in our_ids}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(ctx["selected"]):
        raise ValueError("FB1 task subset missing/duplicated in project 4 export")
    for tid, ann_ids in old_annotations_before.items():
        old_task = export_by_task_id.get(tid)
        if old_task is None:
            raise ValueError(f"Old task missing from export: {tid}")
        now_ids = sorted(a["id"] for a in old_task.get("annotations", []) if not a.get("was_cancelled"))
        if now_ids != ann_ids:
            raise ValueError(f"Old task annotations changed during FB1 apply: {tid}")
    export_counts = Counter()
    for s in samples:
        sid = s["sample_id"]
        task = export_by_sid[sid]
        meta = ctx["task_by_sid"][sid]
        if int(task["id"]) != int(s["task_id"]):
            raise ValueError(f"Export task ID differs for {sid}")
        data = task["data"]
        if (data.get("feedback_id") != meta["feedback_id"]
                or data.get("prediction_id") != meta["prediction_id"]
                or data.get("idempotency_key") != meta["idempotency_key"]
                or data.get("error_type") != meta["error_type"]
                or data.get("model_version") != "R0"
                or data.get("protocol_sha256") != PROTOCOL_SHA256
                or data.get("bundle_sha256") != BUNDLE_SHA256):
            raise ValueError(f"Export mapping metadata changed for {sid}")
        anns = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(anns) != 1 or anns[0]["id"] != annotation_ids[sid]:
            raise ValueError(f"Export annotation count/id differs for {sid}")
        if not task.get("predictions"):
            raise ValueError(f"Export lost prediction for {sid}")
        lines = reviewed_lines(task, s["width"], s["height"])
        if normalized(lines) != normalized(s["lines"]):
            raise ValueError(f"Export differs from plan for {sid}")
        export_counts["images"] += 1
        export_counts["boxes"] += len(lines)
        export_counts["legible"] += sum(l["legible"] for l in lines)
        export_counts["unreadable"] += sum(not l["legible"] for l in lines)

    applied_at = datetime.now(timezone.utc).isoformat()
    full_bytes = (json.dumps(exported, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    FULL_EXPORT.write_bytes(full_bytes)
    fb1_export = [export_by_sid[sid] for sid in ctx["selected"]]
    export_bytes = (json.dumps(fb1_export, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    EXPORT.write_bytes(export_bytes)

    task_mapping = [{
        "rank": i + 1, "sample_id": s["sample_id"], "task_id": s["task_id"],
        "feedback_id": s["feedback_id"], "prediction_id": s["prediction_id"],
        "idempotency_key": s["idempotency_key"], "error_type": s["error_type"],
        "origin": s["origin"], "annotation_id": annotation_ids[s["sample_id"]],
        "ls_prediction_record_id": ls_prediction_record_ids[s["sample_id"]],
        "ls_export_prediction_count": len(export_by_sid[s["sample_id"]].get("predictions", [])),
    } for i, s in enumerate(samples)]
    with TASK_MAPPING_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(task_mapping[0].keys()))
        writer.writeheader()
        writer.writerows(task_mapping)

    amount_rows = []
    for s in samples:
        a = s["amount_review"]
        amount_rows.append({
            "sample_id": s["sample_id"], "split": "train_new",
            "task_url": a["task_url"], "visual_total_amount": a["visual_total_amount"],
            "reviewer": a["reviewer"], "reviewed_at": a["reviewed_at"],
            "review_note": a["review_note"],
        })
    amt_fields = ["sample_id", "split", "task_url", "visual_total_amount", "reviewer",
                  "reviewed_at", "review_note"]
    with AMT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=amt_fields)
        writer.writeheader()
        writer.writerows(amount_rows)
    amount_audit = {
        "applied_at": applied_at,
        "filled_csv_source": str(FILES["amount"]),
        "filled_csv_sha256": raw_shas["amount"],
        "filled_csv_original_mtime_utc": raw_mtimes["amount"],
        "audit_csv_sha256": sha_file(AMT_CSV),
        "reviewer": REVIEWER,
        "reviewed_at": None,
        "time_note": "原始确认页/CSV 未记录逐条人工确认时间；reviewed_at 留空，不用文件 mtime 或服务器提交时间推算人工耗时。",
        "reviewer_source": REVIEWER_SOURCE,
        "total_rows": len(amount_rows),
        "reliable_non_null": sum(1 for r in amount_rows if r["visual_total_amount"] != "null"),
        "null_rows": sum(1 for r in amount_rows if r["visual_total_amount"] == "null"),
        "method": "A 在本地金额确认页对照原图总额区放大裁图逐张选择并确认；20/20 均为“确认金额”，无 null；0182 独立核对为 18,000（T-CASH），未照抄反馈候选 22,500。",
        "rows": [{
            "sample_id": r["sample_id"], "visual_total_amount": r["visual_total_amount"],
            "decision": by_sid[r["sample_id"]]["amount_review"]["decision"],
            "reviewer": r["reviewer"], "reviewed_at": None, "review_note": r["review_note"],
            "raw_review_note": by_sid[r["sample_id"]]["amount_review"]["raw_review_note"],
            "ai_candidate_amount": by_sid[r["sample_id"]]["amount_review"]["ai_candidate_amount"],
            "ai_confidence": by_sid[r["sample_id"]]["amount_review"]["ai_confidence"],
        } for r in amount_rows],
        "value_changes_vs_ai_candidate": [],
        "reviewer_blank_in_raw_csv": REVIEWER_SOURCE,
    }
    for r in amount_rows:
        cand = by_sid[r["sample_id"]]["amount_review"]["ai_candidate_amount"]
        if cand != r["visual_total_amount"]:
            amount_audit["value_changes_vs_ai_candidate"].append({
                "sample_id": r["sample_id"], "ai_candidate": cand,
                "human_final": r["visual_total_amount"],
                "explanation": "TOTAL SALES 22,500 − T-CASH DISC 4,500 = T-CASH 18,000；A 确认最终应付为 18,000",
            })
    AMT_JSON.write_text(json.dumps(amount_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    text_decisions = Counter(r["decision"] for r in ctx["text_map"].values())
    text_edits = []
    for (sid, ln), row in sorted(ctx["text_map"].items(),
                                 key=lambda kv: (ctx["selected"].index(kv[0][0]), kv[0][1])):
        draft = ctx["draft_by_sid"][sid]
        line = ctx["line_map"][(sid, ln)]
        base = line["ocr_text"].strip() if draft["origin"] == "new" else (line["source_text"] or "").strip()
        if row["decision"] == "确认可读" and row["final_text"] != base:
            text_edits.append({
                "sample_id": sid, "line_no": ln, "origin": draft["origin"],
                "ocr_or_prior_text": base, "final_text": row["final_text"],
                "ocr_score": line.get("ocr_score"), "note": row.get("note", ""),
            })
    text_deleted = []
    for (sid, ln), row in sorted(ctx["text_map"].items(),
                                 key=lambda kv: (ctx["selected"].index(kv[0][0]), kv[0][1])):
        if row["decision"] == "删除框":
            line = ctx["line_map"][(sid, ln)]
            text_deleted.append({
                "sample_id": sid, "line_no": ln, "source": row["source"],
                "ocr_text": line["ocr_text"], "flag_reason": line.get("flag_reason"),
                "bbox_px": line["bbox_px"],
            })
    reused_text_rows = [{
        "sample_id": sid, "line_no": ln, "decision": row["decision"],
        "prior_text": (ctx["line_map"][(sid, ln)]["source_text"] or ""),
        "final_text": row["final_text"], "final_legible": row["decision"] != "标记不可读",
        "changed": row["final_text"] != (ctx["line_map"][(sid, ln)]["source_text"] or ""),
    } for (sid, ln), row in sorted(ctx["text_map"].items())
        if ctx["draft_by_sid"][sid]["origin"] == "reused"]

    image_summary = []
    for sid in ctx["selected"]:
        row = ctx["image_map"][sid]
        s = by_sid[sid]
        image_summary.append({
            "sample_id": sid, "origin": s["origin"], "decision": row["decision"],
            "note": row["note"], "deleted_lines": sorted(IMAGE_DELETIONS[sid]),
            "added_boxes": ADDITIONS.get(sid, []),
            "prior_annotation": s["prior_annotation"],
        })
    additions_flat = [{
        "sample_id": sid, "text": a["text"], "bbox_px": a["bbox_px"],
        "anchor_line_no": a["anchor"], "where": a["where"], "source": a["source"],
        "user_confirmed": True,
    } for sid in ctx["selected"] for a in ADDITIONS.get(sid, [])]
    image_note_deleted_total = sum(len(IMAGE_DELETIONS[s]) for s in ctx["selected"])
    deleted_boxes_total = totals["deleted_draft_boxes"]
    timing_info = {
        "actual_manual_seconds": None,
        "timing_log_csv": "data/handoffs/a_fb1_timing_log_v1.csv",
        "timing_log_sha256": sha_file(TIMING_LOG),
        "timing_log_rows": 20,
        "timing_log_filled": False,
        "note": "A 在本地 HTML 确认页批量填写三份表，未逐图记录真实起止/暂停时间；前瞻计时模板 20 条保持空白，"
                "未知留空、不估算、不倒填。C 的 20 条服务器提交跨 0.631353 秒是系统提交时间，不是人工标注耗时，不据此推算效率。",
    }

    apply_audit = {
        "applied_at": applied_at, "project_id": 4,
        "runtime": "local-gpu-v1", "model_version": "R0",
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": SELECTION_SHA256,
        "raw_filled_csvs": {
            k: {"source": str(FILES[k]), "sha256": raw_shas[k],
                "original_mtime_utc": raw_mtimes[k],
                "original_mtime_note": "仅归档文件时间戳，非人工耗时",
                "archived_copy": str(ARCHIVE / FILES[k].name)}
            for k in FILES},
        "reviewer_source": REVIEWER_SOURCE,
        "export_sha256": sha_file(EXPORT),
        "full_project4_export_sha256": sha_file(FULL_EXPORT),
        "full_project4_export_task_count": len(exported),
        "project4_task_mapping_csv_sha256": sha_file(TASK_MAPPING_CSV),
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "new_rows": sum(1 for (sid, _) in ctx["text_map"] if ctx["draft_by_sid"][sid]["origin"] == "new"),
            "reused_rows": len(reused_text_rows),
            "edited_rows": text_edits, "deleted_rows": text_deleted,
            "reused_rows_detail": reused_text_rows,
        },
        "image_check": image_summary,
        "additions": additions_flat,
        "deleted_boxes_total": deleted_boxes_total,
        "image_note_deleted_boxes_total": image_note_deleted_total,
        "text_confirm_only_deleted_boxes_total": deleted_boxes_total - image_note_deleted_total,
        "missing_hints_not_added": ctx["missing_not_added"],
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewed_at": None,
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "values": {r["sample_id"]: r["visual_total_amount"] for r in amount_rows},
            "value_changes_vs_ai_candidate": amount_audit["value_changes_vs_ai_candidate"],
        },
        "task_mapping": task_mapping,
        "per_sample": {s["sample_id"]: {
            "task_id": s["task_id"], "feedback_id": s["feedback_id"],
            "prediction_id": s["prediction_id"], "origin": s["origin"],
            "annotation_id": annotation_ids[s["sample_id"]],
            "stats": s["stats"], "total_amount": s["total_amount"],
            "dropped": s["dropped"], "additions": s["additions"],
            "review_changes": s["review_changes"], "lines": s["lines"],
        } for s in samples},
    }
    APPLY_AUDIT.write_text(json.dumps(apply_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    final_plan = {
        "kind": "a_fb1_final_plan_v1", "applied_at": applied_at, "project_id": 4,
        "runtime": "local-gpu-v1", "model_version": "R0",
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "selection_sha256": SELECTION_SHA256, "parent_intended": "ds-r0-v1",
        "raw_filled_csvs": {k: {"sha256": raw_shas[k], "source": str(FILES[k]),
                                "archived_copy": str(ARCHIVE / FILES[k].name)} for k in FILES},
        "export_sha256": sha_file(EXPORT),
        "full_project4_export_sha256": sha_file(FULL_EXPORT),
        "task_mapping": task_mapping,
        "timing": timing_info,
        "missing_hints_not_added": ctx["missing_not_added"],
        "samples": [{
            "sample_id": s["sample_id"], "task_id": s["task_id"],
            "feedback_id": s["feedback_id"], "prediction_id": s["prediction_id"],
            "idempotency_key": s["idempotency_key"], "error_type": s["error_type"],
            "origin": s["origin"], "annotation_id": annotation_ids[s["sample_id"]],
            "width": s["width"], "height": s["height"],
            "total_amount": s["total_amount"], "amount_review": s["amount_review"],
            "stats": s["stats"], "lines": s["lines"], "line_meta": s["line_meta"],
            "dropped": s["dropped"], "additions": s["additions"],
            "prior_annotation": s["prior_annotation"],
            "review_changes": s["review_changes"],
        } for s in samples],
    }
    FINAL_PLAN.write_text(json.dumps(final_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    origin_stats = {}
    for origin in ("new", "reused"):
        subset = [s for s in samples if s["origin"] == origin]
        origin_stats[origin] = {
            "samples": len(subset),
            "boxes": sum(s["stats"]["boxes"] for s in subset),
            "legible": sum(s["stats"]["legible"] for s in subset),
            "unreadable": sum(s["stats"]["unreadable"] for s in subset),
            "added_boxes": sum(s["stats"]["added_boxes"] for s in subset),
            "deleted_draft_boxes": sum(s["stats"]["deleted_draft_boxes"] for s in subset),
        }
    summary = {
        "kind": "A_fb1_review_export_summary_v1",
        "dataset_branch": "FB", "round": 1, "project_id": 4,
        "runtime": "local-gpu-v1", "model_version": "R0",
        "selection_sha256": SELECTION_SHA256,
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "parent_intended": "ds-r0-v1",
        "export_sha256": sha_file(EXPORT),
        "full_project4_export_sha256": sha_file(FULL_EXPORT),
        "full_project4_export_task_count": len(exported),
        "counts": {k: export_counts[k] for k in ("images", "boxes", "legible", "unreadable")},
        "origin_counts": {"new": origin_stats["new"]["samples"], "reused": origin_stats["reused"]["samples"]},
        "origin_stats": origin_stats,
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": (
            f"FB1 20 张（12 新图 + 8 复用重叠图）的框与文字以原图为最终依据："
            f"PaddleOCR 预标注草稿的 78 条不确定行 + 2 条复用反馈行经 A 在确认页逐条确认/删除，"
            f"20 张整图叠加检查与文字确认页共删除 {deleted_boxes_total} 个噪声多余框"
            f"（整图备注列明 {image_note_deleted_total} 行，文字确认页额外删除 0214 的 2 行），"
            f"按 A 明确备注补 {len(additions_flat)} 个漏框（并改正/确认若干文字），"
            f"最终 FB1 20 图共 {totals['boxes']} 个框；"
            f"总额 20/20 由 A 独立确认；高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证。"
        ),
        "amount_review_complete": True,
        "amount_review": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": None, "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "value_changes_vs_ai_candidate": amount_audit["value_changes_vs_ai_candidate"],
            "note": "20/20 由 A 在金额确认页对照总额区放大裁图逐张确认，无 null；0182 独立核对确认 18,000（T-CASH），未采用反馈候选 22,500。",
        },
        "human_confirmation": {
            "source_csvs": {k: {"source": str(FILES[k]), "sha256": raw_shas[k],
                                "archived_copy": str(ARCHIVE / FILES[k].name)} for k in FILES},
            "text_rows": len(ctx["text_map"]), "text_decisions": dict(text_decisions),
            "text_deleted_rows": len(text_deleted), "text_edited_rows": len(text_edits),
            "text_edited_detail": text_edits,
            "reused_text_rows": reused_text_rows,
            "image_check_rows": len(image_summary),
            "image_passed": [r["sample_id"] for r in image_summary if r["decision"] in {"通过", "复用通过"}],
            "image_needs_fix": [r["sample_id"] for r in image_summary if r["decision"] == "需修正"],
            "additions": additions_flat,
            "image_deleted_boxes_total": deleted_boxes_total,
            "image_note_deleted_boxes_total": image_note_deleted_total,
            "text_confirm_only_deleted_boxes_total": deleted_boxes_total - image_note_deleted_total,
            "missing_hints_not_added": ctx["missing_not_added"],
            "reviewer_source": REVIEWER_SOURCE,
        },
        "task_mapping": task_mapping,
        "task_mapping_csv": {
            "path": "docs/evidence/A_fb1_task_mapping_v1.csv",
            "sha256": sha_file(TASK_MAPPING_CSV), "rows": len(task_mapping),
        },
        "timing": timing_info,
        "per_sample_counts": {s["sample_id"]: s["stats"] for s in samples},
        "note": (
            "项目 4 的 20 个 FB1 任务经公开 API 写入最终人工标注并导出回读核对；旧 21 个任务未改动；"
            "受控导出保留 prediction_id、feedback_id 与 Label Studio task_id 对应关系；"
            "8 个重叠复用样本沿用 RD1/RD2 既有框（仅按 A 确认补充数量 1 框、更新 0244 一行文字），未并入其他未入选标签。"
        ),
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    confirm_evidence = {
        "kind": "A_fb1_human_confirmation_v1", "created_at": applied_at,
        "project_id": 4, "runtime": "local-gpu-v1", "model_version": "R0",
        "selection_sha256": SELECTION_SHA256,
        "protocol_sha256": PROTOCOL_SHA256, "bundle_sha256": BUNDLE_SHA256,
        "source_csvs": summary["human_confirmation"]["source_csvs"],
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "new_rows": summary["human_confirmation"]["text_rows"] - len(reused_text_rows),
            "reused_rows": reused_text_rows,
            "edited_rows": text_edits, "deleted_rows": len(text_deleted),
            "reviewed_at": None,
        },
        "image_check": {
            "rows": len(image_summary),
            "passed": summary["human_confirmation"]["image_passed"],
            "needs_fix": summary["human_confirmation"]["image_needs_fix"],
            "total_extra_boxes_deleted": deleted_boxes_total,
            "added_boxes": additions_flat,
            "missing_hints_not_added": ctx["missing_not_added"],
        },
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": None,
            "audit_csv": "data/audits/a_fb1_amount_review_v1.csv",
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "value_changes_vs_ai_candidate": amount_audit["value_changes_vs_ai_candidate"],
        },
        "task_mapping": task_mapping,
        "reviewer_source": REVIEWER_SOURCE,
        "timing": timing_info,
        "final_counts": summary["counts"],
        "note": "所有最终文字/框/可读性以项目 4 FB1 20 个任务最终导出与私有最终计划为准；原始用户 CSV 归档副本未修改；未伪造人工确认或人工耗时。",
    }
    CONFIRM_EVIDENCE.write_text(json.dumps(confirm_evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "export": str(EXPORT), "export_sha256": summary["export_sha256"],
        "full_export": str(FULL_EXPORT), "full_export_sha256": summary["full_project4_export_sha256"],
        "counts": summary["counts"], "origin_stats": origin_stats,
        "text_decisions": dict(text_decisions), "text_deleted_rows": len(text_deleted),
        "text_edited_rows": len(text_edits), "additions": len(additions_flat),
        "deleted_boxes_total": deleted_boxes_total,
        "amounts_reliable": amount_audit["reliable_non_null"],
        "amount_changes": amount_audit["value_changes_vs_ai_candidate"],
        "final_plan": str(FINAL_PLAN),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
