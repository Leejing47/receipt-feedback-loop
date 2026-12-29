"""Apply A's filled RD3 confirmation CSVs to Label Studio project 9 and export/audit.

Inputs are the three user-filled CSVs at workspace root (never modified).
Outputs refuse to overwrite: private final plan/export/audit, tracked evidence.
"""

from __future__ import annotations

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
DRAFT = ROOT / "data/handoffs/a_rd3_ai_draft_plan.json"
REVIEW = ROOT / "data/handoffs/a_rd3_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
SELECTION = ROOT / "docs/data/RD3_selection.json"
TEXT_TEMPLATE = ROOT / "data/audits/a_rd3_text_confirm_v1.csv"
AMT_CONFIRM = ROOT / "data/audits/a_rd3_amount_confirm_v1.csv"
AMT_BLIND = ROOT / "data/audits/a_rd3_amount_review_blind_v1.csv"
ARCHIVE = ROOT / "data/handoffs/received_from_user/rd3_confirm_20261227"
FINAL_PLAN = ROOT / "data/handoffs/a_rd3_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_rd3_review_export_final_v1.json"
AMT_CSV = ROOT / "data/audits/a_rd3_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_rd3_amount_apply_v1.json"
APPLY_AUDIT = ROOT / "data/audits/a_rd3_review_apply_v1.json"
SUMMARY = ROOT / "docs/evidence/A_rd3_review_export_summary_v1.json"
CONFIRM_EVIDENCE = ROOT / "docs/evidence/A_rd3_human_confirmation_v1.json"
TASK_MAPPING_CSV = ROOT / "docs/evidence/A_rd3_task_mapping_v1.csv"
TIMING_LOG = ROOT / "data/handoffs/a_rd3_timing_log_v1.csv"
PRIOR_FB1 = ROOT / "data/snapshots/ds-fb1-v1/annotations/cord_train_0037.json"
FILES = {
    "text": BASE / "a_rd3_text_confirm_v1_filled.csv",
    "image": BASE / "a_rd3_image_check_v1_filled.csv",
    "amount": BASE / "a_rd3_amount_confirm_v1_filled.csv",
}
EXPECTED_COLUMNS = {
    "text": ["rank", "sample_id", "line_no", "bbox_px", "ocr_text", "ocr_score",
             "flag_reason", "decision", "final_text", "note", "reviewer", "reviewed_at"],
    "image": ["sample_id", "decision", "note", "reviewer", "reviewed_at"],
    "amount": ["rank", "sample_id", "decision", "final_amount", "review_note",
               "reviewer", "reviewed_at", "ai_candidate_amount", "ai_confidence"],
}
TEXT_TEMPLATE_SHARED = ["rank", "sample_id", "line_no", "bbox_px", "ocr_text",
                        "ocr_score", "flag_reason"]
REVIEWER = "陈泳锟"
REUSE_SID = "cord_train_0037"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")

# Image-check notes, transcribed to explicit line sets (validated against notes below).
IMAGE_DELETIONS = {
    "cord_train_0603": {1, 2, 3, 28, 29},
    "cord_train_0579": {1, 2},
    "cord_train_0241": set(),
    "cord_train_0783": {1, 2, 3, 13, 14},
    "cord_train_0509": {1, 2, 3, 4},
    "cord_train_0660": set(),
    "cord_train_0671": set(),
    "cord_train_0191": {35},
    "cord_train_0400": {1, 2, 3, 28},
    "cord_train_0450": {1, 13, 14, 15, 16},
    "cord_train_0725": {1, 2, 3},
    "cord_train_0506": set(range(1, 10)),
    "cord_train_0574": {1, 2, 3, 4, 5, 6, 29, 30, 35},
    "cord_train_0503": {1, 19, 20},
    "cord_train_0795": set(range(1, 10)) | {17},
    "cord_train_0304": {1},
    "cord_train_0324": {1, 2},
    "cord_train_0454": {1},
    "cord_train_0037": set(),
    "cord_train_0630": set(),
}
NOTE_MUST_CONTAIN = {
    "cord_train_0603": ["1，2，3", "28", "29", "多余"],
    "cord_train_0579": ["1和2多余", "4的左边", "1没有框"],
    "cord_train_0241": ["8和11的左边", "14的右边", "1都没有框"],
    "cord_train_0783": ["1到3", "13", "14", "多余"],
    "cord_train_0509": ["1到4", "多余"],
    "cord_train_0660": [],
    "cord_train_0671": [],
    "cord_train_0191": ["35", "多余"],
    "cord_train_0400": ["1到3", "28", "多余"],
    "cord_train_0450": ["1和13到16", "多余", "12右边", "0没有框"],
    "cord_train_0725": ["1到3", "多余"],
    "cord_train_0506": ["1到9", "多余"],
    "cord_train_0574": ["1到6", "29", "30", "35", "多余", "43.636", "只框了43"],
    "cord_train_0503": ["1", "19", "20", "多余"],
    "cord_train_0795": ["1到9", "17", "多余", "16那个的右边", "Z没有框"],
    "cord_train_0304": ["1多余"],
    "cord_train_0324": ["1", "2", "多余"],
    "cord_train_0454": ["1多余"],
    "cord_train_0037": [],
    "cord_train_0630": ["TOTAL", "574,255", "没有框"],
}
PASSED_IMAGES = {"cord_train_0660", "cord_train_0671", "cord_train_0037"}

ADDITIONS = {
    "cord_train_0579": [{
        "bbox_px": [90, 404, 100, 422], "text": "1", "anchor": 4, "where": "before",
        "source": "整图检查备注：4 的左边有一个 1 没有框；放大裁图 OCR 与像素连通域 [93,406,97,421] 定位 bbox",
    }],
    "cord_train_0241": [{
        "bbox_px": [68, 352, 80, 370], "text": "1", "anchor": 8, "where": "before",
        "source": "整图检查备注：8 的左边有一个 1 没有框；放大裁图 OCR 检出 [68,352,79,370] 与像素连通域定位 bbox",
    }, {
        "bbox_px": [68, 377, 80, 395], "text": "1", "anchor": 11, "where": "before",
        "source": "整图检查备注：11 的左边有一个 1 没有框；放大裁图与像素连通域 [72,378,76,395] 定位 bbox",
    }, {
        "bbox_px": [452, 497, 462, 515], "text": "1", "anchor": 14, "where": "after",
        "source": "整图检查备注：14 的右边有一个 1 没有框；放大裁图与像素连通域 [455,499,459,514] 定位 bbox",
    }],
    "cord_train_0450": [{
        "bbox_px": [1580, 2040, 1637, 2137], "text": "0", "anchor": 12, "where": "after",
        "source": "整图检查备注：12 右边有一个 0 没有框；放大 OCR 与像素连通域 [1586,2043,1631,2133] 定位 bbox",
    }],
    "cord_train_0795": [{
        "bbox_px": [795, 2678, 848, 2758], "text": "Z", "anchor": 16, "where": "after",
        "source": "整图检查备注：16 那个的右边有一个 Z 没有框；放大裁图 OCR 读整行为 TAX 10.00 Z（框至 x=888），像素定位右侧 Z 位于 x≈800-840,y≈2685-2750，补框",
    }],
    "cord_train_0630": [{
        "bbox_px": [534, 786, 700, 826], "text": "574,255", "anchor": 22, "where": "after",
        "source": "整图检查备注：TOTAL 的右边的 574,255 没有框；像素与放大 OCR 确认 TOTAL 行在 y790-821 另有独立金额 574,255（下方 y836-888 的 L23 为 Master 行已有金额），定位 bbox",
    }],
}

AUTO_BOX_EDITS = {
    ("cord_train_0574", 10): {
        "bbox_px": [890, 1620, 1066, 1680], "text": "43.636",
        "expected_old_bbox": [892, 1623, 959, 1672], "expected_old_text": "43",
        "source": "整图检查备注：43.636 的左边同一行还有一个 43.636，图中只框了 43；放大 OCR 与像素核对该左侧实例完整为 43.636，扩展原框并更新文本",
    },
}

EXPECTED_FINAL = {"images": 20, "boxes": 353, "legible": 346, "unreadable": 7}
EXPECTED_TEXT_DECISIONS = {"确认可读": 127, "删除框": 57, "标记不可读": 7}
EXPECTED_ADDITIONS = 7
EXPECTED_DROPPED = 67


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def read_csv_checked(path: Path, kind: str) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != EXPECTED_COLUMNS[kind]:
            raise ValueError(f"Unexpected {kind} CSV columns: {reader.fieldnames}")
        return list(reader)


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
    if sha_bytes(selection_bytes) != "17a64ef3625d22fcceff64e4dfa09c93c294cbfc2f39c428bb2dcee2004ee375":
        raise ValueError("RD3 selection bytes changed")
    if review["selection_sha256"] != sha_bytes(selection_bytes) or len(selected) != 20:
        raise ValueError("RD3 selection hash/order mismatch")
    if review["project_id"] != 9 or review["parent_snapshot"] != "ds-rd2-v1" \
            or review["reuse_from_fb1"] != REUSE_SID:
        raise ValueError("RD3 review plan metadata changed")
    task_ids = {x["sample_id"]: x["task_id"] for x in review["tasks"]}
    draft_doc = json.loads(DRAFT.read_text(encoding="utf-8"))
    draft = draft_doc["samples"]
    if [s["sample_id"] for s in draft] != selected:
        raise ValueError("Draft order differs from RD3 selection")
    if len(task_ids) != 20 or set(task_ids) != set(selected) \
            or set(task_ids.values()) != set(range(254, 274)):
        raise ValueError("Review plan task mismatch")
    draft_by_sid = {s["sample_id"]: s for s in draft}
    for sid in selected:
        origin = draft_by_sid[sid].get("draft_origin")
        expected_origin = "reused_ds-fb1-v1" if sid == REUSE_SID else "paddleocr_cpu_3.2.0"
        if origin != expected_origin:
            raise ValueError(f"Unexpected draft origin for {sid}: {origin!r}")
        if draft_by_sid[sid]["task_id"] != task_ids[sid]:
            raise ValueError(f"Draft task id mismatch for {sid}")

    text_rows = read_csv_checked(FILES["text"], "text")
    image_rows = read_csv_checked(FILES["image"], "image")
    amount_rows = read_csv_checked(FILES["amount"], "amount")
    if len(text_rows) != 191 or len(image_rows) != 20 or len(amount_rows) != 20:
        raise ValueError("Unexpected filled CSV row counts")
    if [r["sample_id"] for r in image_rows] != selected or [r["sample_id"] for r in amount_rows] != selected:
        raise ValueError("Image/amount filled CSV order differs from RD3 selection")
    if [int(r["rank"]) for r in text_rows] != list(range(1, 192)):
        raise ValueError("Text confirmation ranks are not 1..191")
    if [int(r["rank"]) for r in amount_rows] != list(range(1, 21)):
        raise ValueError("Amount confirmation ranks are not 1..20")
    for kind in ("text", "image", "amount"):
        rows = {"text": text_rows, "image": image_rows, "amount": amount_rows}[kind]
        if any(r["reviewer"].strip() for r in rows):
            raise ValueError(f"Expected blank reviewer column in raw {kind} CSV (recorded separately)")
        if any(not r["reviewed_at"].strip() for r in rows):
            raise ValueError(f"Missing reviewed_at in {kind} CSV")
    if any(r["note"].strip() for r in text_rows):
        raise ValueError("Unexpected non-empty note in raw text CSV")
    if any(r["review_note"].strip() for r in amount_rows):
        raise ValueError("Unexpected non-empty review_note in raw amount CSV")

    line_map = {(s["sample_id"], l["line_no"]): l for s in draft for l in s["lines"]}
    uncertain_keys = [(s["sample_id"], l["line_no"]) for s in draft
                      for l in s["lines"] if l["status"] == "uncertain"]
    text_template = read_csv(TEXT_TEMPLATE)
    if len(text_template) != len(uncertain_keys):
        raise ValueError("Text template row count changed")
    template_keys = [(r["sample_id"], int(r["line_no"])) for r in text_template]
    if template_keys != uncertain_keys:
        raise ValueError("Text template order differs from draft uncertain rows")
    text_map: dict[tuple[str, int], dict] = {}
    for template_row, row in zip(text_template, text_rows):
        if any(template_row[k] != row[k] for k in TEXT_TEMPLATE_SHARED):
            raise ValueError(f"Filled text identity differs from template at rank {row['rank']}")
        key = (row["sample_id"], int(row["line_no"]))
        if key in text_map or key not in line_map or line_map[key]["status"] != "uncertain":
            raise ValueError(f"Unexpected/duplicate text row {key}")
        line = line_map[key]
        if row["bbox_px"] != ",".join(map(str, line["bbox_px"])) or row["ocr_text"] != line["ocr_text"]:
            raise ValueError(f"Text CSV OCR/bbox mismatch with draft at {key}")
        decision = row["decision"].strip()
        if decision not in {"确认可读", "删除框", "标记不可读"}:
            raise ValueError(f"Bad text decision at {key}: {decision!r}")
        final = row["final_text"].strip()
        if (decision == "确认可读") != bool(final):
            raise ValueError(f"Text/legibility mismatch at {key}")
        if any(ch in final for ch in "\t\n\r") or any(not (32 <= ord(ch) < 127) for ch in final):
            raise ValueError(f"Non-ASCII/control character in final text at {key}: {final!r}")
        text_map[key] = {**row, "decision": decision, "final_text": final}
    if set(text_map) != set(uncertain_keys):
        raise ValueError(f"Text confirmation covers {len(text_map)} of {len(uncertain_keys)} uncertain rows")

    # Prior ds-fb1-v1 truth for cord_train_0037: confirm the reused draft lines match byte identity.
    prior_doc = json.loads(PRIOR_FB1.read_text(encoding="utf-8"))
    prior_by_id = {l["line_id"]: l for l in prior_doc["lines"]}
    if len(prior_doc["lines"]) != 12 or len(prior_by_id) != 12:
        raise ValueError("ds-fb1-v1 cord_train_0037 annotation changed")
    prior_amount = str(prior_doc["total_amount"])
    if prior_amount != "13500":
        raise ValueError("ds-fb1-v1 cord_train_0037 total_amount changed")
    reused_ids = set()
    for line in draft_by_sid[REUSE_SID]["lines"]:
        if line["status"] != "uncertain":
            raise ValueError("Reused 0037 draft line must be queued for A recheck")
        pid = line.get("fb1_line_id")
        if pid not in prior_by_id or pid in reused_ids:
            raise ValueError(f"Reused 0037 line id missing/duplicate: {pid!r}")
        prior_line = prior_by_id[pid]
        if prior_line["bbox"] != line["bbox_px"] or prior_line["text"] != line["ocr_text"] \
                or prior_line["legible"] is not True:
            raise ValueError(f"Reused 0037 draft differs from ds-fb1-v1 at {pid}")
        reused_ids.add(pid)
    if reused_ids != set(prior_by_id):
        raise ValueError("Reused 0037 line set differs from ds-fb1-v1")
    for ln in range(1, 13):
        row = text_map.get((REUSE_SID, ln))
        if row is None or row["decision"] != "确认可读":
            raise ValueError(f"Expected all reused 0037 lines confirmed readable, got {row and row['decision']}")

    additions_by_sid = {sid: [dict(a) for a in ADDITIONS.get(sid, [])] for sid in selected}
    image_map = {r["sample_id"]: r for r in image_rows}
    if set(IMAGE_DELETIONS) != set(selected) or set(NOTE_MUST_CONTAIN) != set(selected):
        raise ValueError("Image deletion/note table sample set mismatch")
    for sid in selected:
        row = image_map[sid]
        decision, note = row["decision"].strip(), row["note"].strip()
        if decision not in {"通过", "需修正"}:
            raise ValueError(f"Bad image decision for {sid}: {decision!r}")
        for token in NOTE_MUST_CONTAIN[sid]:
            if token not in note:
                raise ValueError(f"Image note missing expected token {token!r} for {sid}: {note!r}")
        dels = IMAGE_DELETIONS[sid]
        has_box_edit = any(k[0] == sid for k in AUTO_BOX_EDITS)
        if decision == "通过":
            if sid not in PASSED_IMAGES or note or dels or additions_by_sid[sid] or has_box_edit:
                raise ValueError(f"Pass image has edits/additions: {sid}")
        else:
            if sid in PASSED_IMAGES or not note:
                raise ValueError(f"Needs-fix image without note or marked pass: {sid}")
            if not (dels or additions_by_sid[sid] or has_box_edit):
                raise ValueError(f"Needs-fix image without concrete edits: {sid}")
        max_line = max(l["line_no"] for l in draft_by_sid[sid]["lines"])
        if any(n < 1 or n > max_line for n in dels):
            raise ValueError(f"Deletion line out of range for {sid}")
        line_nos = {l["line_no"] for l in draft_by_sid[sid]["lines"]}
        for add in additions_by_sid[sid]:
            if add["anchor"] in dels or add["anchor"] not in line_nos:
                raise ValueError(f"Addition anchor is missing/deleted for {sid}")
            if add["where"] not in {"before", "after"}:
                raise ValueError(f"Bad addition anchor side for {sid}")
            text = add["text"]
            if not text or any(not (32 <= ord(ch) < 127) for ch in text):
                raise ValueError(f"Bad addition text for {sid}: {text!r}")
            if not add.get("source"):
                raise ValueError(f"Addition lacks source note for {sid}")
    if set(ADDITIONS) != {"cord_train_0579", "cord_train_0241", "cord_train_0450",
                          "cord_train_0795", "cord_train_0630"}:
        raise ValueError("Unexpected addition sample set")
    for (sid, ln), edit in AUTO_BOX_EDITS.items():
        line = line_map.get((sid, ln))
        if line is None or line["status"] != "auto" or sid in PASSED_IMAGES:
            raise ValueError(f"Auto box edit target invalid: {sid} L{ln}")
        if line["bbox_px"] != edit["expected_old_bbox"] or line["ocr_text"].strip() != edit["expected_old_text"]:
            raise ValueError(f"Auto box edit precondition changed: {sid} L{ln}")
        nb = edit["bbox_px"]
        ob = edit["expected_old_bbox"]
        if not (nb[0] <= ob[0] and nb[1] <= ob[1] and nb[2] >= ob[2] and nb[3] >= ob[3]):
            raise ValueError(f"Auto box edit does not expand old box: {sid} L{ln}")
        if any(not (32 <= ord(ch) < 127) for ch in edit["text"]):
            raise ValueError(f"Bad auto box edit text: {sid} L{ln}")

    confirm = {r["sample_id"]: r for r in read_csv(AMT_CONFIRM)}
    blind = {r["sample_id"]: r for r in read_csv(AMT_BLIND)}
    if [r["sample_id"] for r in read_csv(AMT_CONFIRM)] != selected or set(blind) != set(selected):
        raise ValueError("Amount template/blind sample set differs")
    amount_map: dict[str, dict] = {}
    for row in amount_rows:
        sid = row["sample_id"]
        c = confirm[sid]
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
        if c["ai_confidence"] == "需你判":
            shown_candidate = c["ai_alt_amount"].strip()
            candidate_source = "ai_alt_amount(需你判候选)"
        else:
            shown_candidate = c["ai_candidate_amount"].strip()
            candidate_source = "ai_candidate_amount"
        if row["ai_candidate_amount"].strip() != shown_candidate \
                or row["ai_confidence"].strip() != c["ai_confidence"].strip():
            raise ValueError(f"Filled amount AI candidate/confidence differs from template for {sid}")
        if c["task_url"] != blind[sid]["task_url"]:
            raise ValueError(f"Amount task URL mismatch for {sid}")
        amount_map[sid] = {
            "sample_id": sid, "visual_total_amount": final, "decision": decision,
            "reviewer": REVIEWER, "reviewed_at": row["reviewed_at"].strip(),
            "review_note": row["review_note"].strip() or c["ai_evidence_line"],
            "task_url": c["task_url"], "shown_candidate_amount": shown_candidate,
            "ai_candidate_source": candidate_source,
            "ai_confidence": c["ai_confidence"],
            "ai_evidence_line": c["ai_evidence_line"],
            "raw_review_note": row["review_note"].strip(),
        }
    if sum(1 for a in amount_map.values() if a["visual_total_amount"] != "null") != 20:
        raise ValueError("Expected 20/20 reliable non-null RD3 amounts")
    if len({a["reviewed_at"] for a in amount_map.values()}) != 1:
        raise ValueError("Amount reviewed_at not uniform")
    return {
        "selected": selected, "selection_sha256": sha_bytes(selection_bytes),
        "selection_json": selection, "protocol_sha256": review["protocol_sha256"],
        "review": review, "task_ids": task_ids,
        "draft_by_sid": draft_by_sid, "line_map": line_map, "text_map": text_map,
        "image_map": image_map, "additions_by_sid": additions_by_sid,
        "amount_map": amount_map, "text_rows": text_rows,
        "prior_fb1": {"annotation_sha256": sha_file(PRIOR_FB1), "total_amount": prior_amount,
                      "line_ids": [l["line_id"] for l in prior_doc["lines"]],
                      "lines_by_id": prior_by_id},
    }


def build_sample(ctx: dict, sid: str) -> dict:
    task_id = ctx["task_ids"][sid]
    draft = ctx["draft_by_sid"][sid]
    width, height = draft["width"], draft["height"]
    reuse = draft["draft_origin"] == "reused_ds-fb1-v1"
    image_path = IMAGES / f"{sid}.png"
    with Image.open(image_path) as im:
        if im.size != (width, height):
            raise ValueError(f"Image size differs from draft for {sid}")
    image_deletions = IMAGE_DELETIONS[sid]
    additions = ctx["additions_by_sid"][sid]
    text_map = ctx["text_map"]
    items, dropped, added_used = [], [], set()
    lines_by_no = {l["line_no"]: l for l in draft["lines"]}
    text_deleted = {ln for (s, ln), r in text_map.items()
                    if s == sid and r["decision"] == "删除框"}
    deleted = image_deletions | text_deleted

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
                idx = additions.index(add) + 1
                add_new(add, idx)
                added_used.add(idx)
            line = lines_by_no[ln]
            if line["status"] == "uncertain":
                row = text_map[(sid, ln)]
                if row["decision"] not in {"确认可读", "标记不可读"}:
                    raise ValueError(f"Kept uncertain line has bad decision: {sid} L{ln}")
                legible = row["decision"] == "确认可读"
                text = row["final_text"] if legible else ""
                rid = line["fb1_line_id"] if reuse else hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                items.append({"line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                              "legible": legible,
                              "origin": "reused_fb1_rechecked" if reuse else "draft",
                              "line_no": ln, "draft_status": "uncertain",
                              "text_confirm_decision": row["decision"],
                              "fb1_line_id": line.get("fb1_line_id"),
                              "draft_line_id": line.get("line_id"),
                              "override_note": None, "bbox_expanded": False})
            else:
                bbox = list(line["bbox_px"])
                text = line["ocr_text"].strip()
                override_note = None
                bbox_expanded = False
                if (sid, ln) in AUTO_BOX_EDITS:
                    edit = AUTO_BOX_EDITS[(sid, ln)]
                    bbox = list(edit["bbox_px"])
                    text = edit["text"]
                    override_note = edit["source"]
                    bbox_expanded = True
                rid = hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                items.append({"line_id": rid, "bbox": bbox, "text": text, "legible": True,
                              "origin": "draft", "line_no": ln, "draft_status": "auto",
                              "draft_line_id": line.get("line_id"),
                              "override_note": override_note, "bbox_expanded": bbox_expanded})
            for add in after:
                idx = additions.index(add) + 1
                add_new(add, idx)
                added_used.add(idx)
        if ln in deleted:
            line = lines_by_no[ln]
            row = text_map.get((sid, ln))
            dropped.append({
                "line_no": ln,
                "reason": "image_check_extra" if ln in image_deletions else "text_confirm_delete_box",
                "draft_status": line["status"],
                "text_confirm_decision": row["decision"] if row else None,
                "ocr_text": line["ocr_text"],
                "bbox_px": line["bbox_px"],
            })
    if added_used != set(range(1, len(additions) + 1)):
        raise ValueError(f"Not all additions inserted for {sid}: {added_used}")

    seen_ids, seen_boxes = set(), set()
    for item in items:
        b = item["bbox"]
        if item["line_id"] in seen_ids:
            raise ValueError(f"Duplicate line_id in {sid}: {item['line_id']}")
        seen_ids.add(item["line_id"])
        if not (0 <= b[0] < b[2] <= width and 0 <= b[1] < b[3] <= height):
            raise ValueError(f"Out-of-bounds box in {sid}: {b}")
        if tuple(b) in seen_boxes:
            raise ValueError(f"Duplicate bbox in {sid}: {b}")
        seen_boxes.add(tuple(b))
        if item["legible"] and not item["text"]:
            raise ValueError(f"Readable line without text in {sid}")
        if not item["legible"] and item["text"]:
            raise ValueError(f"Unreadable line with text in {sid}")
        if any(not (32 <= ord(ch) < 127) for ch in item["text"]):
            raise ValueError(f"Non-ASCII text in {sid}: {item['text']!r}")
    for item in items:
        if item["origin"] != "added" and not item.get("bbox_expanded"):
            continue
        b = item["bbox"]
        for other in items:
            if other is item:
                continue
            o = other["bbox"]
            if b[0] < o[2] and b[2] > o[0] and b[1] < o[3] and b[3] > o[1]:
                raise ValueError(f"Added/expanded box overlaps existing box in {sid}: {b} vs {o}")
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
        "draft_origin": draft["draft_origin"],
        "result": result, "lines": after, "line_meta": items, "dropped": dropped,
        "additions": additions, "total_amount": amount["visual_total_amount"],
        "amount_review": amount,
        "stats": {"boxes": len(after), "legible": sum(l["legible"] for l in after),
                  "unreadable": sum(not l["legible"] for l in after)},
    }


def main() -> None:
    outputs = [AMT_CSV, AMT_JSON, APPLY_AUDIT, FINAL_PLAN, EXPORT,
               SUMMARY, CONFIRM_EVIDENCE, TASK_MAPPING_CSV]
    for path in outputs:
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    raw_meta = {}
    for kind, src in FILES.items():
        raw_shas = sha_file(src)
        dst = ARCHIVE / src.name
        if dst.exists():
            if sha_file(dst) != raw_shas:
                raise RuntimeError(f"Existing archive copy differs from source: {dst}")
        else:
            shutil.copyfile(src, dst)
            if sha_file(dst) != raw_shas:
                raise RuntimeError(f"Archive copy changed bytes: {src}")
        raw_meta[kind] = {
            "source": str(src), "sha256": raw_shas, "bytes": src.stat().st_size,
            "rows": len(read_csv(src)), "archived_copy": str(dst),
        }
    ctx = validate_inputs()
    samples = [build_sample(ctx, sid) for sid in ctx["selected"]]
    by_sid = {s["sample_id"]: s for s in samples}
    totals = Counter()
    for s in samples:
        totals.update(s["stats"])
    if dict(totals) != {"boxes": EXPECTED_FINAL["boxes"], "legible": EXPECTED_FINAL["legible"],
                        "unreadable": EXPECTED_FINAL["unreadable"]}:
        raise ValueError(f"Unexpected final counts: {dict(totals)}")
    dropped_total = sum(len(s["dropped"]) for s in samples)
    additions_total = sum(len(s["additions"]) for s in samples)
    if dropped_total != EXPECTED_DROPPED or additions_total != EXPECTED_ADDITIONS:
        raise ValueError(f"Unexpected dropped/additions: {dropped_total}/{additions_total}")

    # Verify that the reused 0037 lines keep ds-fb1-v1 line ids/boxes and list A's text edits.
    prior = ctx["prior_fb1"]
    reuse_meta = {}
    s37 = by_sid[REUSE_SID]
    changed_vs_prior = []
    for item in s37["line_meta"]:
        pl = prior["lines_by_id"][item["line_id"]]
        if item["bbox"] != pl["bbox"]:
            raise ValueError(f"0037 reused bbox changed: L{item['line_no']}")
        if item["text"] != pl["text"]:
            changed_vs_prior.append({"line_no": item["line_no"], "prior_text": pl["text"],
                                     "final_text": item["text"]})
    if len(s37["line_meta"]) != 12 or len(changed_vs_prior) != 5:
        raise ValueError(f"Unexpected 0037 reuse summary: lines={len(s37['line_meta'])}, changes={len(changed_vs_prior)}")
    reuse_meta = {
        "sample_id": REUSE_SID, "prior_snapshot": "ds-fb1-v1",
        "prior_annotation": "data/snapshots/ds-fb1-v1/annotations/cord_train_0037.json",
        "prior_annotation_sha256": prior["annotation_sha256"],
        "prior_total_amount": prior["total_amount"],
        "prior_line_count": 12,
        "prior_line_ids_reused": True,
        "rd3_total_amount": s37["total_amount"],
        "amount_reconfirmed_equal": s37["total_amount"] == prior["total_amount"],
        "text_changes_vs_prior": changed_vs_prior,
        "note": "0037 在 ds-rd2-v1 为无真值 pool；RD3 复用 ds-fb1-v1 已复核 12 行作草稿并经 A 逐行复查确认，line_id 沿用 FB1，"
                "其中 5 行由 A 在 RD3 确认表订正前导点；金额 13500 由 A 再次独立确认；未修改 ds-fb1-v1 任何字节。",
    }

    settings = local_env()
    live_tasks = {t["data"]["sample_id"]: t
                  for t in paged(settings, "/api/tasks/?project=9&page_size=100")}
    if len(live_tasks) != 20 or set(live_tasks) != set(ctx["selected"]):
        raise ValueError("Project 9 tasks differ from RD3 selection")
    live_ids_checked = set()
    for sid in ctx["selected"]:
        task = api(settings, "GET", f"/api/tasks/{live_tasks[sid]['id']}/")
        if task["id"] != ctx["task_ids"][sid]:
            raise ValueError(f"Task ID mismatch for {sid}")
        if task["data"].get("selection_branch") != "RD" or task["data"].get("selection_round") != 3:
            raise ValueError(f"Task branch metadata changed for {sid}")
        if [a for a in task.get("annotations", []) if not a.get("was_cancelled")]:
            raise ValueError(f"Task already has annotation before apply: {sid}")
        preds = task.get("predictions") or []
        if not preds:
            raise ValueError(f"Task has no prelabel prediction: {sid}")
        expected_model = "reused-ds-fb1-v1-reviewed-v1" if sid == REUSE_SID else "paddleocr-3.2.0-pretrained-en-v000"
        if preds[0].get("model_version") != expected_model:
            raise ValueError(f"Unexpected prediction model for {sid}: {preds[0].get('model_version')!r}")
        live_ids_checked.add(sid)
    if live_ids_checked != set(ctx["selected"]):
        raise ValueError("Live project 9 task verification incomplete")

    annotation_ids = {}
    for s in samples:
        sid = s["sample_id"]
        response = api(settings, "POST", f"/api/tasks/{s['task_id']}/annotations/",
                       {"result": s["result"]})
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

    exported = api(settings, "GET", "/api/projects/9/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(exported, list) or len(exported) != 20:
        raise ValueError("Expected 20 exported tasks")
    export_by_sid = {t["data"].get("sample_id"): t for t in exported}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(ctx["selected"]):
        raise ValueError("Export sample identities differ")
    export_counts = Counter()
    export_rounds = set()
    export_branches = set()
    for s in samples:
        sid = s["sample_id"]
        task = export_by_sid[sid]
        if task["id"] != s["task_id"]:
            raise ValueError(f"Export task ID differs for {sid}")
        export_branches.add(task["data"].get("selection_branch"))
        export_rounds.add(task["data"].get("selection_round"))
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
    if export_branches != {"RD"} or export_rounds != {3}:
        raise ValueError("Export branch/round metadata changed")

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
    reviewer_blank_note = ("三份原始 CSV 的 reviewer 列均为空；提交者/操作者为 A 本人陈泳锟，"
                           "故在规范化审计记录中补记 reviewer=陈泳锟，原始 CSV 未修改。")
    amount_reviewed_at = amount_rows[0]["reviewed_at"]
    shown_changes = [{
        "sample_id": r["sample_id"],
        "shown_candidate": by_sid[r["sample_id"]]["amount_review"]["shown_candidate_amount"],
        "final": r["visual_total_amount"],
    } for r in amount_rows
        if by_sid[r["sample_id"]]["amount_review"]["shown_candidate_amount"] != r["visual_total_amount"]]
    human_judged = [sid for sid in ctx["selected"]
                    if by_sid[sid]["amount_review"]["ai_confidence"] == "需你判"]
    amount_audit = {
        "applied_at": applied_at,
        "filled_csv_source": str(FILES["amount"]),
        "filled_csv_sha256": raw_meta["amount"]["sha256"],
        "audit_csv_sha256": sha_file(AMT_CSV),
        "reviewer": REVIEWER, "reviewed_at": amount_reviewed_at,
        "reviewer_source": reviewer_blank_note,
        "total_rows": len(amount_rows),
        "reliable_non_null": sum(1 for r in amount_rows if r["visual_total_amount"] != "null"),
        "null_rows": sum(1 for r in amount_rows if r["visual_total_amount"] == "null"),
        "method": "A 在本地金额确认页对照原图/总额区放大裁图逐行选择确认；20/20 均为“确认”。"
                  "确认表 reviewer 未填，按 A 本人操作补记；review_note 空白处在审计中引用确认页证据行。",
        "candidate_rows_requiring_human_judgement": human_judged,
        "value_changes_vs_shown_candidate": shown_changes,
        "rows": [{
            "sample_id": r["sample_id"], "visual_total_amount": r["visual_total_amount"],
            "decision": by_sid[r["sample_id"]]["amount_review"]["decision"],
            "reviewer": r["reviewer"], "reviewed_at": r["reviewed_at"],
            "review_note": r["review_note"],
            "shown_candidate_amount": by_sid[r["sample_id"]]["amount_review"]["shown_candidate_amount"],
            "ai_candidate_source": by_sid[r["sample_id"]]["amount_review"]["ai_candidate_source"],
            "ai_confidence": by_sid[r["sample_id"]]["amount_review"]["ai_confidence"],
            "raw_review_note": by_sid[r["sample_id"]]["amount_review"]["raw_review_note"],
        } for r in amount_rows],
        "reviewer_blank_in_raw_csv": reviewer_blank_note,
    }
    AMT_JSON.write_text(json.dumps(amount_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    text_decisions = Counter(r["decision"] for r in ctx["text_map"].values())
    if dict(text_decisions) != EXPECTED_TEXT_DECISIONS:
        raise ValueError(f"Unexpected text decisions: {dict(text_decisions)}")
    text_edits = [{
        "sample_id": sid, "line_no": ln,
        "ocr_text": ctx["line_map"][(sid, ln)]["ocr_text"],
        "final_text": r["final_text"], "note": r.get("note", ""),
        "is_reused_fb1": sid == REUSE_SID,
    } for (sid, ln), r in ctx["text_map"].items()
        if r["decision"] == "确认可读" and r["final_text"] != ctx["line_map"][(sid, ln)]["ocr_text"]]
    if len(text_edits) != 34:
        raise ValueError(f"Expected 34 text edits, got {len(text_edits)}")
    auto_box_edits_flat = [{
        "sample_id": sid, "line_no": ln,
        "old_bbox_px": e["expected_old_bbox"], "new_bbox_px": e["bbox_px"],
        "old_text": e["expected_old_text"], "new_text": e["text"], "source": e["source"],
    } for (sid, ln), e in AUTO_BOX_EDITS.items()]
    image_summary = []
    for sid in ctx["selected"]:
        row = ctx["image_map"][sid]
        image_summary.append({
            "sample_id": sid, "decision": row["decision"], "note": row["note"],
            "deleted_lines": sorted(IMAGE_DELETIONS[sid]),
            "added_boxes": ADDITIONS.get(sid, []),
            "auto_box_edits": [e for (s, _), e in AUTO_BOX_EDITS.items() if s == sid],
        })
    conflicts = []
    for sid in ctx["selected"]:
        for d in by_sid[sid]["dropped"]:
            if d["reason"] == "image_check_extra" and d.get("text_confirm_decision"):
                conflicts.append({"sample_id": sid, **d})
    superseded_readable = [c for c in conflicts if c.get("text_confirm_decision") == "确认可读"]
    if superseded_readable:
        raise ValueError("Unexpected superseded readable row; review order must be explicit")
    image_only_deletions = [{"sample_id": sid, **d} for sid in ctx["selected"]
                            for d in by_sid[sid]["dropped"]
                            if d["reason"] == "image_check_extra" and not d.get("text_confirm_decision")]
    text_only_deletions = [{"sample_id": sid, **d} for sid in ctx["selected"]
                           for d in by_sid[sid]["dropped"]
                           if d["reason"] == "text_confirm_delete_box"]
    additions_flat = [{
        "sample_id": sid, "line_id": item["line_id"], "text": item["text"],
        "bbox_px": item["bbox"], "anchor_line_no": a["anchor"], "where": a["where"],
        "source": a["source"],
    } for sid in ctx["selected"]
        for a, item in zip(ADDITIONS.get(sid, []),
                           [i for i in by_sid[sid]["line_meta"] if i["origin"] == "added"])]
    if len(additions_flat) != EXPECTED_ADDITIONS:
        raise ValueError("Addition evidence count mismatch")

    apply_audit = {
        "applied_at": applied_at, "project_id": 9,
        "project_title": "CORD v2 RD3 随机对照增量复核 v1",
        "raw_filled_csvs": raw_meta,
        "reviewer_source": reviewer_blank_note,
        "reuse_from_fb1": reuse_meta,
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "edited_rows": text_edits,
            "reviewed_at_values": sorted({r["reviewed_at"].strip() for r in ctx["text_map"].values()}),
            "template_sha256": sha_file(TEXT_TEMPLATE),
        },
        "image_check": image_summary,
        "overlap_text_confirm_vs_image_delete": conflicts,
        "superseded_readable_by_image_check": superseded_readable,
        "text_only_deletions": text_only_deletions,
        "image_only_deletions": image_only_deletions,
        "draft_rows_total": sum(len(s["lines"]) for s in ctx["draft_by_sid"].values()),
        "draft_rows_deleted_total": dropped_total,
        "additions": additions_flat,
        "auto_box_edits": auto_box_edits_flat,
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewed_at": amount_reviewed_at,
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "values": {r["sample_id"]: r["visual_total_amount"] for r in amount_rows},
        },
        "per_sample": {s["sample_id"]: {
            "task_id": s["task_id"], "annotation_id": annotation_ids[s["sample_id"]],
            "draft_origin": s["draft_origin"],
            "stats": s["stats"], "total_amount": s["total_amount"],
            "dropped": s["dropped"], "additions": s["additions"],
            "lines": s["lines"],
        } for s in samples},
    }
    APPLY_AUDIT.write_text(json.dumps(apply_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    final_plan = {
        "kind": "a_rd3_final_plan_v1", "applied_at": applied_at, "project_id": 9,
        "project_url": ctx["review"]["project_url"],
        "selection_sha256": ctx["selection_sha256"],
        "protocol_sha256": ctx["protocol_sha256"],
        "parent_intended": "ds-rd2-v1",
        "reuse_from_fb1": reuse_meta,
        "raw_filled_csvs": raw_meta,
        "export_sha256": sha_file(EXPORT),
        "text_template_sha256": sha_file(TEXT_TEMPLATE),
        "amount_audit_csv_sha256": amount_audit["audit_csv_sha256"],
        "timing": {"actual_manual_seconds": None,
                   "timing_log_csv": "data/handoffs/a_rd3_timing_log_v1.csv",
                   "timing_log_sha256": sha_file(TIMING_LOG),
                   "note": "A 使用本地 HTML 确认页批量填写 3 份表，未逐图记录起止/暂停/恢复时间；前瞻计时模板保持空白，不估算、不倒填。"},
        "samples": [{
            "sample_id": s["sample_id"], "task_id": s["task_id"],
            "annotation_id": annotation_ids[s["sample_id"]],
            "width": s["width"], "height": s["height"],
            "draft_origin": s["draft_origin"],
            "total_amount": s["total_amount"], "amount_review": s["amount_review"],
            "stats": s["stats"], "lines": s["lines"],
            "line_meta": s["line_meta"], "dropped": s["dropped"], "additions": s["additions"],
        } for s in samples],
    }
    FINAL_PLAN.write_text(json.dumps(final_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with TASK_MAPPING_CSV.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "rank", "sample_id", "task_id", "annotation_id", "project_id",
            "selection_branch", "selection_round", "draft_origin", "boxes", "legible",
            "unreadable", "total_amount", "amount_reviewer", "amount_reviewed_at"])
        writer.writeheader()
        for idx, s in enumerate(samples, 1):
            writer.writerow({
                "rank": idx, "sample_id": s["sample_id"], "task_id": s["task_id"],
                "annotation_id": annotation_ids[s["sample_id"]], "project_id": 9,
                "selection_branch": "RD", "selection_round": 3,
                "draft_origin": s["draft_origin"],
                "boxes": s["stats"]["boxes"], "legible": s["stats"]["legible"],
                "unreadable": s["stats"]["unreadable"], "total_amount": s["total_amount"],
                "amount_reviewer": REVIEWER, "amount_reviewed_at": amount_reviewed_at,
            })

    image_deleted_total = sum(len(IMAGE_DELETIONS[s]) for s in ctx["selected"])
    summary = {
        "kind": "A_rd3_review_export_summary_v1",
        "dataset_branch": "RD", "round": 3, "project_id": 9,
        "selection_sha256": ctx["selection_sha256"],
        "protocol_sha256": ctx["protocol_sha256"],
        "export_sha256": sha_file(EXPORT),
        "counts": {k: export_counts[k] for k in ("images", "boxes", "legible", "unreadable")},
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "19 张新图为 PaddleOCR 3.2.0 预训练模型草稿，cord_train_0037 复用 ds-fb1-v1 已复核 12 行作草稿后由 A 逐行复查；"
                                     "A 填写确认表复核 191 条不确定行（确认可读 127 含改字 34、删除框 57、标记不可读 7），20 张整图检查（通过 3/需修正 17，"
                                     "另删 10 条自动行、补 7 框、扩展修正 0574 L10 1 框）；高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证。",
        "amount_review_complete": True,
        "amount_review": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_reviewed_at,
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "changed_vs_shown_candidate": len(shown_changes),
            "note": "20/20 由 A 在金额确认页对照放大裁图确认（其中 6 张为需你判候选，A 均确认）；原始 CSV reviewer 列空白，按 A 本人提交补记。",
        },
        "human_confirmation": {
            "source_csvs": raw_meta,
            "text_rows": len(ctx["text_map"]), "text_decisions": dict(text_decisions),
            "text_edited_rows": len(text_edits),
            "image_check_rows": len(image_summary), "additions": additions_flat,
            "auto_box_edits": auto_box_edits_flat,
            "image_deleted_boxes_total": image_deleted_total,
            "draft_deleted_rows_total": dropped_total,
            "overlap_text_confirm_vs_image_delete": len(conflicts),
            "image_only_deleted_boxes": len(image_only_deletions),
            "text_only_deleted_boxes": len(text_only_deletions),
            "superseded_readable_by_image_check": superseded_readable,
            "fb1_reuse": reuse_meta,
            "reviewer_source": reviewer_blank_note,
        },
        "timing": {
            "actual_manual_seconds": None,
            "timing_log_sha256": sha_file(TIMING_LOG),
            "note": "A 使用本地确认页批量填写 3 份表；未知逐图耗时，前瞻计时模板保持空白，未估算或倒填。",
        },
        "per_sample_counts": {s["sample_id"]: s["stats"] for s in samples},
        "note": "项目 9 最终 20/20 人工标注经公开 API 写入并导出回读核对；19 张预标注来源为 PaddleOCR 预训练模型，0037 复用 ds-fb1-v1 草稿由 A 复查，均不是 R0/RD1/RD2 模型推理。",
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    confirm_evidence = {
        "kind": "A_rd3_human_confirmation_v1", "created_at": applied_at,
        "project_id": 9, "selection_sha256": ctx["selection_sha256"],
        "protocol_sha256": ctx["protocol_sha256"],
        "source_csvs": raw_meta,
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "edited_rows": len(text_edits),
            "reviewed_at": sorted({r["reviewed_at"].strip() for r in ctx["text_map"].values()}),
        },
        "image_check": {
            "rows": len(image_summary),
            "passed": [r["sample_id"] for r in image_summary if r["decision"] == "通过"],
            "needs_fix": [r["sample_id"] for r in image_summary if r["decision"] == "需修正"],
            "total_extra_boxes_deleted": image_deleted_total,
            "draft_deleted_rows_total": dropped_total,
            "overlap_text_confirm_vs_image_delete": len(conflicts),
            "image_only_deleted_boxes": len(image_only_deletions),
            "text_only_deleted_boxes": len(text_only_deletions),
            "superseded_readable_by_image_check": superseded_readable,
            "added_boxes": additions_flat,
            "auto_box_edits": auto_box_edits_flat,
            "reviewed_at": sorted({r["reviewed_at"].strip() for r in ctx["image_map"].values()}),
        },
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_reviewed_at,
            "audit_csv": "data/audits/a_rd3_amount_review_v1.csv",
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
        },
        "fb1_reuse": reuse_meta,
        "reviewer_source": reviewer_blank_note,
        "timing": summary["timing"],
        "final_counts": summary["counts"],
        "note": "所有最终文字/框/可读性以项目 9 最终导出与私有最终计划为准；原始用户 CSV 归档副本未修改。",
    }
    CONFIRM_EVIDENCE.write_text(json.dumps(confirm_evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "export": str(EXPORT), "export_sha256": final_plan["export_sha256"],
        "counts": summary["counts"], "text_decisions": dict(text_decisions),
        "text_edited_rows": len(text_edits), "extra_deleted_total": image_deleted_total,
        "draft_deleted_rows": dropped_total, "additions": len(additions_flat),
        "auto_box_edits": len(auto_box_edits_flat),
        "amounts_reliable": amount_audit["reliable_non_null"],
        "conflicts": len(conflicts), "final_plan": str(FINAL_PLAN),
        "fb1_reuse_text_changes": len(changed_vs_prior),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
