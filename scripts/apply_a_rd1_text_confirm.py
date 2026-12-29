"""Apply A's confirmed RD1 text-review decisions to Label Studio annotations.

Source: the human-filled confirmation sheet (48 flagged rows) plus A's explicit
"按建议改" follow-up overrides.  Every row is validated against the live task
before PATCH; nothing is changed unless the full plan validates locally.
"""

from __future__ import annotations

import ast
import copy
import csv
import hashlib
import json
import shutil
import uuid
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT, api, local_env, paged

FILLED = Path(r"C:\Users\MR\Desktop\人工智能大作业\a_rd1_text_confirm_v1_filled.csv")
QUEUE = ROOT / "data/audits/a_rd1_text_confirm_v1.csv"
REVIEW_QUEUE = ROOT / "data/audits/a_rd1_text_review_queue_v1.csv"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
AUDIT = ROOT / "data/audits/a_rd1_text_confirm_applied_v1.json"
SAVED_FILLED = ROOT / "data/audits/a_rd1_text_confirm_v1_filled.csv"

# Ranks where A answered "按建议改" to the flagged review message.
OVERRIDES = {
    "8": ("确认可读", "J00227", "原图清晰 J00227，改回可读"),
    "9": ("确认可读", "CHIKINWA SPICY", "放大后按可见字形确认；AI 候选原为 CHIKINWASABI"),
    "11": ("确认可读", "Waktu", "较糊但可辨"),
    "12": ("确认可读", "Kasir", "较糊但可辨"),
    "18": ("确认可读", "Gula Merah 1Kg", "原图清晰 Gula Merah 1Kg，非 aGula furi 100x"),
    "19": ("确认可读", "SUSHI SALMON", "原图清晰"),
    "20": ("确认可读", "PAKET 1", "原图清晰"),
    "24": ("确认可读", "KEWPIE 25ML", "原图清晰"),
    "26": ("确认可读", "Harga", "原图清晰"),
    "33": ("确认可读", "65,000.00", "原图清晰"),
    "36": ("确认可读", "Nama Barang / Qty", "原图清晰"),
    "42": ("确认可读", "TEMPURA", "原图清晰，与原文一致"),
    "44": ("确认可读", "15,455", "保留原图逗号，去掉尾部空格"),
    "47": ("删除框", "", "孤立 20x26 像素 n 形碎片，按噪声删框"),
    "10": ("拆框:0416", "", "竖排 5 个商品行数量列，拆成 5 个框各写 1"),
    "17": ("拆框:0012", "", "上行已有框，下行框下移贴合；两框各写 96,000"),
}

# Pixel-space geometry fixes (CORD candidate images).
SPLIT_0416 = {
    "x1": 1496, "x2": 1538,
    "ys": [(1961, 2020), (2035, 2093), (2103, 2163), (2174, 2235), (2249, 2308)],
}
BOX_0012 = {
    "ad8dbd77b387": [398, 643, 478, 664],  # 上行 96,000
    "1ddf6a662738": [397, 661, 478, 680],  # 下行 96,000
}


def pct_box(px: list[int], width: int, height: int) -> dict[str, float]:
    x1, y1, x2, y2 = px
    if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
        raise ValueError(f"Out-of-bounds pixel box {px}")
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


def set_text_choice(result: list[dict], region_id: str, text: str, legible: bool) -> None:
    seen = set()
    for item in result:
        if item["id"] != region_id:
            continue
        seen.add(item["type"])
        if item["type"] == "textarea":
            item["value"]["text"] = [text]
        elif item["type"] == "choices":
            item["value"]["choices"] = ["可读" if legible else "不可读"]
    if seen != {"rectanglelabels", "textarea", "choices"}:
        raise ValueError(f"Incomplete region {region_id}: {seen}")


def set_box(result: list[dict], region_id: str, box: dict[str, float]) -> None:
    for item in result:
        if item["id"] == region_id:
            item["value"].update(box)


def main() -> None:
    if AUDIT.exists():
        raise FileExistsError(f"Refusing to overwrite audit: {AUDIT}")
    queue = {(r["sample_id"], int(r["line_no"])): r for r in
             csv.DictReader(QUEUE.open(encoding="utf-8-sig"))}
    review_bbox = {(r["sample_id"], int(r["line_no"])): ast.literal_eval(r["bbox"]) for r in
                   csv.DictReader(REVIEW_QUEUE.open(encoding="utf-8-sig"))}
    filled = {r["rank"]: r for r in csv.DictReader(FILLED.open(encoding="utf-8-sig"))}
    if sorted(filled, key=int) != [str(i) for i in range(1, 49)]:
        raise ValueError("Filled CSV must contain exactly ranks 1..48")

    decisions: dict[str, tuple[str, str, str]] = {}
    for rank, row in filled.items():
        if rank in OVERRIDES:
            decisions[rank] = OVERRIDES[rank]
            continue
        action = row["decision"].strip()
        text = row["final_text"].strip()
        if action not in {"确认可读", "标记不可读", "删除框"}:
            raise ValueError(f"Unexpected decision at rank {rank}: {action!r}")
        if action == "确认可读" and not text:
            raise ValueError(f"Readable decision without text at rank {rank}")
        if action != "确认可读":
            text = ""
        decisions[rank] = (action, text, row.get("note", "").strip())

    settings = local_env()
    tasks = {t["data"]["sample_id"]: t for t in paged(settings, "/api/tasks/?project=7&page_size=100")}
    if len(tasks) != 20:
        raise ValueError(f"Project 7 must have 20 tasks, got {len(tasks)}")

    by_sample: dict[str, list[tuple[int, dict]]] = {}
    for rank in sorted(filled, key=int):
        row = filled[rank]
        by_sample.setdefault(row["sample_id"], []).append((int(rank), row))

    plan: dict[str, dict] = {}
    audit_rows: list[dict] = []
    for sample_id, rows in by_sample.items():
        task = api(settings, "GET", f"/api/tasks/{tasks[sample_id]['id']}/")
        annotations = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(annotations) != 1:
            raise ValueError(f"Expected one annotation in {sample_id}")
        annotation = annotations[0]
        image_path = IMAGES / f"{sample_id}.png"
        with Image.open(image_path) as image:
            width, height = image.size
        before_lines = reviewed_lines(task, width, height)
        before_by_id = {line["line_id"]: line for line in before_lines}
        result = copy.deepcopy(annotation["result"])
        region_ids = OrderedDict()
        for item in result:
            region_ids.setdefault(item["id"], set()).add(item["type"])

        for rank, row in rows:
            line_no = int(row["line_no"])
            q = queue[(sample_id, line_no)]
            line = before_lines[line_no - 1]
            if line["bbox"] != review_bbox[(sample_id, line_no)]:
                raise ValueError(f"Queue bbox mismatch at rank {rank} {sample_id} L{line_no}")
            expected_legible = q["status"] != "unreadable"
            if line["legible"] != expected_legible or line["text"] != q["current_text"]:
                raise ValueError(f"Live state differs from queue at rank {rank} {sample_id} L{line_no}")
            action, text, note = decisions[str(rank)]
            rid = line["line_id"]
            after = {"action": action, "legible": True, "text": text, "bbox": line["bbox"],
                     "region_ids": [rid]}
            if action == "确认可读":
                set_text_choice(result, rid, text, True)
            elif action == "标记不可读":
                set_text_choice(result, rid, "", False)
            elif action == "删除框":
                result = [item for item in result if item["id"] != rid]
                after = {**after, "legible": False, "text": "", "bbox": None, "region_ids": []}
            elif action == "拆框:0416":
                if sample_id != "cord_train_0416":
                    raise ValueError("拆框:0416 applied to wrong sample")
                result = [item for item in result if item["id"] != rid]
                new_ids = []
                for y1, y2 in SPLIT_0416["ys"]:
                    existing = {item["id"] for item in result}
                    while True:
                        new_id = uuid.uuid4().hex[:12]
                        if new_id not in existing and new_id not in before_by_id:
                            break
                    box = pct_box([SPLIT_0416["x1"], y1, SPLIT_0416["x2"], y2], width, height)
                    result.extend(make_region(new_id, box, "1", True, width, height))
                    new_ids.append(new_id)
                after = {"action": "拆框:0416", "legible": True, "text": "1", "bbox": None,
                         "region_ids": new_ids, "boxes_pixels": [
                             [SPLIT_0416["x1"], y1, SPLIT_0416["x2"], y2]
                             for y1, y2 in SPLIT_0416["ys"]]}
            elif action == "拆框:0012":
                if sample_id != "cord_train_0012":
                    raise ValueError("拆框:0012 applied to wrong sample")
                for old_id, px in BOX_0012.items():
                    set_box(result, old_id, pct_box(px, width, height))
                for old_id in BOX_0012:
                    set_text_choice(result, old_id, "96,000", True)
                after = {"action": "拆框:0012", "legible": True, "text": "96,000",
                         "bbox": BOX_0012[rid], "region_ids": sorted(BOX_0012)}
            else:
                raise ValueError(f"Unhandled action {action}")
            audit_rows.append({
                "rank": int(rank), "sample_id": sample_id, "task_id": task["id"], "line_no": line_no,
                "region_id": rid, "note": note,
                "source": "A按建议改" if str(rank) in OVERRIDES else "A确认表",
                "before": {"legible": line["legible"], "text": line["text"], "bbox": line["bbox"]},
                "after": after,
            })

        new_task = copy.deepcopy(task)
        new_task["annotations"][0]["result"] = result
        after_lines = reviewed_lines(new_task, width, height)
        if len({tuple(line["bbox"]) for line in after_lines}) != len(after_lines):
            raise ValueError(f"Duplicate boxes after edit: {sample_id}")
        plan[sample_id] = {"task_id": task["id"], "annotation_id": annotation["id"],
                           "result": result, "before_lines": before_lines,
                           "after_lines": after_lines, "width": width, "height": height}

    def counts(lines: list[dict]) -> dict[str, int]:
        return {"boxes": len(lines), "legible": sum(l["legible"] for l in lines),
                "unreadable": sum(not l["legible"] for l in lines)}

    before_counts = {sid: counts(p["before_lines"]) for sid, p in plan.items()}
    after_counts = {sid: counts(p["after_lines"]) for sid, p in plan.items()}
    totals_before = Counter()
    totals_after = Counter()
    for sid in plan:
        totals_before.update(before_counts[sid])
        totals_after.update(after_counts[sid])

    for sample_id, p in plan.items():
        patched = api(settings, "PATCH", f"/api/annotations/{p['annotation_id']}/",
                      {"result": p["result"]})
        if not isinstance(patched, dict) or not patched.get("result"):
            raise RuntimeError(f"PATCH failed for {sample_id}: {patched}")
        task = api(settings, "GET", f"/api/tasks/{p['task_id']}/")
        live = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if len(live) != 1:
            raise ValueError(f"Annotation count changed in {sample_id}")
        checked = reviewed_lines(task, p["width"], p["height"])
        if checked != p["after_lines"]:
            raise RuntimeError(f"Live annotation differs from plan for {sample_id}")

    SAVED_FILLED.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(FILLED, SAVED_FILLED)
    audit_rows.sort(key=lambda r: r["rank"])
    audit = {
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "filled_csv_source": str(FILLED),
        "filled_csv_sha256": hashlib.sha256(FILLED.read_bytes()).hexdigest(),
        "overrides": {k: {"decision": v[0], "text": v[1], "note": v[2]} for k, v in OVERRIDES.items()},
        "review_method": "AI 提供候选读法与放大裁片；A 对照原图逐条在确认表确认（48 条）；"
                         "随后 A 对复核消息回复“按建议改”，由脚本代录到 Label Studio。",
        "rows": audit_rows,
        "counts_before": dict(totals_before), "counts_after": dict(totals_after),
        "per_sample_before": before_counts, "per_sample_after": after_counts,
    }
    AUDIT.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"counts_before": dict(totals_before), "counts_after": dict(totals_after),
                      "changed_rows": sum(1 for r in audit_rows),
                      "per_sample_after": after_counts, "audit": str(AUDIT)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
