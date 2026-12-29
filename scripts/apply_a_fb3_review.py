"""Apply A's FB3 human review (3 filled CSVs) to Label Studio project 11.

Usage: python scripts/apply_a_fb3_review.py [--validate-only|--apply]
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT, api, local_env, paged

PROJECT_ID = 11
PROJECT_URL = "http://127.0.0.1:8080/projects/11/data"
BRANCH, ROUND, MODEL_VERSION = "FB", 3, "FB2"
PARENT = "ds-fb2-v1"
REVIEWER = "陈泳锟"

REVIEW_PLAN = ROOT / "data/handoffs/a_fb3_review_plan.json"
DRAFT_PLAN = ROOT / "data/handoffs/a_fb3_ai_draft_plan.json"
SELECTION = ROOT / "data/handoffs/received_from_B/FB3_20261228/package/FB3.json"
IMAGES = ROOT / "data/snapshots/ds-fb2-v1/images"
TEXT_TEMPLATE = ROOT / "data/audits/a_fb3_text_confirm_v1.csv"
IMAGE_TEMPLATE = ROOT / "data/audits/a_fb3_image_check_v1.csv"
AMOUNT_TEMPLATE = ROOT / "data/audits/a_fb3_amount_confirm_v1.csv"

WS = ROOT.parent
FILES = {
    "text": WS / "a_fb3_text_confirm_v1_filled.csv",
    "image": WS / "a_fb3_image_check_v1_filled.csv",
    "amount": WS / "a_fb3_amount_confirm_v1_filled.csv",
}
ARCHIVE = ROOT / "data/handoffs/received_from_user/fb3_confirm_20261228"
EXPORT = ROOT / "data/handoffs/a_fb3_review_export_final_v1.json"
FINAL_PLAN = ROOT / "data/handoffs/a_fb3_final_plan.json"
SUMMARY = ROOT / "docs/evidence/A_fb3_review_export_summary_v1.json"
CONFIRM_EV = ROOT / "docs/evidence/A_fb3_human_confirmation_v1.json"
TASK_MAPPING = ROOT / "docs/evidence/A_fb3_task_mapping_v1.csv"
AMT_CSV = ROOT / "data/audits/a_fb3_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_fb3_amount_apply_v1.json"
TIMING_LOG = ROOT / "data/handoffs/a_fb3_timing_log_v1.csv"

EXPECTED_COLUMNS = {
    "text": ["rank", "sample_id", "line_no", "bbox_px", "ocr_text", "ocr_score",
             "flag_reason", "decision", "final_text", "note", "reviewer", "reviewed_at"],
    "image": ["sample_id", "decision", "note", "reviewer", "reviewed_at"],
    "amount": ["rank", "sample_id", "decision", "final_amount", "review_note",
               "reviewer", "reviewed_at", "ai_candidate_amount", "ai_confidence"],
}
TEMPLATE_COLUMNS = {
    "text": ["rank", "sample_id", "line_no", "bbox_px", "crop", "ocr_text", "ocr_score",
             "flag_reason", "suggestion", "decision", "final_text", "note"],
    "amount": ["rank", "sample_id", "task_url", "preview", "amount_crop", "crop_px",
               "ai_candidate_amount", "ai_alt_amount", "ai_evidence_line", "ai_confidence",
               "ai_note", "final_amount", "decision", "review_note"],
}
FULLWIDTH_MAP = {"，": ",", "：": ":", "；": ";", "（": "(", "）": ")", "－": "-"}
AUTO_OCR_MAP = {"\u00b7": ".", "\u2013": "-", "\u2014": "-"}
AMOUNT_RE = __import__("re").compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")

# A's image-check remarks -> explicit edits (line numbers are draft line_no shown in overlay).
EXPECTED_IMAGE_NOTES = {
    "cord_train_0544": "1到11多余，81也多余",
    "cord_train_0625": "1和2多余",
    "cord_train_0555": "第七个和第2个中间还有一个0没有框",
    "cord_train_0777": "小票的最左边有很多的数字1这种没有标",
    "cord_train_0717": "1和2多余，4，6，8的左边都有一个1没有框",
    "cord_train_0695": "1到10都多余",
    "cord_train_0545": "1，2，27多余，然后25和26中间有一个7没有框到",
    "cord_train_0464": "1，2，3多余",
    "cord_train_0733": "第七个的右边有一个0没有框",
}
IMAGE_DELETIONS = {
    "cord_train_0544": set(range(1, 12)) | {81},
    "cord_train_0625": {1, 2},
    "cord_train_0695": set(range(1, 11)),
    "cord_train_0545": {1, 2, 27},
    "cord_train_0464": {1, 2, 3},
    "cord_train_0717": {1, 2},
}
# Additions located from C's frozen FB2 prediction boxes / enlarged original-image crops.
ADDITIONS = {
    "cord_train_0555": [{
        "anchor": 2, "where": "after", "bbox_px": [606, 630, 628, 658], "text": "0",
        "source": "A备注“第七个和第2个中间还有一个0没有框”；按C预测框[608,630,627,656]取整",
    }],
    "cord_train_0717": [
        {"anchor": 4, "where": "before", "bbox_px": [167, 590, 185, 620], "text": "1",
         "source": "A备注“4，6，8的左边都有一个1没有框”；按C预测框取整"},
        {"anchor": 6, "where": "before", "bbox_px": [165, 624, 188, 657], "text": "1",
         "source": "A备注“4，6，8的左边都有一个1没有框”；按C预测框取整"},
        {"anchor": 8, "where": "before", "bbox_px": [167, 660, 185, 689], "text": "1",
         "source": "A备注“4，6，8的左边都有一个1没有框”；按C预测框取整"},
    ],
    "cord_train_0545": [{
        "anchor": 25, "where": "after", "bbox_px": [403, 967, 428, 997], "text": "7",
        "source": "A备注“25和26中间有一个7没有框到”；按原图放大裁片定位",
    }],
    "cord_train_0733": [{
        "anchor": 7, "where": "after", "bbox_px": [316, 402, 328, 420], "text": "0",
        "source": "A备注“第七个的右边有一个0没有框”；按原图放大裁片定位",
    }],
    "cord_train_0777": [
        {"anchor": 8, "where": "before", "bbox_px": [213, 447, 228, 476], "text": "1",
         "source": "A备注“小票最左边有很多数字1这种没有标”；按原图放大裁片定位"},
        {"anchor": 10, "where": "before", "bbox_px": [213, 499, 228, 530], "text": "1",
         "source": "A备注“小票最左边有很多数字1这种没有标”；按原图放大裁片定位"},
        {"anchor": 13, "where": "before", "bbox_px": [202, 581, 216, 614], "text": "1",
         "source": "A备注“小票最左边有很多数字1这种没有标”；按原图放大裁片定位"},
        {"anchor": 17, "where": "before", "bbox_px": [199, 673, 213, 703], "text": "1",
         "source": "A备注“小票最左边有很多数字1这种没有标”；按原图放大裁片定位"},
        {"anchor": 26, "where": "before", "bbox_px": [196, 891, 211, 921], "text": "1",
         "source": "A备注“小票最左边有很多数字1这种没有标”；按原图放大裁片定位"},
    ],
}


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path) -> str:
    return sha_bytes(path.read_bytes())


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def read_csv_checked(path: Path, kind: str) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != EXPECTED_COLUMNS[kind]:
            raise ValueError(f"Unexpected {kind} CSV columns: {reader.fieldnames}")
        return list(reader)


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


def overlap(a: list[int], b: list[int]) -> int:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return max(0, w) * max(0, h)


def build_sample(sid: str, task_id: int, draft: dict, text_map: dict, amount: dict) -> dict:
    width, height = draft["width"], draft["height"]
    with Image.open(IMAGES / f"{sid}.png") as im:
        if im.size != (width, height):
            raise ValueError(f"Image size differs from draft for {sid}")
    lines_by_no = {l["line_no"]: l for l in draft["lines"]}
    image_deletions = IMAGE_DELETIONS.get(sid, set())
    missing = image_deletions - set(lines_by_no)
    if missing:
        raise ValueError(f"Image deletion refers to missing draft lines {sid}: {sorted(missing)}")
    additions = ADDITIONS.get(sid, [])
    for add in additions:
        if add["anchor"] not in lines_by_no:
            raise ValueError(f"Addition anchor missing for {sid}: {add}")
    text_deleted = {ln for (s, ln), r in text_map.items()
                    if s == sid and r["decision"] == "删除框"}
    deleted = image_deletions | text_deleted
    items, dropped, added_used, auto_norms, text_edits = [], [], set(), [], []

    def add_new(add: dict, index: int) -> None:
        rid = hashlib.sha256(
            f"{sid}|NEW{index}|{add['bbox_px']}|{add['text']}".encode()).hexdigest()[:12]
        items.append({"line_id": rid, "bbox": list(add["bbox_px"]), "text": add["text"],
                      "legible": True, "origin": "added", "new_no": index,
                      "anchor_line_no": add["anchor"], "where": add["where"],
                      "source_note": add["source"]})

    for ln in sorted(lines_by_no):
        before = [a for a in additions if a["anchor"] == ln and a["where"] == "before"]
        after = [a for a in additions if a["anchor"] == ln and a["where"] == "after"]
        for add in before:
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
            for add in after:
                idx = additions.index(add) + 1
                add_new(add, idx)
                added_used.add(idx)
            continue
        line = lines_by_no[ln]
        rid = hashlib.sha256(f"{sid}|L{ln}".encode()).hexdigest()[:12]
        if line["status"] == "uncertain":
            row = text_map[(sid, ln)]
            if row["decision"] not in {"确认可读", "标记不可读"}:
                raise ValueError(f"Kept uncertain line has bad decision: {sid} L{ln}")
            legible = row["decision"] == "确认可读"
            text = row["final_text"].strip() if legible else ""
            if legible and row["final_text"].strip() != row["ocr_text"].strip():
                text_edits.append({"sample_id": sid, "line_no": ln,
                                   "ocr_text": row["ocr_text"], "final_text": text})
            items.append({"line_id": rid, "bbox": list(line["bbox_px"]), "text": text,
                          "legible": legible, "origin": "draft", "line_no": ln,
                          "draft_status": "uncertain", "text_confirm_decision": row["decision"],
                          "draft_line_id": line.get("line_id"), "override_note": None})
        else:
            raw = line["ocr_text"].strip()
            norm = raw
            for source, replacement in {**FULLWIDTH_MAP, **AUTO_OCR_MAP}.items():
                norm = norm.replace(source, replacement)
            if norm != raw:
                auto_norms.append({"sample_id": sid, "line_no": ln, "raw_ocr_text": raw,
                                   "normalized_text": norm})
            legible = bool(line.get("legible", True))
            if not legible:
                if raw:
                    raise ValueError(f"Unreadable auto line has OCR text in {sid} L{ln}: {raw!r}")
                norm = ""
            items.append({"line_id": rid, "bbox": list(line["bbox_px"]), "text": norm,
                          "legible": legible, "origin": "draft", "line_no": ln,
                          "draft_status": "auto" if legible else "auto_unreadable",
                          "draft_line_id": line.get("line_id"), "override_note": None,
                          "prior_line_id": line.get("prior_line_id"),
                          "prior_snapshot": line.get("prior_snapshot")})
        for add in after:
            idx = additions.index(add) + 1
            add_new(add, idx)
            added_used.add(idx)
    if added_used != set(range(1, len(additions) + 1)):
        raise ValueError(f"Not all additions inserted for {sid}")

    seen_ids, seen_boxes = set(), set()
    for item in items:
        b = item["bbox"]
        if item["line_id"] in seen_ids:
            raise ValueError(f"Duplicate line_id in {sid}: {item['line_id']}")
        if tuple(b) in seen_boxes:
            raise ValueError(f"Duplicate bbox in {sid}: {b}")
        if not (0 <= b[0] < b[2] <= width and 0 <= b[1] < b[3] <= height):
            raise ValueError(f"Out-of-bounds box in {sid}: {b}")
        for other in items:
            if other is item:
                continue
            if overlap(b, other["bbox"]) > 0 and (
                    item["origin"] == "added" or other["origin"] == "added"):
                raise ValueError(f"Added box overlaps existing in {sid}: {item} vs {other}")
        if item["legible"] and not item["text"].strip():
            raise ValueError(f"Readable line without text in {sid} L{item.get('line_no')}")
        if not item["legible"] and item["text"]:
            raise ValueError(f"Unreadable line with text in {sid}")
        if any(not (32 <= ord(ch) < 127) for ch in item["text"]):
            raise ValueError(f"Non-ASCII text in {sid}: {item['text']!r}")
        seen_ids.add(item["line_id"])
        seen_boxes.add(tuple(b))

    result = []
    for item in items:
        box = pct_box(item["bbox"], width, height)
        regions = make_region(item["line_id"], box, item["text"], item["legible"], width, height)
        result.extend(regions)
    after_lines = reviewed_lines({"id": task_id, "annotations": [{"result": result}]},
                                 width, height)
    if len(after_lines) != len(items):
        raise ValueError(f"Line count changed during region build for {sid}")
    for expected, actual in zip(items, after_lines):
        if (actual["line_id"], actual["bbox"], actual["text"], actual["legible"]) != (
                expected["line_id"], expected["bbox"], expected["text"], expected["legible"]):
            raise ValueError(f"Percent round-trip mismatch in {sid}: {expected} vs {actual}")

    lines_out = [{"line_id": i["line_id"], "bbox": list(i["bbox"]),
                  "text": i["text"], "legible": bool(i["legible"])} for i in items]
    stats = {"boxes": len(lines_out),
             "legible": sum(1 for l in lines_out if l["legible"]),
             "unreadable": sum(1 for l in lines_out if not l["legible"])}
    return {
        "sample_id": sid, "task_id": task_id, "width": width, "height": height,
        "draft_origin": draft.get("draft_origin"),
        "total_amount": amount["final_amount"].strip(),
        "amount_review": amount,
        "stats": stats, "lines": lines_out, "result": result,
        "line_meta": items, "dropped": dropped,
        "additions": [dict(a, added_line=items[[i["origin"] for i in items].index("added") + k])
                      for k, a in enumerate(additions)],
        "merges": [], "auto_text_normalizations": auto_norms, "text_edits": text_edits,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--validate-only", action="store_true")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    if args.validate_only == args.apply:
        raise SystemExit("Specify exactly one of --validate-only / --apply")

    review = json.loads(REVIEW_PLAN.read_text(encoding="utf-8"))
    draft_plan = json.loads(DRAFT_PLAN.read_text(encoding="utf-8"))
    selection_bytes = SELECTION.read_bytes()
    selection = json.loads(selection_bytes)
    selected = selection["selected_ids"]
    if review["kind"] != "a_fb3_review_plan_v1" or review["parent_intended"] != PARENT:
        raise ValueError("Unexpected FB3 review plan kind/parent")
    if review["selection_sha256"] != sha_bytes(selection_bytes):
        raise ValueError("FB3 selection hash mismatch")
    if selection["branch"] != BRANCH or selection["round"] != ROUND \
            or selection["model_version"] != MODEL_VERSION:
        raise ValueError("FB3 selection branch/round/model mismatch")
    if len(selected) != 20 or [t["sample_id"] for t in review["tasks"]] != selected:
        raise ValueError("FB3 task list differs from frozen selection")
    task_by_sid = {t["sample_id"]: t for t in review["tasks"]}
    task_ids = {t["sample_id"]: t["task_id"] for t in review["tasks"]}
    draft_by_sid = {s["sample_id"]: s for s in draft_plan["samples"]}
    if [s["sample_id"] for s in draft_plan["samples"]] != selected:
        raise ValueError("Draft order differs from FB3 selection")

    text_rows = read_csv_checked(FILES["text"], "text")
    image_rows = read_csv_checked(FILES["image"], "image")
    amount_rows = read_csv_checked(FILES["amount"], "amount")
    for path, cols in ((TEXT_TEMPLATE, TEMPLATE_COLUMNS["text"]),
                       (AMOUNT_TEMPLATE, TEMPLATE_COLUMNS["amount"])):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            header = next(csv.reader(stream))
        if header != cols:
            raise ValueError(f"Template header differs for {path.name}: {header}")
    template_text = read_csv(TEXT_TEMPLATE)
    template_amount = read_csv(AMOUNT_TEMPLATE)
    if len(text_rows) != len(template_text) or len(amount_rows) != len(template_amount) \
            or len(image_rows) != 20:
        raise ValueError("Filled CSV row counts differ from templates")
    # text template/filled identity check
    filled_text_map = {}
    for idx, (row, tmpl) in enumerate(zip(text_rows, template_text), 1):
        sid, ln = row["sample_id"], int(row["line_no"])
        if (sid, ln) != (tmpl["sample_id"], int(tmpl["line_no"])) or int(row["rank"]) != idx:
            raise ValueError(f"Filled text identity differs from template at rank {idx}")
        line = next(l for l in draft_by_sid[sid]["lines"] if l["line_no"] == ln)
        if row["ocr_text"] != line["ocr_text"] or row["bbox_px"] != tmpl["bbox_px"] \
                or row["flag_reason"] != tmpl["flag_reason"]:
            raise ValueError(f"Filled text row changed template OCR/bbox/flag: {sid} L{ln}")
        if line["status"] != "uncertain":
            raise ValueError(f"Text confirmation row is not uncertain in draft: {sid} L{ln}")
        if row["decision"] not in {"确认可读", "删除框", "标记不可读"}:
            raise ValueError(f"Invalid decision for {sid} L{ln}: {row['decision']!r}")
        if row["decision"] == "确认可读" and not row["final_text"].strip():
            raise ValueError(f"Confirm-readable row missing final_text: {sid} L{ln}")
        if row["decision"] != "确认可读" and row["final_text"].strip():
            raise ValueError(f"Non-readable row has final_text: {sid} L{ln}")
        if not row["reviewed_at"].strip():
            raise ValueError(f"Missing reviewed_at for {sid} L{ln}")
        filled_text_map[(sid, ln)] = row
    # all uncertain draft rows must be present
    uncertain = {(s["sample_id"], l["line_no"]) for s in draft_plan["samples"]
                 for l in s["lines"] if l["status"] == "uncertain"}
    if set(filled_text_map) != uncertain:
        raise ValueError("Text confirmation does not cover all uncertain rows")

    image_map = {}
    for row in image_rows:
        sid = row["sample_id"]
        if sid not in selected or row["decision"] not in {"通过", "需修正"}:
            raise ValueError(f"Bad image-check row for {sid}")
        if not row["reviewed_at"].strip():
            raise ValueError(f"Missing reviewed_at for image {sid}")
        expected_note = EXPECTED_IMAGE_NOTES.get(sid, "")
        if row["note"].strip() != expected_note:
            raise ValueError(f"Unexpected image note for {sid}: {row['note']!r}")
        image_map[sid] = row
    if set(image_map) != set(selected):
        raise ValueError("Image check sample set differs")

    amount_map = {}
    for idx, (row, tmpl) in enumerate(zip(amount_rows, template_amount), 1):
        sid = row["sample_id"]
        if sid != tmpl["sample_id"] or int(row["rank"]) != idx or row["decision"] != "确认":
            raise ValueError(f"Bad amount row for {sid}")
        if row["ai_confidence"] != tmpl["ai_confidence"]:
            raise ValueError(f"Amount row changed template confidence: {sid}")
        if tmpl["ai_candidate_amount"].strip() \
                and row["ai_candidate_amount"] != tmpl["ai_candidate_amount"]:
            raise ValueError(f"Amount row changed template candidate: {sid}")
        if not AMOUNT_RE.fullmatch(row["final_amount"].strip()):
            raise ValueError(f"Invalid final amount for {sid}: {row['final_amount']!r}")
        if not row["reviewed_at"].strip():
            raise ValueError(f"Missing reviewed_at for amount {sid}")
        amount_map[sid] = row

    # Build samples for validation/apply
    samples = [build_sample(sid, task_ids[sid], draft_by_sid[sid], filled_text_map,
                            amount_map[sid]) for sid in selected]
    counts = Counter()
    for s in samples:
        counts.update(s["stats"])
    dropped_total = sum(len(s["dropped"]) for s in samples)
    additions_total = sum(len(s["additions"]) for s in samples)
    text_decisions = Counter(r["decision"] for r in filled_text_map.values())
    text_edits = [e for s in samples for e in s["text_edits"]]
    auto_norms_flat = [n for s in samples for n in s["auto_text_normalizations"]]

    # conflict: text-confirmed readable but image note deletes it
    conflicts = []
    for s in samples:
        sid = s["sample_id"]
        for d in s["dropped"]:
            if d["reason"] == "image_check_extra" and d.get("text_confirm_decision"):
                conflicts.append({"sample_id": sid, **d})
    superseded_readable = [c for c in conflicts if c.get("text_confirm_decision") == "确认可读"]
    if superseded_readable:
        raise ValueError(f"Image check deletes text-confirmed readable rows: {superseded_readable}")

    if args.validate_only:
        print(json.dumps({
            "mode": "validate_only",
            "counts": {k: counts[k] for k in ("boxes", "legible", "unreadable")},
            "per_sample": {s["sample_id"]: s["stats"] for s in samples},
            "dropped": dropped_total, "additions": additions_total,
            "text_decisions": dict(text_decisions), "text_edits": len(text_edits),
            "auto_normalizations": auto_norms_flat,
            "amounts": {s["sample_id"]: s["total_amount"] for s in samples},
            "changed_vs_candidate": [
                {"sample_id": s["sample_id"], "candidate": s["amount_review"]["ai_candidate_amount"],
                 "final": s["total_amount"]} for s in samples
                if s["amount_review"]["ai_candidate_amount"] != s["total_amount"]],
        }, ensure_ascii=False, indent=2))
        return

    ARCHIVE.mkdir(parents=True, exist_ok=True)
    raw_meta = {}
    for kind, src in FILES.items():
        shas = sha_file(src)
        dst = ARCHIVE / src.name
        if dst.exists():
            if sha_file(dst) != shas:
                raise RuntimeError(f"Existing archive copy differs: {dst}")
        else:
            shutil.copyfile(src, dst)
        if sha_file(dst) != shas:
            raise RuntimeError(f"Archive copy changed bytes: {src}")
        raw_meta[kind] = {"source": str(src), "sha256": shas, "bytes": src.stat().st_size,
                          "rows": len(read_csv(src)), "archived_copy": str(dst)}

    settings = local_env()
    live_tasks = {t["data"]["sample_id"]: t
                  for t in paged(settings, f"/api/tasks/?project={PROJECT_ID}&page_size=100")}
    if len(live_tasks) != 20 or set(live_tasks) != set(selected):
        raise ValueError("Project 11 tasks differ from FB3 selection")
    for sid in selected:
        task = api(settings, "GET", f"/api/tasks/{live_tasks[sid]['id']}/")
        if task["id"] != task_ids[sid]:
            raise ValueError(f"Task ID mismatch for {sid}")
        meta = task_by_sid[sid]
        if task["data"].get("selection_branch") != BRANCH \
                or task["data"].get("selection_round") != ROUND \
                or task["data"].get("feedback_id") != meta["feedback_id"] \
                or task["data"].get("prediction_id") != meta["prediction_id"]:
            raise ValueError(f"Task metadata differs for {sid}")
        if [a for a in task.get("annotations", []) if not a.get("was_cancelled")]:
            raise ValueError(f"Task already has annotation before apply: {sid}")
        if not task.get("predictions"):
            raise ValueError(f"Task has no prelabel prediction: {sid}")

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

    exported = api(settings, "GET",
                   f"/api/projects/{PROJECT_ID}/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(exported, list) or len(exported) != 20:
        raise ValueError("Expected 20 exported tasks")
    export_by_sid = {t["data"].get("sample_id"): t for t in exported}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(selected):
        raise ValueError("Export sample identities differ")
    export_counts = Counter()
    for s in samples:
        sid = s["sample_id"]
        task = export_by_sid[sid]
        if task["id"] != s["task_id"]:
            raise ValueError(f"Export task ID differs for {sid}")
        if task["data"].get("selection_branch") != BRANCH \
                or task["data"].get("selection_round") != ROUND:
            raise ValueError(f"Export branch/round differs for {sid}")
        lines = reviewed_lines(task, s["width"], s["height"])
        if normalized(lines) != normalized(s["lines"]):
            raise ValueError(f"Export differs from plan for {sid}")
        export_counts["images"] += 1
        export_counts["boxes"] += len(lines)
        export_counts["legible"] += sum(l["legible"] for l in lines)
        export_counts["unreadable"] += sum(not l["legible"] for l in lines)
    if {k: export_counts[k] for k in ("images", "boxes", "legible", "unreadable")} != {
            "images": 20, "boxes": counts["boxes"], "legible": counts["legible"],
            "unreadable": counts["unreadable"]}:
        raise ValueError(f"Export counts differ: {dict(export_counts)}")

    applied_at = datetime.now(timezone.utc).isoformat()
    export_bytes = (json.dumps(exported, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    EXPORT.write_bytes(export_bytes)

    reviewer_blank_note = ("三份原始 CSV 的 reviewer 列均为空；提交者/操作者为 A 本人陈泳锟，"
                           "故在规范化审计记录中补记 reviewer=陈泳锟，原始 CSV 与归档副本均未修改。")
    amount_audit_rows = []
    for sid in selected:
        row = amount_map[sid]
        amount_audit_rows.append({
            "sample_id": sid, "split": "train_new", "task_url": task_by_sid[sid]["task_url"],
            "visual_total_amount": row["final_amount"].strip(),
            "reviewer": REVIEWER, "reviewed_at": row["reviewed_at"].strip(),
            "review_note": row["review_note"].strip(),
        })
    with AMT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["sample_id", "split", "task_url",
                                                    "visual_total_amount", "reviewer",
                                                    "reviewed_at", "review_note"])
        writer.writeheader()
        writer.writerows(amount_audit_rows)
    amount_reviewed_at = amount_audit_rows[0]["reviewed_at"]
    shown_changes = [{
        "sample_id": sid, "shown_candidate": amount_map[sid]["ai_candidate_amount"],
        "final": amount_map[sid]["final_amount"], "ai_confidence": amount_map[sid]["ai_confidence"],
    } for sid in selected if amount_map[sid]["ai_candidate_amount"] != amount_map[sid]["final_amount"]]
    human_judged = [sid for sid in selected if amount_map[sid]["ai_confidence"] == "需你判"]
    amount_audit = {
        "applied_at": applied_at,
        "filled_csv_source": str(FILES["amount"]),
        "filled_csv_sha256": raw_meta["amount"]["sha256"],
        "audit_csv_sha256": sha_file(AMT_CSV),
        "reviewer": REVIEWER, "reviewed_at": amount_reviewed_at,
        "reviewer_source": reviewer_blank_note,
        "total_rows": len(amount_audit_rows),
        "reliable_non_null": sum(1 for r in amount_audit_rows if r["visual_total_amount"] != "null"),
        "null_rows": sum(1 for r in amount_audit_rows if r["visual_total_amount"] == "null"),
        "method": "A 在本地 FB3 金额确认页对照原图/总额区放大裁图逐行确认；20/20 均为“确认”且非空。"
                  "确认表 reviewer 未填，按 A 本人操作补记；review_note 空白处保留空白。"
                  "其中 5 张低/需你判候选及 2 张无候选图由 A 独立确定金额。",
        "candidate_rows_requiring_human_judgement": human_judged,
        "human_judged_values": {sid: amount_map[sid]["final_amount"].strip() for sid in human_judged},
        "value_changes_vs_shown_candidate": shown_changes,
        "rows": [{
            "sample_id": sid, "visual_total_amount": amount_map[sid]["final_amount"].strip(),
            "decision": amount_map[sid]["decision"], "reviewer": REVIEWER,
            "reviewed_at": amount_map[sid]["reviewed_at"].strip(),
            "review_note": amount_map[sid]["review_note"].strip(),
            "shown_candidate_amount": amount_map[sid]["ai_candidate_amount"],
            "ai_confidence": amount_map[sid]["ai_confidence"],
        } for sid in selected],
        "reviewer_blank_in_raw_csv": reviewer_blank_note,
    }
    AMT_JSON.write_text(json.dumps(amount_audit, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")

    image_summary = []
    for sid in selected:
        row = image_map[sid]
        image_summary.append({
            "sample_id": sid, "decision": row["decision"], "note": row["note"].strip(),
            "deleted_lines": sorted(IMAGE_DELETIONS.get(sid, set())),
            "added_boxes": [{"anchor": a["anchor"], "where": a["where"],
                             "bbox_px": a["bbox_px"], "text": a["text"], "source": a["source"]}
                            for a in ADDITIONS.get(sid, [])],
            "draft_origin": draft_by_sid[sid].get("draft_origin"),
        })
    additions_flat = []
    for s in samples:
        for i, item in enumerate([m for m in s["line_meta"] if m["origin"] == "added"]):
            additions_flat.append({
                "sample_id": s["sample_id"], "line_id": item["line_id"], "text": item["text"],
                "bbox_px": item["bbox"], "anchor_line_no": item["anchor_line_no"],
                "where": item["where"], "source": item["source_note"],
            })
    image_only_deletions = [{"sample_id": sid, **d} for sid in selected
                            for d in next(s for s in samples if s["sample_id"] == sid)["dropped"]
                            if d["reason"] == "image_check_extra" and not d.get("text_confirm_decision")]
    text_only_deletions = [{"sample_id": sid, **d} for sid in selected
                           for d in next(s for s in samples if s["sample_id"] == sid)["dropped"]
                           if d["reason"] == "text_confirm_delete_box"]

    apply_audit = {
        "applied_at": applied_at, "project_id": PROJECT_ID,
        "dataset_branch": BRANCH, "round": ROUND, "model_version": MODEL_VERSION,
        "raw_filled_csvs": raw_meta, "reviewer_source": reviewer_blank_note,
        "text_confirmation": {
            "rows": len(filled_text_map), "decisions": dict(text_decisions),
            "edited_rows": text_edits,
            "empty_notes_rows": sum(1 for r in filled_text_map.values() if not r["note"].strip()),
            "non_empty_notes": {f"{k[0]}#L{k[1]}": r["note"] for k, r in filled_text_map.items()
                                if r["note"].strip()},
            "reviewed_at_values": sorted({r["reviewed_at"].strip() for r in filled_text_map.values()}),
            "template_sha256": sha_file(TEXT_TEMPLATE),
        },
        "image_check": image_summary,
        "image_only_deletions": image_only_deletions,
        "deletions_confirmed_by_both_tables": conflicts,
        "text_only_deletions": text_only_deletions,
        "draft_rows_total": sum(len(s["lines"]) for s in draft_by_sid.values()),
        "draft_rows_deleted_total": dropped_total,
        "additions": additions_flat,
        "auto_text_normalizations": auto_norms_flat,
        "amount_confirmation": {
            "rows": len(amount_audit_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewed_at": amount_reviewed_at,
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "values": {r["sample_id"]: r["visual_total_amount"] for r in amount_audit_rows},
        },
        "per_sample": {s["sample_id"]: {
            "task_id": s["task_id"], "annotation_id": annotation_ids[s["sample_id"]],
            "draft_origin": s["draft_origin"], "stats": s["stats"],
            "total_amount": s["total_amount"], "dropped": s["dropped"],
            "additions": s["additions"], "lines": s["lines"],
        } for s in samples},
    }
    (ROOT / "data/audits/a_fb3_apply_v1.json").write_text(
        json.dumps(apply_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    final_plan = {
        "kind": "a_fb3_final_plan_v1", "applied_at": applied_at, "project_id": PROJECT_ID,
        "project_url": PROJECT_URL, "dataset_branch": BRANCH, "round": ROUND,
        "model_version": MODEL_VERSION, "selection_sha256": review["selection_sha256"],
        "protocol_sha256": review["protocol_sha256"], "parent_intended": PARENT,
        "raw_filled_csvs": raw_meta, "export_sha256": sha_file(EXPORT),
        "text_template_sha256": sha_file(TEXT_TEMPLATE),
        "amount_audit_csv_sha256": amount_audit["audit_csv_sha256"],
        "timing": {"actual_manual_seconds": None,
                   "timing_log_csv": "data/handoffs/a_fb3_timing_log_v1.csv",
                   "timing_log_sha256": sha_file(TIMING_LOG),
                   "note": "A 使用本地 HTML 确认页批量填写 3 份表，未逐图记录起止/暂停/恢复时间；"
                           "前瞻计时模板保持空白，不估算、不倒填。"},
        "samples": [{
            "sample_id": s["sample_id"], "task_id": s["task_id"],
            "annotation_id": annotation_ids[s["sample_id"]],
            "width": s["width"], "height": s["height"], "draft_origin": s["draft_origin"],
            "total_amount": s["total_amount"], "amount_review": s["amount_review"],
            "stats": s["stats"], "lines": s["lines"], "line_meta": s["line_meta"],
            "dropped": s["dropped"], "additions": s["additions"], "merges": [],
            "auto_text_normalizations": s["auto_text_normalizations"],
        } for s in samples],
    }
    FINAL_PLAN.write_text(json.dumps(final_plan, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")

    with TASK_MAPPING.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=[
            "rank", "sample_id", "feedback_id", "prediction_id", "task_id",
            "annotation_id", "project_id", "selection_branch", "selection_round",
            "draft_origin", "boxes", "legible", "unreadable",
            "total_amount", "amount_reviewer", "amount_reviewed_at"])
        writer.writeheader()
        for idx, s in enumerate(samples, 1):
            meta = task_by_sid[s["sample_id"]]
            writer.writerow({
                "rank": idx, "sample_id": s["sample_id"],
                "feedback_id": meta["feedback_id"], "prediction_id": meta["prediction_id"],
                "task_id": s["task_id"], "annotation_id": annotation_ids[s["sample_id"]],
                "project_id": PROJECT_ID, "selection_branch": BRANCH,
                "selection_round": ROUND, "draft_origin": s["draft_origin"],
                "boxes": s["stats"]["boxes"], "legible": s["stats"]["legible"],
                "unreadable": s["stats"]["unreadable"], "total_amount": s["total_amount"],
                "amount_reviewer": REVIEWER, "amount_reviewed_at": amount_reviewed_at,
            })

    image_deleted_total = sum(len(IMAGE_DELETIONS.get(sid, set())) for sid in selected)
    summary = {
        "kind": "A_fb3_review_export_summary_v1",
        "dataset_branch": BRANCH, "round": ROUND, "model_version": MODEL_VERSION,
        "project_id": PROJECT_ID, "selection_sha256": review["selection_sha256"],
        "protocol_sha256": review["protocol_sha256"],
        "export_sha256": sha_file(EXPORT),
        "counts": {k: export_counts[k] for k in ("images", "boxes", "legible", "unreadable")},
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "FB3 20 张草稿：12 张复用 ds-rd3-v1 已复核标注复用草稿；"
                                     "8 张以 PaddleOCR 3.2.0 预训练英文字典模型草稿为起点"
                                     "（其中 0321 点阵小票改用 C 保存的 FB2 预测框去重草稿）；均不是 FB2 模型推理。"
                                     "A 在确认页复核 81 条不确定行（确认可读 61 含改字 6、删除框 17、标记不可读 3）、"
                                     "20 张整图检查（通过 11/需修正 9，删 32 行、补 11 框、无合并）、金额 20/20 独立确认；"
                                     "高置信自动行与既有不可读复用框未逐字人工复读，不宣称全量视觉文字准确率已认证。",
        "amount_review_complete": True,
        "amount_review": {
            "rows": len(amount_audit_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_reviewed_at,
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "human_judged_values": amount_audit["human_judged_values"],
            "changed_vs_shown_candidate": len(shown_changes),
            "note": "20/20 由 A 在金额确认页对照放大裁图确认；0544/0695/0147/0733/0321/0295 等"
                    "低置信或无候选由 A 重新确定；原始 CSV reviewer 列空白，按 A 本人提交补记。",
        },
        "human_confirmation": {
            "source_csvs": raw_meta, "text_rows": len(filled_text_map),
            "text_decisions": dict(text_decisions), "text_edited_rows": len(text_edits),
            "image_check_rows": len(image_summary),
            "image_passed": sorted(sid for sid in selected if image_map[sid]["decision"] == "通过"),
            "image_needs_fix": [sid for sid in selected if image_map[sid]["decision"] == "需修正"],
            "additions": additions_flat, "custom_merges": [],
            "auto_text_normalizations": auto_norms_flat,
            "image_deleted_boxes_total": image_deleted_total,
            "draft_deleted_rows_total": dropped_total,
            "overlap_text_confirm_vs_image_delete": len(conflicts),
            "image_only_deleted_boxes": len(image_only_deletions),
            "text_only_deleted_boxes": len(text_only_deletions),
            "superseded_readable_by_image_check": superseded_readable,
            "reviewer_source": reviewer_blank_note,
        },
        "timing": {
            "actual_manual_seconds": None, "timing_log_sha256": sha_file(TIMING_LOG),
            "note": "A 使用本地确认页批量填写 3 份表；未知逐图耗时，前瞻计时模板保持空白，未估算或倒填。",
        },
        "per_sample_counts": {s["sample_id"]: s["stats"] for s in samples},
        "note": "项目 11 最终 20/20 人工标注经公开 API 写入并导出回读核对；草稿不是 FB2 模型推理；"
                "未把 C 修正或 B 建议直接当真值。",
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    confirm_evidence = {
        "kind": "A_fb3_human_confirmation_v1", "created_at": applied_at,
        "project_id": PROJECT_ID, "selection_sha256": review["selection_sha256"],
        "protocol_sha256": review["protocol_sha256"], "source_csvs": raw_meta,
        "text_confirmation": {
            "rows": len(filled_text_map), "decisions": dict(text_decisions),
            "edited_rows": text_edits,
            "reviewed_at": sorted({r["reviewed_at"].strip() for r in filled_text_map.values()}),
        },
        "image_check": {
            "rows": len(image_summary),
            "passed": sorted(sid for sid in selected if image_map[sid]["decision"] == "通过"),
            "needs_fix": [sid for sid in selected if image_map[sid]["decision"] == "需修正"],
            "total_extra_boxes_deleted": image_deleted_total,
            "draft_deleted_rows_total": dropped_total,
            "image_only_deleted_boxes": len(image_only_deletions),
            "text_only_deleted_boxes": len(text_only_deletions),
            "added_boxes": additions_flat,
            "notes": {sid: image_map[sid]["note"].strip() for sid in selected
                      if image_map[sid]["note"].strip()},
            "reviewed_at": sorted({r["reviewed_at"].strip() for r in image_map.values()}),
        },
        "amount_confirmation": {
            "rows": len(amount_audit_rows), "reliable_non_null": amount_audit["reliable_non_null"],
            "null_rows": amount_audit["null_rows"], "reviewer": REVIEWER,
            "reviewed_at": amount_reviewed_at,
            "audit_csv": "data/audits/a_fb3_amount_review_v1.csv",
            "audit_csv_sha256": amount_audit["audit_csv_sha256"],
            "candidate_rows_requiring_human_judgement": human_judged,
            "human_judged_values": amount_audit["human_judged_values"],
        },
        "auto_text_normalizations": auto_norms_flat,
        "reviewer_source": reviewer_blank_note,
        "timing": summary["timing"], "final_counts": summary["counts"],
        "note": "所有最终文字/框/可读性以项目 11 最终导出与私有最终计划为准；原始用户 CSV 归档副本未修改。",
    }
    CONFIRM_EV.write_text(json.dumps(confirm_evidence, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    print(json.dumps({
        "export": str(EXPORT), "export_sha256": final_plan["export_sha256"],
        "counts": summary["counts"], "text_decisions": dict(text_decisions),
        "text_edited_rows": len(text_edits), "extra_deleted_total": image_deleted_total,
        "draft_deleted_rows": dropped_total, "additions": len(additions_flat),
        "amounts_reliable": amount_audit["reliable_non_null"], "conflicts": len(conflicts),
        "final_plan": str(FINAL_PLAN), "annotation_ids": annotation_ids,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
