"""Validate A's FB2 confirmations and apply them to Label Studio project 10.

The three user-filled CSV files are archived byte-identically, checked against
the draft/templates/prior reviewed annotations, converted into final text_line
annotations (including the explicitly requested 0102 merges and 8 additions),
written to local Label Studio, re-exported and cross-checked.

Usage:
    python scripts/apply_a_fb2_review.py --validate   # offline checks only
    python scripts/apply_a_fb2_review.py              # archive + apply + export
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import re
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT, api, local_env, paged

BASE = ROOT.parent
DRAFT = ROOT / "data/handoffs/a_fb2_ai_draft_plan.json"
REVIEW = ROOT / "data/handoffs/a_fb2_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
B_DIR = ROOT / "data/handoffs/received_from_B/FB2_local_gpu_v1_20261227/extracted"
FB2_JSON = B_DIR / "FB2.json"
FB2_TASKS_CSV = B_DIR / "FB2_tasks_for_A.csv"
TEXT_TEMPLATE = ROOT / "data/audits/a_fb2_text_confirm_v1.csv"
AMT_CONFIRM = ROOT / "data/audits/a_fb2_amount_confirm_v1.csv"
AMT_BLIND = ROOT / "data/audits/a_fb2_amount_review_blind_v1.csv"
TIMING_LOG = ROOT / "data/handoffs/a_fb2_timing_log_v1.csv"
PRIOR_SNAPSHOT = ROOT / "data/snapshots/ds-rd3-v1"
ARCHIVE = ROOT / "data/handoffs/received_from_user/fb2_confirm_20261228"
FINAL_PLAN = ROOT / "data/handoffs/a_fb2_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_fb2_review_export_final_v1.json"
AMT_CSV = ROOT / "data/audits/a_fb2_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_fb2_amount_apply_v1.json"
APPLY_AUDIT = ROOT / "data/audits/a_fb2_review_apply_v1.json"
SUMMARY = ROOT / "docs/evidence/A_fb2_review_export_summary_v1.json"
CONFIRM_EVIDENCE = ROOT / "docs/evidence/A_fb2_human_confirmation_v1.json"
TASK_MAPPING_CSV = ROOT / "docs/evidence/A_fb2_task_mapping_v1.csv"
FILES = {
    "text": BASE / "a_fb2_text_confirm_v1_filled.csv",
    "image": BASE / "a_fb2_image_check_v1_filled.csv",
    "amount": BASE / "a_fb2_amount_confirm_v1_filled.csv",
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
PROJECT_ID = 10
PROJECT_TITLE = "CORD v2 FB2 反馈回流复核 v1"
BRANCH = "FB"
ROUND = 2
MODEL_VERSION = "FB1"
PARENT_INTENDED = "ds-fb1-v1"
SELECTION_SHA = "7fc6c0b7c19f035cc4870a2a80429ae63c2e6f855ae72b93007537db8c61beeb"
PROTOCOL_SHA = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
BUNDLE_SHA = "4946de60599f309d1888d6e0e590135c5ff75592a3af91faee5d8e0cf0dc6313"
ARCHIVE_SHA = "35512cebd8e96fde433215da14d2562f1e3db66b7392a7f0788683d1a5ff0cff"
EVENTS_SHA = "cf35820a5549eba6dcd2918f23ec98d2e72e55441ca89e34c2349d8d834245a6"
FB1_HISTORY_SHA = "5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05"
SELECTED = [
    "cord_train_0087", "cord_train_0102", "cord_train_0158", "cord_train_0286",
    "cord_train_0308", "cord_train_0310", "cord_train_0338", "cord_train_0373",
    "cord_train_0381", "cord_train_0400", "cord_train_0457", "cord_train_0461",
    "cord_train_0483", "cord_train_0493", "cord_train_0506", "cord_train_0536",
    "cord_train_0541", "cord_train_0554", "cord_train_0579", "cord_train_0595",
]
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")
PRIOR_SNAPSHOT_NAME = "ds-rd3-v1"
REUSED_SAMPLES = {
    "cord_train_0158", "cord_train_0373", "cord_train_0381", "cord_train_0400",
    "cord_train_0506", "cord_train_0536", "cord_train_0541", "cord_train_0579",
    "cord_train_0595",
}
PASSED_IMAGES = {
    "cord_train_0381", "cord_train_0400", "cord_train_0506", "cord_train_0536",
    "cord_train_0541", "cord_train_0579", "cord_train_0595",
}
# 整图检查备注转写为显式框号集合（脚本内用 NOTE_MUST_CONTAIN 校验备注原文）。
IMAGE_DELETIONS = {
    "cord_train_0087": {1},
    "cord_train_0102": {1, 3, 6, 7},
    "cord_train_0158": set(),
    "cord_train_0286": {1},
    "cord_train_0308": {1, 2, 3},
    "cord_train_0310": {9},
    "cord_train_0338": set(range(1, 8)),
    "cord_train_0373": {17},
    "cord_train_0381": set(),
    "cord_train_0400": set(),
    "cord_train_0457": {1, 2, 3, 4},
    "cord_train_0461": {17},
    "cord_train_0483": {1, 2, 3},
    "cord_train_0493": {1, 2, 15, 16},
    "cord_train_0506": set(),
    "cord_train_0536": set(),
    "cord_train_0541": set(),
    "cord_train_0554": {1},
    "cord_train_0579": set(),
    "cord_train_0595": set(),
}
NOTE_MUST_CONTAIN = {
    "cord_train_0087": ["1多余"],
    "cord_train_0102": ["1和6，7，3多余", "2和4", "12和14", "8和10", "11和13",
                        "16到19", "5的左边", "1没有框到", "22的右边", "20,001没有框"],
    "cord_train_0158": ["1和3", "左边", "1没有框到"],
    "cord_train_0286": ["1多余"],
    "cord_train_0308": ["1到3多余"],
    "cord_train_0310": ["9多余"],
    "cord_train_0338": ["1到7多余"],
    "cord_train_0373": ["第2，4，6个的左边", "1没有框到", "17多余"],
    "cord_train_0381": [],
    "cord_train_0400": [],
    "cord_train_0457": ["1到4", "多余"],
    "cord_train_0461": ["17多余"],
    "cord_train_0483": ["1到3多余", "5的左边", "1没有框"],
    "cord_train_0493": ["1和2", "15和16", "多余"],
    "cord_train_0506": [],
    "cord_train_0536": [],
    "cord_train_0541": [],
    "cord_train_0554": ["1多余"],
    "cord_train_0579": [],
    "cord_train_0595": [],
}
# 0102 整图/文字确认备注要求的合并组（成员按行号合并为一个框）。
MERGE_GROUPS = {
    "cord_train_0102": [
        [2, 4], [8, 10], [11, 13], [12, 14], [16, 17, 18, 19],
    ],
}
EXPECTED_MERGED_BBOX = {
    ("cord_train_0102", (2, 4)): [593, 678, 690, 716],
    ("cord_train_0102", (8, 10)): [580, 761, 680, 802],
    ("cord_train_0102", (11, 13)): [594, 806, 682, 847],
    ("cord_train_0102", (12, 14)): [391, 811, 459, 848],
    ("cord_train_0102", (16, 17, 18, 19)): [307, 901, 428, 961],
}
EXPECTED_MERGED_TEXT = {
    ("cord_train_0102", (2, 4)): "27,272",
    ("cord_train_0102", (8, 10)): "27,272",
    ("cord_train_0102", (11, 13)): "2,727",
    ("cord_train_0102", (12, 14)): "PB1:",
    ("cord_train_0102", (16, 17, 18, 19)): "Total:",
}
# 文字确认表中的两条非空备注必须保留且语义与操作一致。
TEXT_NOTE_EXPECTATIONS = {
    ("cord_train_0102", 12): ["没有框住所有东西", "往下延申", "大概一倍"],
    ("cord_train_0102", 19): ["和18", "合并"],
}
ADDITIONS = {
    "cord_train_0102": [{
        "bbox_px": [76, 691, 93, 722], "text": "1", "anchor": 5, "where": "before",
        "source": "整图检查备注：5 的左边还有一个 1 没有框到；放大增强 OCR（OTSU）识别竖笔数字位于 [70,691,93,722]（rec raw [76,703,89,721]），取 bbox [76,691,93,722]",
    }, {
        "bbox_px": [595, 1015, 730, 1058], "text": "20,001", "anchor": 22, "where": "after",
        "source": "整图检查备注：22 的右边有一个 20,001 没有框；放大裁图 OCR 检出紧框 [595,1009,730,1053]（score 0.99）；为不与上一行 Cash 金额框 [603,954,746,1014] 重叠，上沿取 1015、下沿取 1058",
    }],
    "cord_train_0158": [{
        "bbox_px": [114, 549, 133, 575], "text": "1", "anchor": 1, "where": "before",
        "source": "整图检查备注：1 的左边有一个 1 没有框到；放大裁图 OCR 检出 [114,549,133,575]（像素连通域 [120,551,125,573]），与同行对齐取 bbox",
    }, {
        "bbox_px": [114, 583, 132, 610], "text": "1", "anchor": 3, "where": "before",
        "source": "整图检查备注：3 的左边有一个 1 没有框到；放大裁图 OCR 检出 [114,583,132,610]（像素连通域 [120,585,125,607]），与同行对齐取 bbox",
    }],
    "cord_train_0373": [{
        "bbox_px": [74, 306, 88, 325], "text": "1", "anchor": 2, "where": "before",
        "source": "整图检查备注：第 2 个框左边有一个 1 没有框到；像素连通域 [78,308,82,323] 定位并留 2px 边距取 bbox",
    }, {
        "bbox_px": [74, 330, 88, 349], "text": "1", "anchor": 4, "where": "before",
        "source": "整图检查备注：第 4 个框左边有一个 1 没有框到；放大 OCR 检出 1 于 [74,330,87,349]（score 0.961），像素连通域 [78,332,82,347]",
    }, {
        "bbox_px": [74, 354, 88, 373], "text": "1", "anchor": 6, "where": "before",
        "source": "整图检查备注：第 6 个框左边有一个 1 没有框到；像素连通域 [78,356,82,371] 定位并留 2px 边距取 bbox",
    }],
    "cord_train_0483": [{
        "bbox_px": [116, 823, 129, 845], "text": "1", "anchor": 5, "where": "before",
        "source": "整图检查备注：5 的左边有一个 1 没有框；放大 OCR 低分检出疑似 1 于 [116,823,129,845]（score 0.405，另有 7 候选），像素连通域 [118,825,125,843] 确认竖向数字 1",
    }],
}
EXPECTED_FINAL = {"images": 20, "boxes": 268, "legible": 259, "unreadable": 9}
EXPECTED_PER_SAMPLE = {
    "cord_train_0087": (8, 8, 0), "cord_train_0102": (13, 12, 1),
    "cord_train_0158": (16, 16, 0), "cord_train_0286": (13, 7, 6),
    "cord_train_0308": (21, 19, 2), "cord_train_0310": (8, 8, 0),
    "cord_train_0338": (4, 4, 0), "cord_train_0373": (19, 19, 0),
    "cord_train_0381": (12, 12, 0), "cord_train_0400": (24, 24, 0),
    "cord_train_0457": (8, 8, 0), "cord_train_0461": (16, 16, 0),
    "cord_train_0483": (9, 9, 0), "cord_train_0493": (12, 12, 0),
    "cord_train_0506": (8, 8, 0), "cord_train_0536": (12, 12, 0),
    "cord_train_0541": (9, 9, 0), "cord_train_0554": (15, 15, 0),
    "cord_train_0579": (9, 9, 0), "cord_train_0595": (32, 32, 0),
}
EXPECTED_TEXT_DECISIONS = {"确认可读": 31, "删除框": 29, "标记不可读": 9}
EXPECTED_ADDITIONS = 8
EXPECTED_DROPPED = 31
EXPECTED_MERGES = 5
EXPECTED_TEXT_EDITS = 15
EXPECTED_REUSED_AMOUNTS = {
    "cord_train_0158": "39000", "cord_train_0373": "43500",
    "cord_train_0381": "16000", "cord_train_0400": "110000",
    "cord_train_0506": "20000", "cord_train_0536": "41000",
    "cord_train_0541": "30000", "cord_train_0579": "20000",
    "cord_train_0595": "211365",
}
# 仅对 A 明确填写的全角逗号做 ASCII 规范化（text_line-v1 要求全 ASCII）。
FULLWIDTH_MAP = {"，": ","}
# 自动草稿 OCR 文本中的非 ASCII 中点（0338 L9 ·22,000）规范化为点号并记录。
AUTO_OCR_MAP = {"·": "."}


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
    review = json.loads(REVIEW.read_text(encoding="utf-8"))
    expect_meta = {
        "kind": "a_fb2_review_plan_v1", "project_id": PROJECT_ID,
        "runtime": "local-gpu-v1", "branch": BRANCH, "round": ROUND,
        "model_version": MODEL_VERSION, "protocol_sha256": PROTOCOL_SHA,
        "bundle_sha256": BUNDLE_SHA, "selection_sha256": SELECTION_SHA,
        "archive_sha256": ARCHIVE_SHA, "events_sha256": EVENTS_SHA,
        "fb1_history_sha256": FB1_HISTORY_SHA, "parent_intended": PARENT_INTENDED,
        "task_count": 20,
    }
    for key, expected in expect_meta.items():
        if review.get(key) != expected:
            raise ValueError(f"Review plan {key} changed: {review.get(key)!r} != {expected!r}")
    fb2_bytes = FB2_JSON.read_bytes()
    if sha_bytes(fb2_bytes) != SELECTION_SHA:
        raise ValueError("B FB2.json bytes changed")
    fb2 = json.loads(fb2_bytes)
    selected = list(fb2["selected_ids"])
    if selected != SELECTED:
        raise ValueError("FB2 selected_ids order differs from expected freeze")
    if fb2.get("branch") != BRANCH or fb2.get("round") != ROUND or fb2.get("model_version") != MODEL_VERSION \
            or fb2.get("protocol_sha256") != PROTOCOL_SHA:
        raise ValueError("FB2.json branch/round/model/protocol mismatch")
    if fb2.get("feedback_sha256") != EVENTS_SHA:
        raise ValueError("FB2.json feedback_sha256 mismatch")
    if fb2.get("previous_selection_sha256") != [FB1_HISTORY_SHA]:
        raise ValueError("FB2.json previous_selection_sha256 mismatch")
    tasks = review["tasks"]
    if len(tasks) != 20 or [t["sample_id"] for t in tasks] != selected \
            or [t["rank"] for t in tasks] != list(range(1, 21)) \
            or [t["task_id"] for t in tasks] != list(range(274, 294)):
        raise ValueError("Review plan tasks/ranks/IDs mismatch")
    task_ids = {t["sample_id"]: t["task_id"] for t in tasks}
    task_by_sid = {t["sample_id"]: t for t in tasks}
    b_rows = {r["sample_id"]: r for r in read_csv(FB2_TASKS_CSV)}
    if [r["sample_id"] for r in read_csv(FB2_TASKS_CSV)] != selected:
        raise ValueError("B FB2_tasks_for_A.csv order mismatch")
    for sid in selected:
        t, b = task_by_sid[sid], b_rows.get(sid)
        if b is None or int(b["selection_order"]) != t["rank"] \
                or b["image_sha256"] != t["image_sha256"] or b["feedback_id"] != t["feedback_id"] \
                or b["prediction_id"] != t["prediction_id"]:
            raise ValueError(f"B task row differs from review plan for {sid}")
        if str(fb2["reasons"][sid]["feedback_ids"]) != repr([t["feedback_id"]]):
            raise ValueError(f"FB2 reason feedback id mismatch for {sid}")
    draft_doc = json.loads(DRAFT.read_text(encoding="utf-8"))
    draft = draft_doc["samples"]
    if [s["sample_id"] for s in draft] != selected:
        raise ValueError("Draft order differs from FB2 selection")
    draft_by_sid = {s["sample_id"]: s for s in draft}
    for sid in selected:
        origin = draft_by_sid[sid].get("draft_origin")
        expected_origin = "reused_ds-rd3-v1" if sid in REUSED_SAMPLES else "paddleocr_cpu_3.2.0"
        if origin != expected_origin:
            raise ValueError(f"Unexpected draft origin for {sid}: {origin!r}")
        if draft_by_sid[sid]["task_id"] != task_ids[sid]:
            raise ValueError(f"Draft task id mismatch for {sid}")
        if (draft_by_sid[sid]["width"], draft_by_sid[sid]["height"]) != \
                (task_by_sid[sid]["width"], task_by_sid[sid]["height"]):
            raise ValueError(f"Draft dimensions differ from review plan for {sid}")
        with Image.open(IMAGES / f"{sid}.png") as im:
            if im.size != (task_by_sid[sid]["width"], task_by_sid[sid]["height"]):
                raise ValueError(f"Image dimensions differ from plan for {sid}")
        if draft_by_sid[sid].get("image_sha256") not in (None, task_by_sid[sid]["image_sha256"]):
            raise ValueError(f"Draft image_sha256 differs for {sid}")

    text_rows = read_csv_checked(FILES["text"], "text")
    image_rows = read_csv_checked(FILES["image"], "image")
    amount_rows = read_csv_checked(FILES["amount"], "amount")
    if len(text_rows) != 69 or len(image_rows) != 20 or len(amount_rows) != 20:
        raise ValueError(f"Unexpected filled CSV row counts: {len(text_rows)}/{len(image_rows)}/{len(amount_rows)}")
    if [r["sample_id"] for r in image_rows] != selected or [r["sample_id"] for r in amount_rows] != selected:
        raise ValueError("Image/amount filled CSV order differs from FB2 selection")
    if [int(r["rank"]) for r in text_rows] != list(range(1, 70)):
        raise ValueError("Text confirmation ranks are not 1..69")
    if [int(r["rank"]) for r in amount_rows] != list(range(1, 21)):
        raise ValueError("Amount confirmation ranks are not 1..20")
    for kind, rows in (("text", text_rows), ("image", image_rows), ("amount", amount_rows)):
        if any(r["reviewer"].strip() for r in rows):
            raise ValueError(f"Expected blank reviewer column in raw {kind} CSV (recorded separately)")
        if any(not r["reviewed_at"].strip() for r in rows):
            raise ValueError(f"Missing reviewed_at in {kind} CSV")
        if len({r["reviewed_at"].strip() for r in rows}) != 1:
            raise ValueError(f"Non-uniform reviewed_at in {kind} CSV")
    if any(r["review_note"].strip() for r in amount_rows):
        raise ValueError("Unexpected non-empty review_note in raw amount CSV")
    return {
        "selected": selected, "review": review, "task_ids": task_ids,
        "task_by_sid": task_by_sid, "b_task_rows": b_rows, "fb2": fb2,
        "draft_by_sid": draft_by_sid, "text_rows": text_rows,
        "image_rows": image_rows, "amount_rows": amount_rows,
    }


def validate_details(ctx: dict) -> dict:
    selected = ctx["selected"]
    draft_by_sid = ctx["draft_by_sid"]
    text_rows, image_rows, amount_rows = ctx["text_rows"], ctx["image_rows"], ctx["amount_rows"]
    line_map = {(s["sample_id"], l["line_no"]): l for s in draft_by_sid.values() for l in s["lines"]}
    uncertain_keys = [(s["sample_id"], l["line_no"]) for s in draft_by_sid.values()
                      for l in s["lines"] if l["status"] == "uncertain"]
    text_template = read_csv(TEXT_TEMPLATE)
    if len(text_template) != len(uncertain_keys):
        raise ValueError("Text template row count changed")
    if [(r["sample_id"], int(r["line_no"])) for r in text_template] != uncertain_keys:
        raise ValueError("Text template order differs from draft uncertain rows")
    text_map: dict[tuple[str, int], dict] = {}
    text_normalizations = []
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
        raw_final = row["final_text"].strip()
        final = raw_final
        for source, replacement in FULLWIDTH_MAP.items():
            final = final.replace(source, replacement)
        if final != raw_final:
            text_normalizations.append({
                "sample_id": key[0], "line_no": key[1],
                "raw_final_text": raw_final, "normalized_final_text": final,
                "reason": "A 填写的全角逗号规范化为 ASCII 逗号（text_line-v1 要求全 ASCII）",
            })
        if any(not (32 <= ord(ch) < 127) for ch in final):
            raise ValueError(f"Non-ASCII/control character in final text at {key}: {final!r}")
        if (decision == "确认可读") != bool(final):
            raise ValueError(f"Text/legibility mismatch at {key}")
        text_map[key] = {**row, "decision": decision, "final_text": final,
                         "note": row["note"].strip(), "raw_final_text": raw_final}
    if set(text_map) != set(uncertain_keys):
        raise ValueError(f"Text confirmation covers {len(text_map)} of {len(uncertain_keys)} uncertain rows")
    nonempty_notes = {k: r["note"] for k, r in text_map.items() if r["note"]}
    if set(nonempty_notes) != set(TEXT_NOTE_EXPECTATIONS):
        raise ValueError(f"Unexpected non-empty text notes: {sorted(nonempty_notes)}")
    for key, tokens in TEXT_NOTE_EXPECTATIONS.items():
        for token in tokens:
            if token not in nonempty_notes[key]:
                raise ValueError(f"Text note for {key} misses token {token!r}: {nonempty_notes[key]!r}")

    # Validate and materialise merged groups requested on 0102.
    merge_member_map: dict[tuple[str, int], tuple] = {}
    merges = []
    for sid, groups in MERGE_GROUPS.items():
        max_line = max(l["line_no"] for l in draft_by_sid[sid]["lines"])
        for members in groups:
            members_t = tuple(members)
            if list(members_t) != sorted(set(members_t)) or any(n < 1 or n > max_line for n in members_t):
                raise ValueError(f"Bad merge members for {sid}: {members}")
            for ln in members_t:
                if (sid, ln) in merge_member_map:
                    raise ValueError(f"Line in multiple merge groups: {sid} L{ln}")
                if (sid, ln) not in text_map:
                    raise ValueError(f"Merge member is not an uncertain row: {sid} L{ln}")
                if ln in IMAGE_DELETIONS[sid]:
                    raise ValueError(f"Merge member also marked extra on image check: {sid} L{ln}")
                merge_member_map[(sid, ln)] = members_t
            member_lines = [line_map[(sid, ln)] for ln in members_t]
            bbox = [min(l["bbox_px"][0] for l in member_lines), min(l["bbox_px"][1] for l in member_lines),
                    max(l["bbox_px"][2] for l in member_lines), max(l["bbox_px"][3] for l in member_lines)]
            if bbox != EXPECTED_MERGED_BBOX[(sid, members_t)]:
                raise ValueError(f"Unexpected merged bbox for {sid} {members_t}: {bbox}")
            readable, deleted, unreadable = [], [], []
            for ln in members_t:
                decision = text_map[(sid, ln)]["decision"]
                if decision == "确认可读":
                    readable.append(ln)
                elif decision == "删除框":
                    deleted.append(ln)
                elif decision == "标记不可读":
                    unreadable.append(ln)
            texts = [text_map[(sid, ln)]["final_text"] for ln in readable]
            if not texts:
                raise ValueError(f"Merge group has no readable member text: {sid} {members_t}")
            for i, a in enumerate(texts):
                for b in texts[i + 1:]:
                    if not (a == b or a.startswith(b) or b.startswith(a)):
                        raise ValueError(f"Inconsistent merge member texts for {sid} {members_t}: {texts}")
            merged_text = max(texts, key=len)
            if merged_text != EXPECTED_MERGED_TEXT[(sid, members_t)]:
                raise ValueError(f"Unexpected merged text for {sid} {members_t}: {merged_text!r}")
            merges.append({
                "sample_id": sid, "member_line_nos": list(members_t),
                "member_bboxes_px": [list(line_map[(sid, ln)]["bbox_px"]) for ln in members_t],
                "member_decisions": {str(ln): text_map[(sid, ln)]["decision"] for ln in members_t},
                "member_final_texts": {str(ln): text_map[(sid, ln)]["final_text"] for ln in members_t},
                "member_notes": {str(ln): text_map[(sid, ln)]["note"] for ln in members_t if text_map[(sid, ln)]["note"]},
                "bbox_px": bbox, "text": merged_text,
                "readable_members": readable, "text_deleted_members": deleted,
                "unreadable_members": unreadable,
            })

    merged_member_text_deletes = []
    for (sid, ln), row in text_map.items():
        decision = row["decision"]
        is_merge_member = (sid, ln) in merge_member_map
        if decision == "删除框":
            if is_merge_member:
                merged_member_text_deletes.append({"sample_id": sid, "line_no": ln, "note": "属于合并组，删除决定并入合并行"})
            elif ln not in IMAGE_DELETIONS[sid]:
                raise ValueError(f"Text-only deletion not mirrored by image check: {sid} L{ln}")
        else:
            if ln in IMAGE_DELETIONS[sid]:
                raise ValueError(f"Image check deletes a {decision} row: {sid} L{ln}")
            if decision == "标记不可读" and is_merge_member:
                raise ValueError(f"Unreadable row inside merge group: {sid} L{ln}")

    additions_by_sid = {sid: [copy.deepcopy(a) for a in ADDITIONS.get(sid, [])] for sid in selected}
    image_map = {r["sample_id"]: r for r in image_rows}
    if set(IMAGE_DELETIONS) != set(selected) or set(NOTE_MUST_CONTAIN) != set(selected):
        raise ValueError("Image deletion/note table sample set mismatch")
    merge_sids = {m["sample_id"] for m in merges}
    for sid in selected:
        row = image_map[sid]
        decision, note = row["decision"].strip(), row["note"].strip()
        if decision not in {"通过", "需修正"}:
            raise ValueError(f"Bad image decision for {sid}: {decision!r}")
        for token in NOTE_MUST_CONTAIN[sid]:
            if token not in note:
                raise ValueError(f"Image note missing expected token {token!r} for {sid}: {note!r}")
        dels = IMAGE_DELETIONS[sid]
        has_edits = bool(dels or additions_by_sid[sid] or sid in merge_sids)
        if decision == "通过":
            if sid not in PASSED_IMAGES or note or has_edits:
                raise ValueError(f"Pass image has edits/additions/note: {sid}")
        else:
            if sid in PASSED_IMAGES or not note or not has_edits:
                raise ValueError(f"Needs-fix image lacks note or concrete edits: {sid}")
        line_nos = {l["line_no"] for l in draft_by_sid[sid]["lines"]}
        if any(n not in line_nos for n in dels):
            raise ValueError(f"Deletion line out of range for {sid}")
        member_nos = {ln for (s, ln) in merge_member_map if s == sid}
        for add in additions_by_sid[sid]:
            if add["anchor"] in dels or add["anchor"] not in line_nos or add["anchor"] in member_nos:
                raise ValueError(f"Addition anchor is missing/deleted/merged for {sid}")
            if add["where"] not in {"before", "after"}:
                raise ValueError(f"Bad addition anchor side for {sid}")
            text = add["text"]
            if not text or any(not (32 <= ord(ch) < 127) for ch in text):
                raise ValueError(f"Bad addition text for {sid}: {text!r}")
            if not add.get("source"):
                raise ValueError(f"Addition lacks source note for {sid}")
    if sum(len(v) for v in additions_by_sid.values()) != EXPECTED_ADDITIONS:
        raise ValueError("Unexpected addition count")
    if len(merges) != EXPECTED_MERGES:
        raise ValueError("Unexpected merge count")

    # Validate prior ds-rd3-v1 truth for the 9 overlapping samples.
    prior = {}
    for sid in sorted(REUSED_SAMPLES):
        path = PRIOR_SNAPSHOT / f"annotations/{sid}.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        by_id = {l["line_id"]: l for l in doc["lines"]}
        if len(by_id) != len(doc["lines"]):
            raise ValueError(f"Duplicate line_id in prior annotation {sid}")
        prior_amount = str(doc["total_amount"])
        if prior_amount != EXPECTED_REUSED_AMOUNTS[sid]:
            raise ValueError(f"Unexpected prior ds-rd3-v1 amount for {sid}: {prior_amount}")
        draft = draft_by_sid[sid]
        if len(draft["lines"]) != len(doc["lines"]):
            raise ValueError(f"Reused line count differs from ds-rd3-v1 for {sid}")
        seen_ids = []
        for line in draft["lines"]:
            if line["status"] != "auto" or line.get("legible") is not True:
                raise ValueError(f"Reused draft line must be auto/readable: {sid} L{line['line_no']}")
            pid = line.get("prior_line_id")
            if pid not in by_id or pid in seen_ids:
                raise ValueError(f"Reused prior_line_id missing/duplicate for {sid}: {pid!r}")
            pl = by_id[pid]
            if list(pl["bbox"]) != list(line["bbox_px"]) or pl["text"] != line["ocr_text"] \
                    or bool(pl["legible"]) != bool(line["legible"]):
                raise ValueError(f"Reused draft differs from ds-rd3-v1 at {sid} {pid}")
            seen_ids.append(pid)
        if set(seen_ids) != set(by_id):
            raise ValueError(f"Reused draft covers different lines than ds-rd3-v1 for {sid}")
        prior[sid] = {
            "prior_snapshot": PRIOR_SNAPSHOT_NAME,
            "prior_annotation_sha256": sha_file(path),
            "prior_total_amount": prior_amount,
            "prior_line_count": len(doc["lines"]),
            "prior_line_ids": [l["line_id"] for l in doc["lines"]],
            "prior_lines": doc["lines"],
            "prior_by_id": by_id,
            "draft_order_equals_prior": seen_ids == [l["line_id"] for l in doc["lines"]],
        }
    for sid in selected:
        if sid in REUSED_SAMPLES:
            continue
        if any(l.get("prior_line_id") for l in draft_by_sid[sid]["lines"]):
            raise ValueError(f"New sample draft has prior_line_id: {sid}")

    confirm_rows = read_csv(AMT_CONFIRM)
    blind_rows = read_csv(AMT_BLIND)
    confirm = {r["sample_id"]: r for r in confirm_rows}
    blind = {r["sample_id"]: r for r in blind_rows}
    if [r["sample_id"] for r in confirm_rows] != selected or set(blind) != set(selected) \
            or len(blind_rows) != 20:
        raise ValueError("Amount template/blind sample set differs")
    amount_map: dict[str, dict] = {}
    for row in amount_rows:
        sid = row["sample_id"]
        c, b = confirm[sid], blind[sid]
        decision = row["decision"].strip()
        final = row["final_amount"].strip()
        if decision != "确认" or not AMOUNT_RE.match(final):
            raise ValueError(f"Amount must be confirmed numeric for {sid}: {decision!r}/{final!r}")
        if c["ai_confidence"] == "需你判":
            shown_candidate, candidate_source = c["ai_alt_amount"].strip(), "ai_alt_amount(需你判候选)"
        else:
            shown_candidate, candidate_source = c["ai_candidate_amount"].strip(), "ai_candidate_amount"
        if row["ai_candidate_amount"].strip() != shown_candidate \
                or row["ai_confidence"].strip() != c["ai_confidence"].strip():
            raise ValueError(f"Filled amount AI candidate/confidence differs from template for {sid}")
        if c["task_url"] != b["task_url"]:
            raise ValueError(f"Amount task URL mismatch for {sid}")
        if sid in REUSED_SAMPLES and final != prior[sid]["prior_total_amount"]:
            raise ValueError(f"A-confirmed amount differs from ds-rd3-v1 prior for reused {sid}")
        amount_map[sid] = {
            "sample_id": sid, "visual_total_amount": final, "decision": decision,
            "reviewer": REVIEWER, "reviewed_at": row["reviewed_at"].strip(),
            "review_note": row["review_note"].strip() or c["ai_evidence_line"],
            "task_url": c["task_url"], "shown_candidate_amount": shown_candidate,
            "ai_candidate_source": candidate_source, "ai_confidence": c["ai_confidence"],
            "ai_evidence_line": c["ai_evidence_line"], "ai_note": c.get("ai_note", ""),
            "raw_review_note": row["review_note"].strip(),
            "B_AI_assisted_visual_total_proposal": ctx["b_task_rows"][sid].get("B_AI_assisted_visual_total_proposal", ""),
            "C_corrected_text_original": ctx["b_task_rows"][sid].get("C_corrected_text_original", ""),
            "review_status": ctx["b_task_rows"][sid].get("review_status", ""),
        }
    human_judged = [sid for sid in selected if amount_map[sid]["ai_confidence"] == "需你判"]
    if human_judged != ["cord_train_0102", "cord_train_0338", "cord_train_0541"]:
        raise ValueError(f"Unexpected human-judged amount rows: {human_judged}")
    expected_hj = {"cord_train_0102": "29999", "cord_train_0338": "22000", "cord_train_0541": "30000"}
    if any(amount_map[sid]["visual_total_amount"] != v for sid, v in expected_hj.items()):
        raise ValueError("Unexpected values on human-judged FB2 amount rows")
    return {**ctx, "line_map": line_map, "text_map": text_map, "merge_member_map": merge_member_map,
            "merges": merges, "merged_member_text_deletes": merged_member_text_deletes,
            "additions_by_sid": additions_by_sid, "image_map": image_map, "prior": prior,
            "amount_map": amount_map, "text_normalizations": text_normalizations,
            "human_judged_amounts": human_judged}


def build_sample(ctx: dict, sid: str) -> dict:
    task_id = ctx["task_ids"][sid]
    draft = ctx["draft_by_sid"][sid]
    width, height = draft["width"], draft["height"]
    reuse = sid in REUSED_SAMPLES
    passed = sid in PASSED_IMAGES
    with Image.open(IMAGES / f"{sid}.png") as im:
        if im.size != (width, height):
            raise ValueError(f"Image size differs from draft for {sid}")
    image_deletions = IMAGE_DELETIONS[sid]
    additions = ctx["additions_by_sid"][sid]
    text_map = ctx["text_map"]
    merge_groups = MERGE_GROUPS.get(sid, [])
    group_by_first = {g[0]: tuple(g) for g in merge_groups}
    member_lns = {ln: tuple(g) for g in merge_groups for ln in g}
    lines_by_no = {l["line_no"]: l for l in draft["lines"]}
    text_deleted = {ln for (s, ln), r in text_map.items()
                    if s == sid and r["decision"] == "删除框"
                    and (s, ln) not in ctx["merge_member_map"]}
    deleted = image_deletions | text_deleted
    items, dropped, added_used, auto_norms, merges_out = [], [], set(), [], []

    def add_new(add: dict, index: int) -> None:
        rid = hashlib.sha256(f"{sid}|NEW{index}|{add['bbox_px']}|{add['text']}".encode()).hexdigest()[:12]
        items.append({"line_id": rid, "bbox": list(add["bbox_px"]), "text": add["text"],
                      "legible": True, "origin": "added", "new_no": index,
                      "source_note": add["source"]})

    if passed:
        if image_deletions or additions or text_deleted or merge_groups:
            raise ValueError(f"Passed image has requested edits: {sid}")
        prior = ctx["prior"][sid]
        for pl in prior["prior_lines"]:
            items.append({
                "line_id": pl["line_id"], "bbox": list(pl["bbox"]), "text": pl["text"],
                "legible": bool(pl["legible"]), "origin": "reused_exact",
                "prior_line_id": pl["line_id"],
            })
        if len(items) != len(draft["lines"]) or len(items) != len(prior["prior_lines"]):
            raise ValueError(f"Passed reused line count differs from prior/draft: {sid}")
    else:
        for ln in sorted(lines_by_no):
            before = [a for a in additions if a["anchor"] == ln and a["where"] == "before"]
            after = [a for a in additions if a["anchor"] == ln and a["where"] == "after"]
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
                continue
            for add in before:
                idx = additions.index(add) + 1
                add_new(add, idx)
                added_used.add(idx)
            line = lines_by_no[ln]
            if ln in group_by_first:
                members = group_by_first[ln]
                bbox = list(EXPECTED_MERGED_BBOX[(sid, members)])
                text = EXPECTED_MERGED_TEXT[(sid, members)]
                rid = hashlib.sha256(f"{sid}|M{','.join(map(str, members))}".encode()).hexdigest()[:12]
                items.append({"line_id": rid, "bbox": bbox, "text": text, "legible": True,
                              "origin": "merged", "member_line_nos": list(members),
                              "draft_line_id": line.get("line_id")})
                merges_out.append({
                    "sample_id": sid, "line_id": rid, "member_line_nos": list(members),
                    "bbox_px": bbox, "text": text,
                })
            elif ln in member_lns:
                # 合并成员已并入以其首个成员为锚点的合并行。
                pass
            elif line["status"] == "uncertain":
                row = text_map[(sid, ln)]
                if row["decision"] not in {"确认可读", "标记不可读"}:
                    raise ValueError(f"Kept uncertain line has bad decision: {sid} L{ln}")
                legible = row["decision"] == "确认可读"
                text = row["final_text"] if legible else ""
                rid = line["prior_line_id"] if reuse else \
                    hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                items.append({"line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                              "legible": legible,
                              "origin": "reused_rd3_rechecked" if reuse else "draft",
                              "line_no": ln, "draft_status": "uncertain",
                              "text_confirm_decision": row["decision"],
                              "draft_line_id": line.get("line_id"),
                              "prior_line_id": line.get("prior_line_id"),
                              "raw_final_text": row["raw_final_text"],
                              "override_note": None, "bbox_expanded": False})
            else:
                raw = line["ocr_text"].strip()
                text = raw
                norm = raw
                for source, replacement in {**FULLWIDTH_MAP, **AUTO_OCR_MAP}.items():
                    norm = norm.replace(source, replacement)
                if norm != raw:
                    if reuse:
                        raise ValueError(f"Reused prior line text would change: {sid} L{ln}")
                    auto_norms.append({
                        "sample_id": sid, "line_no": ln, "raw_ocr_text": raw,
                        "normalized_text": norm,
                        "reason": "自动草稿 OCR 文本含非 ASCII 中点（U+00B7），"
                                  "按 text_line-v1 全 ASCII 要求规范化为点号；A 未单独修改该行",
                    })
                    text = norm
                rid = line["prior_line_id"] if reuse else \
                    hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
                items.append({"line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                              "legible": True,
                              "origin": "reused_rd3" if reuse else "draft",
                              "line_no": ln, "draft_status": "auto",
                              "draft_line_id": line.get("line_id"),
                              "prior_line_id": line.get("prior_line_id"),
                              "override_note": None, "bbox_expanded": False})
            for add in after:
                idx = additions.index(add) + 1
                add_new(add, idx)
                added_used.add(idx)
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
        if item["origin"] not in {"added", "merged"}:
            continue
        b = item["bbox"]
        for other in items:
            if other is item:
                continue
            o = other["bbox"]
            if b[0] < o[2] and b[2] > o[0] and b[1] < o[3] and b[3] > o[1]:
                raise ValueError(f"Added/merged box overlaps existing box in {sid}: {b} vs {o}")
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
    stats = {"boxes": len(after), "legible": sum(l["legible"] for l in after),
             "unreadable": sum(not l["legible"] for l in after)}
    if (stats["boxes"], stats["legible"], stats["unreadable"]) != EXPECTED_PER_SAMPLE[sid]:
        raise ValueError(f"Unexpected per-sample stats for {sid}: {stats}")
    if len(merges_out) != len(merge_groups):
        raise ValueError(f"Merge group output count mismatch for {sid}")
    amount = ctx["amount_map"][sid]
    if reuse and amount["visual_total_amount"] != ctx["prior"][sid]["prior_total_amount"]:
        raise ValueError(f"Reused amount differs from prior for {sid}")
    return {
        "sample_id": sid, "task_id": task_id, "width": width, "height": height,
        "draft_origin": draft["draft_origin"],
        "result": result, "lines": after, "line_meta": items, "dropped": dropped,
        "additions": additions, "merges": merges_out,
        "auto_text_normalizations": auto_norms,
        "total_amount": amount["visual_total_amount"],
        "amount_review": amount, "stats": stats,
    }


def main() -> None:
    validate_only = "--validate" in sys.argv[1:]
    outputs = [AMT_CSV, AMT_JSON, APPLY_AUDIT, FINAL_PLAN, EXPORT,
               SUMMARY, CONFIRM_EVIDENCE, TASK_MAPPING_CSV]
    if not validate_only:
        for path in outputs:
            if path.exists():
                raise FileExistsError(f"Refusing to overwrite: {path}")
    ctx = validate_details(validate_inputs())
    samples = [build_sample(ctx, sid) for sid in ctx["selected"]]
    by_sid = {s["sample_id"]: s for s in samples}
    totals = Counter()
    for s in samples:
        totals.update(s["stats"])
    if {k: totals[k] for k in ("boxes", "legible", "unreadable")} != {
            "boxes": EXPECTED_FINAL["boxes"], "legible": EXPECTED_FINAL["legible"],
            "unreadable": EXPECTED_FINAL["unreadable"]}:
        raise ValueError(f"Unexpected final counts: {dict(totals)}")
    dropped_total = sum(len(s["dropped"]) for s in samples)
    additions_total = sum(len(s["additions"]) for s in samples)
    merges_total = sum(len(s["merges"]) for s in samples)
    if dropped_total != EXPECTED_DROPPED or additions_total != EXPECTED_ADDITIONS \
            or merges_total != EXPECTED_MERGES:
        raise ValueError(f"Unexpected dropped/additions/merges: {dropped_total}/{additions_total}/{merges_total}")
    text_decisions = Counter(r["decision"] for r in ctx["text_map"].values())
    if dict(text_decisions) != EXPECTED_TEXT_DECISIONS:
        raise ValueError(f"Unexpected text decisions: {dict(text_decisions)}")
    text_edits = [{
        "sample_id": sid, "line_no": ln,
        "ocr_text": ctx["line_map"][(sid, ln)]["ocr_text"],
        "final_text": r["final_text"], "note": r["note"],
        "raw_final_text": r["raw_final_text"],
        "normalized_fullwidth": r["raw_final_text"] != r["final_text"],
        "is_reused_rd3": sid in REUSED_SAMPLES,
    } for (sid, ln), r in ctx["text_map"].items()
        if r["decision"] == "确认可读" and r["final_text"] != ctx["line_map"][(sid, ln)]["ocr_text"]]
    if len(text_edits) != EXPECTED_TEXT_EDITS:
        raise ValueError(f"Expected {EXPECTED_TEXT_EDITS} text edits, got {len(text_edits)}")
    auto_norms_flat = [n for s in samples for n in s["auto_text_normalizations"]]
    if len(auto_norms_flat) != 1 or auto_norms_flat[0]["sample_id"] != "cord_train_0338" \
            or auto_norms_flat[0]["line_no"] != 9 or auto_norms_flat[0]["normalized_text"] != ".22,000":
        raise ValueError(f"Unexpected auto OCR normalizations: {auto_norms_flat}")

    # 复用 9 张 ds-rd3-v1 已复核图：7 张通过图精确复制先验（含顺序/ID/bbox/文本），
    # 0158/0373 保留先验 line_id/bbox/文本，仅按 A 备注增删。
    reuse_meta = {}
    for sid in sorted(REUSED_SAMPLES):
        prior = ctx["prior"][sid]
        s = by_sid[sid]
        prior_lines = prior["prior_lines"]
        prior_by_id = prior["prior_by_id"]
        kept_prior_ids = [m["prior_line_id"] for m in s["line_meta"] if m.get("prior_line_id")]
        kept_prior_ids = list(dict.fromkeys(kept_prior_ids))
        prior_order = [pl["line_id"] for pl in prior_lines]
        if kept_prior_ids != [pid for pid in prior_order if pid in set(kept_prior_ids)]:
            raise ValueError(f"Reused lines do not preserve ds-rd3-v1 order: {sid}")
        for m in s["line_meta"]:
            pid = m.get("prior_line_id")
            if not pid:
                continue
            pl = prior_by_id[pid]
            if list(m["bbox"]) != list(pl["bbox"]) or m["text"] != pl["text"] \
                    or bool(m["legible"]) != bool(pl["legible"]):
                raise ValueError(f"Reused line differs from ds-rd3-v1 for {sid} {pid}")
        exact = sid in PASSED_IMAGES
        if exact:
            final_seq = [(m["line_id"], list(m["bbox"]), m["text"], m["legible"]) for m in s["line_meta"]]
            prior_seq = [(pl["line_id"], list(pl["bbox"]), pl["text"], bool(pl["legible"])) for pl in prior_lines]
            if final_seq != prior_seq:
                raise ValueError(f"Passed image is not an exact copy of ds-rd3-v1: {sid}")
        reuse_meta[sid] = {
            "prior_snapshot": PRIOR_SNAPSHOT_NAME,
            "prior_annotation": f"data/snapshots/{PRIOR_SNAPSHOT_NAME}/annotations/{sid}.json",
            "prior_annotation_sha256": prior["prior_annotation_sha256"],
            "prior_total_amount": prior["prior_total_amount"],
            "prior_line_count": prior["prior_line_count"],
            "prior_line_ids": prior_order,
            "draft_order_equals_prior": prior["draft_order_equals_prior"],
            "copy_mode": "exact_copy_prior_lines" if exact else "prior_line_ids_reused_with_edits",
            "removed_line_nos": sorted(IMAGE_DELETIONS[sid]),
            "added_boxes": [{"line_no": m.get("line_no"), "line_id": m["line_id"],
                             "bbox_px": m["bbox"], "text": m["text"]}
                            for m in s["line_meta"] if m["origin"] == "added"],
            "kept_prior_line_ids": kept_prior_ids,
            "final_stats": s["stats"],
            "total_amount": s["total_amount"],
            "amount_reconfirmed_equal_prior": s["total_amount"] == prior["prior_total_amount"],
        }

    if validate_only:
        print(json.dumps({
            "mode": "validate_only", "counts": {k: totals[k] for k in ("boxes", "legible", "unreadable")},
            "dropped": dropped_total, "additions": additions_total, "merges": merges_total,
            "text_decisions": dict(text_decisions), "text_edits": len(text_edits),
            "auto_text_normalizations": auto_norms_flat,
            "text_normalizations": ctx["text_normalizations"],
            "human_judged_amounts": ctx["human_judged_amounts"],
            "reused_copy_modes": {sid: m["copy_mode"] for sid, m in reuse_meta.items()},
            "per_sample": {s["sample_id"]: s["stats"] for s in samples},
        }, ensure_ascii=False, indent=2))
        return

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

    settings = local_env()
    live_tasks = {t["data"]["sample_id"]: t
                  for t in paged(settings, f"/api/tasks/?project={PROJECT_ID}&page_size=100")}
    if len(live_tasks) != 20 or set(live_tasks) != set(ctx["selected"]):
        raise ValueError("Project 10 tasks differ from FB2 selection")
    for sid in ctx["selected"]:
        task = api(settings, "GET", f"/api/tasks/{live_tasks[sid]['id']}/")
        if task["id"] != ctx["task_ids"][sid]:
            raise ValueError(f"Task ID mismatch for {sid}")
        if task["data"].get("selection_branch") != BRANCH or task["data"].get("selection_round") != ROUND:
            raise ValueError(f"Task branch metadata changed for {sid}")
        if task["data"].get("feedback_id") != ctx["task_by_sid"][sid]["feedback_id"] \
                or task["data"].get("prediction_id") != ctx["task_by_sid"][sid]["prediction_id"]:
            raise ValueError(f"Task feedback/prediction identity changed for {sid}")
        if [a for a in task.get("annotations", []) if not a.get("was_cancelled")]:
            raise ValueError(f"Task already has annotation before apply: {sid}")
        preds = task.get("predictions") or []
        if not preds:
            raise ValueError(f"Task has no prelabel prediction: {sid}")
        expected_model = "reused-ds-rd3-v1-reviewed-v1" if sid in REUSED_SAMPLES \
            else "paddleocr-3.2.0-pretrained-en-v000"
        if preds[0].get("model_version") != expected_model:
            raise ValueError(f"Unexpected prediction model for {sid}: {preds[0].get('model_version')!r}")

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

    exported = api(settings, "GET", f"/api/projects/{PROJECT_ID}/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(exported, list) or len(exported) != 20:
        raise ValueError("Expected 20 exported tasks")
    export_by_sid = {t["data"].get("sample_id"): t for t in exported}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(ctx["selected"]):
        raise ValueError("Export sample identities differ")
    export_counts = Counter()
    export_rounds, export_branches = set(), set()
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
    if export_branches != {BRANCH} or export_rounds != {ROUND}:
        raise ValueError("Export branch/round metadata changed")
    if {k: export_counts[k] for k in ("images", "boxes", "legible", "unreadable")} != EXPECTED_FINAL:
        raise ValueError(f"Export counts differ: {dict(export_counts)}")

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
    human_judged = ctx["human_judged_amounts"]
    shown_changes = [{
        "sample_id": r["sample_id"],
        "shown_candidate": by_sid[r["sample_id"]]["amount_review"]["shown_candidate_amount"],
        "final": r["visual_total_amount"],
        "ai_confidence": by_sid[r["sample_id"]]["amount_review"]["ai_confidence"],
    } for r in amount_rows
        if by_sid[r["sample_id"]]["amount_review"]["shown_candidate_amount"] != r["visual_total_amount"]]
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
        "method": "A 在本地 FB2 金额确认页对照原图/总额区放大裁图逐行确认；20/20 均为“确认”且非空。"
                  "确认表 reviewer 未填，按 A 本人操作补记；review_note 空白处在审计中引用确认页证据行。"
                  "其中 3 张“需你判”候选由 A 确认；9 张 ds-rd3-v1 复用图金额与先验一致。",
        "candidate_rows_requiring_human_judgement": human_judged,
        "human_judged_values": {sid: by_sid[sid]["amount_review"]["visual_total_amount"] for sid in human_judged},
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
            "reused_from_rd3": r["sample_id"] in REUSED_SAMPLES,
        } for r in amount_rows],
        "reviewer_blank_in_raw_csv": reviewer_blank_note,
    }
    AMT_JSON.write_text(json.dumps(amount_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    image_summary = []
    for sid in ctx["selected"]:
        row = ctx["image_map"][sid]
        image_summary.append({
            "sample_id": sid, "decision": row["decision"], "note": row["note"],
            "deleted_lines": sorted(IMAGE_DELETIONS[sid]),
            "added_boxes": ADDITIONS.get(sid, []),
            "merge_groups": MERGE_GROUPS.get(sid, []),
            "draft_origin": by_sid[sid]["draft_origin"],
            "reused_from_rd3": sid in REUSED_SAMPLES,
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
    if len(image_only_deletions) != 5 or text_only_deletions:
        raise ValueError(f"Unexpected deletion split: image_only={len(image_only_deletions)}, text_only={len(text_only_deletions)}")
    additions_flat = [{
        "sample_id": sid, "line_id": item["line_id"], "text": item["text"],
        "bbox_px": item["bbox"], "anchor_line_no": a["anchor"], "where": a["where"],
        "source": a["source"],
    } for sid in ctx["selected"]
        for a, item in zip(ADDITIONS.get(sid, []),
                           [i for i in by_sid[sid]["line_meta"] if i["origin"] == "added"])]
    if len(additions_flat) != EXPECTED_ADDITIONS:
        raise ValueError("Addition evidence count mismatch")
    merges_flat = [{
        **m, "member_bboxes_px": ctx["merges"][i]["member_bboxes_px"],
        "member_decisions": ctx["merges"][i]["member_decisions"],
        "member_final_texts": ctx["merges"][i]["member_final_texts"],
        "member_notes": ctx["merges"][i]["member_notes"],
    } for i, m in enumerate([m for sid in ctx["selected"] for m in by_sid[sid]["merges"]])]

    apply_audit = {
        "applied_at": applied_at, "project_id": PROJECT_ID, "project_title": PROJECT_TITLE,
        "dataset_branch": BRANCH, "round": ROUND, "model_version": MODEL_VERSION,
        "raw_filled_csvs": raw_meta,
        "reviewer_source": reviewer_blank_note,
        "rd3_reuse": reuse_meta,
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "edited_rows": text_edits,
            "normalized_fullwidth_rows": ctx["text_normalizations"],
            "empty_notes_rows": sum(1 for r in ctx["text_map"].values() if not r["note"]),
            "non_empty_notes": {f"{k[0]}#L{k[1]}": r["note"] for k, r in ctx["text_map"].items() if r["note"]},
            "reviewed_at_values": sorted({r["reviewed_at"].strip() for r in ctx["text_map"].values()}),
            "template_sha256": sha_file(TEXT_TEMPLATE),
        },
        "image_check": image_summary,
        "image_only_deletions": image_only_deletions,
        "deletions_confirmed_by_both_tables": conflicts,
        "text_only_deletions": text_only_deletions,
        "custom_merges": merges_flat,
        "merged_member_text_deletes": ctx["merged_member_text_deletes"],
        "draft_rows_total": sum(len(s["lines"]) for s in ctx["draft_by_sid"].values()),
        "draft_rows_deleted_total": dropped_total,
        "additions": additions_flat,
        "auto_text_normalizations": auto_norms_flat,
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewed_at": amount_reviewed_at,
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "values": {r["sample_id"]: r["visual_total_amount"] for r in amount_rows},
        },
        "per_sample": {s["sample_id"]: {
            "task_id": s["task_id"], "annotation_id": annotation_ids[s["sample_id"]],
            "draft_origin": s["draft_origin"], "stats": s["stats"],
            "total_amount": s["total_amount"], "dropped": s["dropped"],
            "additions": s["additions"], "merges": s["merges"], "lines": s["lines"],
        } for s in samples},
    }
    APPLY_AUDIT.write_text(json.dumps(apply_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    final_plan = {
        "kind": "a_fb2_final_plan_v1", "applied_at": applied_at, "project_id": PROJECT_ID,
        "project_url": ctx["review"]["project_url"],
        "dataset_branch": BRANCH, "round": ROUND, "model_version": MODEL_VERSION,
        "selection_sha256": SELECTION_SHA, "protocol_sha256": PROTOCOL_SHA,
        "parent_intended": PARENT_INTENDED,
        "rd3_reuse": reuse_meta,
        "raw_filled_csvs": raw_meta,
        "export_sha256": sha_file(EXPORT),
        "text_template_sha256": sha_file(TEXT_TEMPLATE),
        "amount_audit_csv_sha256": amount_audit["audit_csv_sha256"],
        "timing": {"actual_manual_seconds": None,
                   "timing_log_csv": "data/handoffs/a_fb2_timing_log_v1.csv",
                   "timing_log_sha256": sha_file(TIMING_LOG),
                   "note": "A 使用本地 HTML 确认页批量填写 3 份表，未逐图记录起止/暂停/恢复时间；前瞻计时模板保持空白，不估算、不倒填。"},
        "samples": [{
            "sample_id": s["sample_id"], "task_id": s["task_id"],
            "annotation_id": annotation_ids[s["sample_id"]],
            "width": s["width"], "height": s["height"],
            "draft_origin": s["draft_origin"],
            "total_amount": s["total_amount"], "amount_review": s["amount_review"],
            "stats": s["stats"], "lines": s["lines"],
            "line_meta": s["line_meta"], "dropped": s["dropped"],
            "additions": s["additions"], "merges": s["merges"],
            "auto_text_normalizations": s["auto_text_normalizations"],
        } for s in samples],
    }
    FINAL_PLAN.write_text(json.dumps(final_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with TASK_MAPPING_CSV.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "rank", "sample_id", "feedback_id", "prediction_id", "task_id",
            "annotation_id", "project_id", "selection_branch", "selection_round",
            "draft_origin", "reused_from_rd3", "boxes", "legible", "unreadable",
            "total_amount", "amount_reviewer", "amount_reviewed_at"])
        writer.writeheader()
        for idx, s in enumerate(samples, 1):
            meta = ctx["task_by_sid"][s["sample_id"]]
            writer.writerow({
                "rank": idx, "sample_id": s["sample_id"],
                "feedback_id": meta["feedback_id"], "prediction_id": meta["prediction_id"],
                "task_id": s["task_id"],
                "annotation_id": annotation_ids[s["sample_id"]], "project_id": PROJECT_ID,
                "selection_branch": BRANCH, "selection_round": ROUND,
                "draft_origin": s["draft_origin"],
                "reused_from_rd3": s["sample_id"] in REUSED_SAMPLES,
                "boxes": s["stats"]["boxes"], "legible": s["stats"]["legible"],
                "unreadable": s["stats"]["unreadable"], "total_amount": s["total_amount"],
                "amount_reviewer": REVIEWER, "amount_reviewed_at": amount_reviewed_at,
            })

    image_deleted_total = sum(len(IMAGE_DELETIONS[s]) for s in ctx["selected"])
    summary = {
        "kind": "A_fb2_review_export_summary_v1",
        "dataset_branch": BRANCH, "round": ROUND, "model_version": MODEL_VERSION,
        "project_id": PROJECT_ID,
        "selection_sha256": SELECTION_SHA, "protocol_sha256": PROTOCOL_SHA,
        "export_sha256": sha_file(EXPORT),
        "counts": {k: export_counts[k] for k in ("images", "boxes", "legible", "unreadable")},
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "FB2 20 张中 11 张新图以 PaddleOCR 3.2.0 预训练模型草稿（69 条不确定行由 A 逐行确认）为起点，"
                                     "9 张复用 ds-rd3-v1 已复核标注（7 张整图通过者精确复制先验，0158/0373 由 A 复核并增删/补框）；"
                                     "A 确认 69 条不确定行（确认可读 31 含改字 15、删除框 29、标记不可读 9），20 张整图检查（通过 7/需修正 13，"
                                     "删 31 行、补 8 框、0102 按 A 要求合并 5 组、规范 1 条全角逗号与 1 条自动行中点）；"
                                     "高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证。",
        "amount_review_complete": True,
        "amount_review": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_reviewed_at,
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "human_judged_values": amount_audit["human_judged_values"],
            "changed_vs_shown_candidate": len(shown_changes),
            "reused_prior_consistent": all(m["amount_reconfirmed_equal_prior"] for m in reuse_meta.values()),
            "note": "20/20 由 A 在金额确认页对照放大裁图确认（其中 0102/0338/0541 为需你判候选，A 确认候选值；"
                    "9 张 ds-rd3-v1 复用图金额与先验一致）；原始 CSV reviewer 列空白，按 A 本人提交补记。",
        },
        "human_confirmation": {
            "source_csvs": raw_meta,
            "text_rows": len(ctx["text_map"]), "text_decisions": dict(text_decisions),
            "text_edited_rows": len(text_edits),
            "text_fullwidth_normalized": ctx["text_normalizations"],
            "image_check_rows": len(image_summary),
            "image_passed": sorted(PASSED_IMAGES),
            "image_needs_fix": [sid for sid in ctx["selected"]
                                if ctx["image_map"][sid]["decision"] == "需修正"],
            "additions": additions_flat, "custom_merges": merges_flat,
            "auto_text_normalizations": auto_norms_flat,
            "image_deleted_boxes_total": image_deleted_total,
            "draft_deleted_rows_total": dropped_total,
            "overlap_text_confirm_vs_image_delete": len(conflicts),
            "image_only_deleted_boxes": len(image_only_deletions),
            "text_only_deleted_boxes": len(text_only_deletions),
            "superseded_readable_by_image_check": superseded_readable,
            "rd3_reuse": reuse_meta,
            "reviewer_source": reviewer_blank_note,
        },
        "timing": {
            "actual_manual_seconds": None,
            "timing_log_sha256": sha_file(TIMING_LOG),
            "note": "A 使用本地确认页批量填写 3 份表；未知逐图耗时，前瞻计时模板保持空白，未估算或倒填。",
        },
        "per_sample_counts": {s["sample_id"]: s["stats"] for s in samples},
        "note": "项目 10 最终 20/20 人工标注经公开 API 写入并导出回读核对；11 张新图预标注来源为 PaddleOCR 预训练模型，"
                "9 张复用图为 ds-rd3-v1 已人工复核标注的复用草稿（不是 FB1 模型推理）；未把 C 修正或 B 建议直接当真值。",
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    confirm_evidence = {
        "kind": "A_fb2_human_confirmation_v1", "created_at": applied_at,
        "project_id": PROJECT_ID, "selection_sha256": SELECTION_SHA,
        "protocol_sha256": PROTOCOL_SHA,
        "source_csvs": raw_meta,
        "text_confirmation": {
            "rows": len(ctx["text_map"]), "decisions": dict(text_decisions),
            "edited_rows": len(text_edits),
            "normalized_fullwidth_rows": ctx["text_normalizations"],
            "reviewed_at": sorted({r["reviewed_at"].strip() for r in ctx["text_map"].values()}),
        },
        "image_check": {
            "rows": len(image_summary),
            "passed": sorted(PASSED_IMAGES),
            "needs_fix": [sid for sid in ctx["selected"]
                          if ctx["image_map"][sid]["decision"] == "需修正"],
            "total_extra_boxes_deleted": image_deleted_total,
            "draft_deleted_rows_total": dropped_total,
            "overlap_text_confirm_vs_image_delete": len(conflicts),
            "image_only_deleted_boxes": len(image_only_deletions),
            "text_only_deleted_boxes": len(text_only_deletions),
            "superseded_readable_by_image_check": superseded_readable,
            "added_boxes": additions_flat,
            "custom_merges": merges_flat,
            "reviewed_at": sorted({r["reviewed_at"].strip() for r in ctx["image_map"].values()}),
        },
        "amount_confirmation": {
            "rows": len(amount_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_reviewed_at,
            "audit_csv": "data/audits/a_fb2_amount_review_v1.csv",
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "human_judged_values": amount_audit["human_judged_values"],
        },
        "rd3_reuse": reuse_meta,
        "auto_text_normalizations": auto_norms_flat,
        "reviewer_source": reviewer_blank_note,
        "timing": summary["timing"],
        "final_counts": summary["counts"],
        "note": "所有最终文字/框/可读性以项目 10 最终导出与私有最终计划为准；原始用户 CSV 归档副本未修改；未把 C 修正或 B 建议直接当真值。",
    }
    CONFIRM_EVIDENCE.write_text(json.dumps(confirm_evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "export": str(EXPORT), "export_sha256": final_plan["export_sha256"],
        "counts": summary["counts"], "text_decisions": dict(text_decisions),
        "text_edited_rows": len(text_edits), "extra_deleted_total": image_deleted_total,
        "draft_deleted_rows": dropped_total, "additions": len(additions_flat),
        "merges": len(merges_flat), "amounts_reliable": amount_audit["reliable_non_null"],
        "conflicts": len(conflicts), "final_plan": str(FINAL_PLAN),
        "annotation_ids": annotation_ids,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
