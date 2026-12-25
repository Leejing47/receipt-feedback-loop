"""Build a human text-review queue for RD1 annotations from PaddleOCR confidence.

Only prefilled OCR text that the human kept unchanged can be scored by OCR
confidence.  Low-confidence unchanged lines are exported as enlarged crops so a
human can re-check them against the original receipt; nothing here edits data.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from PIL import Image

from build_a_r0_v1 import reviewed_lines

ROOT = Path(__file__).resolve().parents[1]
EXPORT = ROOT / "data" / "handoffs" / "a_rd1_review_export_final.json"
PREDICTIONS = ROOT / "data" / "handoffs" / "a_rd1_paddleocr_predictions"
SELECTION = ROOT / "docs" / "data" / "RD1_selection.json"
PLAN = ROOT / "data" / "handoffs" / "a_rd1_review_plan.json"
IMAGES = ROOT / "datasets" / "a_v0" / "candidate_images_v001" / "images"
OUT_CSV = ROOT / "data" / "audits" / "a_rd1_text_review_queue_v1.csv"
OUT_DIR = ROOT / "data" / "audits" / "a_rd1_text_review_crops"
CONF_THRESHOLD = 0.90


def iou(a: list[int], b: list[int]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union


def main() -> None:
    selected = json.loads(SELECTION.read_text(encoding="utf-8"))["selected_ids"]
    task_ids = {row["sample_id"]: row["task_id"] for row in json.loads(PLAN.read_text(encoding="utf-8"))["tasks"]}
    tasks = {t["data"]["sample_id"]: t for t in json.loads(EXPORT.read_text(encoding="utf-8"))}
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for sid in selected:
        with Image.open(IMAGES / f"{sid}.png") as image:
            width, height = image.size
            rgb = image.convert("RGB")
            lines = reviewed_lines(tasks[sid], width, height)
            for line_no, line in enumerate(lines, start=1):
                if not line["legible"]:
                    rows.append({"sample_id": sid, "task_id": task_ids[sid], "line_no": line_no,
                                 "status": "unreadable", "current_text": "", "ocr_text": "",
                                 "ocr_conf": "", "bbox": line["bbox"], "crop": "",
                                 "action": "核对：真实不可读保框；若为噪声/碎片则删除"})
                    continue
                crop = rgb.crop((max(0, line["bbox"][0] - 24), max(0, line["bbox"][1] - 16),
                                 min(width, line["bbox"][2] + 160), min(height, line["bbox"][3] + 16)))
                if crop.width < 420:
                    factor = max(2, min(4, 1400 // max(1, crop.width)))
                    crop = crop.resize((crop.width * factor, crop.height * factor), Image.LANCZOS)
                rows.append({"sample_id": sid, "task_id": task_ids[sid], "line_no": line_no,
                             "status": "legible", "current_text": line["text"], "ocr_text": "",
                             "ocr_conf": "", "bbox": line["bbox"], "crop": "", "action": ""})
                rows[-1]["_image"] = crop
        # attach OCR confidence only for lines matched to a PaddleOCR preannotation
        pred = json.loads((PREDICTIONS / f"{sid}.json").read_text(encoding="utf-8"))["prediction"]["result"]
        grouped: dict[int, dict] = {}
        for item in pred:
            grouped.setdefault(item["id"], {})[item["type"]] = item
        plines = []
        for item in grouped.values():
            if "rectanglelabels" not in item:
                continue
            box = item["rectanglelabels"]["value"]
            plines.append(([round(box["x"] * width / 100), round(box["y"] * height / 100),
                            round((box["x"] + box["width"]) * width / 100),
                            round((box["y"] + box["height"]) * height / 100)],
                           (item["textarea"]["value"].get("text") or [""])[0] if "textarea" in item else "",
                           item["textarea"]["score"] if "textarea" in item else None))
        used: set[int] = set()
        for row in (r for r in rows if r["sample_id"] == sid and r["status"] == "legible"):
            best, best_iou = -1, 0.0
            for index, (box, _, _) in enumerate(plines):
                if index in used:
                    continue
                value = iou(row["bbox"], box)
                if value > best_iou:
                    best, best_iou = index, value
            if best_iou >= 0.5:
                used.add(best)
                _, text, score = plines[best]
                row["ocr_text"], row["ocr_conf"] = text, score
                if text != row["current_text"]:
                    row["status"] = "edited"
                elif (score if score is not None else 1.0) < CONF_THRESHOLD:
                    row["status"] = "low_confidence_unchanged"
                    row["action"] = "放大裁图对照原图逐字核对，必要时修正"
            else:
                row["status"] = "human_added"
    flagged = [r for r in rows if r["status"] in ("low_confidence_unchanged", "unreadable")]
    flagged.sort(key=lambda r: (float(r["ocr_conf"]) if r["ocr_conf"] != "" else 9.0, r["sample_id"], r["line_no"]))
    fields = ["rank", "sample_id", "task_id", "line_no", "status", "ocr_conf", "current_text",
              "ocr_text", "bbox", "task_url", "crop", "action", "corrected_text"]
    with OUT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for rank, row in enumerate(flagged, start=1):
            crop_name = ""
            image = row.pop("_image", None)
            if image is not None:
                crop_name = f"{rank:02d}_{row['sample_id']}_L{row['line_no']:02d}.png"
                image.save(OUT_DIR / crop_name)
                crop_name = f"a_rd1_text_review_crops/{crop_name}"
            writer.writerow({"rank": rank, "sample_id": row["sample_id"], "task_id": row["task_id"],
                             "line_no": row["line_no"], "status": row["status"],
                             "ocr_conf": row["ocr_conf"], "current_text": row["current_text"],
                             "ocr_text": row["ocr_text"], "bbox": row["bbox"],
                             "task_url": f"http://127.0.0.1:8080/projects/7/data?tab=2&task={row['task_id']}",
                             "crop": crop_name, "action": row["action"], "corrected_text": ""})
    for row in rows:
        row.pop("_image", None)
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    print(json.dumps({"lines": len(rows), "status_counts": counts, "flagged": len(flagged),
                      "queue": str(OUT_CSV)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
