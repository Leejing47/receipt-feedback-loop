"""Build A's FB1 AI/OCR draft, overlays, crops and the three local確認 pages."""

from __future__ import annotations

import difflib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from a_fb1_specs import (AMOUNT_CANDIDATES, MANUAL_WATCH, MISSING_HINTS, REUSED_NOTES,
                         REUSED_TEXT_ROWS, SAMPLE_NOTES, SCORE_THRESHOLD, STRICT_SAMPLES)
from fb1_draft_media import (DRAFT, load_ocr_lines, make_amount_crop, make_crops,
                             make_hint_crop, make_overlay)
from fb1_draft_pages import write_amount_page, write_image_page, write_text_page
from local_label_studio import ROOT

PLAN = ROOT / "data/handoffs/a_fb1_review_plan.json"
AUDITS = ROOT / "data/audits"
TEXT_CSV = AUDITS / "a_fb1_text_confirm_v1.csv"
TEXT_HTML = AUDITS / "a_fb1_text_confirm_v1.html"
IMG_CSV = AUDITS / "a_fb1_image_check_v1.csv"
IMG_HTML = AUDITS / "a_fb1_image_check_v1.html"
AMOUNT_CSV = AUDITS / "a_fb1_amount_confirm_v1.csv"
AMOUNT_HTML = AUDITS / "a_fb1_amount_confirm_v1.html"
DRAFT_PLAN = AUDITS / "a_fb1_ai_draft_plan_v1.json"
SUMMARY = ROOT / "docs/evidence/A_fb1_ai_draft_summary_v1.json"
BASE_URL = "http://127.0.0.1:8080/projects/4/data?task="


def bbox_str(box: list[int]) -> str:
    return ",".join(str(int(v)) for v in box)


def suspicion_reasons(sid: str, text: str, score: float) -> list[str]:
    reasons = []
    if score < SCORE_THRESHOLD:
        reasons.append(f"low_score:{score:.2f}")
    if len(text.strip()) < 2:
        reasons.append("short_text")
    for pattern, reason in MANUAL_WATCH.get(sid, []):
        if pattern.lower() in text.lower() and reason not in reasons:
            reasons.append(reason)
    return reasons


def prior_annotation(task: dict) -> dict:
    info = task["prior_annotation"]
    path = ROOT / "data/snapshots" / info["snapshot"] / "annotations" / f"{task['sample_id']}.json"
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    # 草稿产物可重复生成覆盖（尚未经 A 确认的中间文件；人工填写后的 *_filled.csv 另行保护）。
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    text_rows: list[dict] = []
    image_rows: list[dict] = []
    amount_rows: list[dict] = []
    samples: list[dict] = []

    for order, task in enumerate(plan["tasks"], start=1):
        sid, width, height = task["sample_id"], task["width"], task["height"]
        sample_meta = {k: task[k] for k in ("rank", "sample_id", "task_id", "feedback_id", "prediction_id",
                                            "error_type", "corrected_text", "image_sha256", "origin",
                                            "prior_annotation")}
        if task["origin"] == "new":
            ocr_rows = load_ocr_lines(sid)
            if not ocr_rows:
                raise ValueError(f"No OCR lines for {sid}")
            lines = []
            for idx, row in enumerate(ocr_rows, start=1):
                reasons = suspicion_reasons(sid, row["text"], row["score"])
                status = "uncertain" if reasons else "auto"
                line = {"line_no": idx, "line_id": f"fb1_{sid}_L{idx:02d}", "bbox_px": row["bbox"],
                        "ocr_text": row["text"], "ocr_score": round(row["score"], 4),
                        "status": status, "flag_reason": ";".join(reasons),
                        "source_text": row["text"], "legible": True}
                if status == "uncertain":
                    crop, ctx = make_crops(sid, idx, row["bbox"], width, height)
                    line["crop"], line["context_crop"] = crop, ctx
                    text_rows.append({
                        "rank": len(text_rows) + 1, "sample_id": sid, "line_no": idx, "source": "ocr_draft",
                        "bbox_px": bbox_str(row["bbox"]), "crop": crop, "context_crop": ctx,
                        "ocr_text": row["text"], "ocr_score": f"{row['score']:.3f}",
                        "flag_reason": ";".join(reasons), "suggestion": row["text"],
                    })
                lines.append(line)
            overlay = make_overlay(sid, [{"line_no": l["line_no"], "bbox": l["bbox_px"],
                                           "state": "auto" if l["status"] == "auto" else "uncertain"}
                                          for l in lines], width, height)
            hints = []
            for hint in MISSING_HINTS.get(sid, []):
                crop = make_hint_crop(sid, hint["key"], hint["crop_box"], width, height)
                hints.append({**hint, "bbox_px": bbox_str(hint["bbox_px"]), "crop": crop})
            image_rows.append({
                "rank": order, "sample_id": sid, "task_id": task["task_id"], "origin": "new",
                "width": width, "height": height, "error_type": task["error_type"],
                "corrected_text": task["corrected_text"], "overlay": overlay,
                "review_note": SAMPLE_NOTES[sid], "missing_hints": hints,
                "lines": [{"line_no": l["line_no"], "bbox_px": bbox_str(l["bbox_px"]), "text": l["ocr_text"],
                           "legible": True, "note": "OCR草稿·自动" if l["status"] == "auto"
                           else f"OCR草稿·待确认({l['flag_reason']})"} for l in lines],
            })
            sample_meta.update({"width": width, "height": height, "overlay": overlay,
                                "review_note": SAMPLE_NOTES[sid], "missing_hints": hints, "lines": lines})
        else:
            ann = prior_annotation(task)
            prior_lines = ann["lines"]
            target_no: set[int] = set()
            if task["error_type"] == "wrong_text":
                scored = sorted(((difflib.SequenceMatcher(None, l["text"], task["corrected_text"]).ratio(), i + 1)
                                 for i, l in enumerate(prior_lines)), reverse=True)
                target_no.add(scored[0][1])
            else:
                digits = re.sub(r"[^0-9]", "", task["corrected_text"])
                for i, l in enumerate(prior_lines):
                    if re.sub(r"[^0-9]", "", l["text"]) == digits or "total" in l["text"].lower():
                        target_no.add(i + 1)
            lines = []
            for idx, l in enumerate(prior_lines, start=1):
                lines.append({"line_no": idx, "line_id": f"fb1_{sid}_L{idx:02d}",
                              "bbox_px": l["bbox"], "ocr_text": l["text"], "ocr_score": None,
                              "status": "reused", "flag_reason": "",
                              "source_text": l["text"], "legible": bool(l["legible"]),
                              "prior_line_id": l["line_id"], "is_feedback_target": idx in target_no})
            overlay = make_overlay(sid, [{"line_no": l["line_no"], "bbox": l["bbox_px"],
                                           "state": "reused_target" if l["is_feedback_target"] else "reused"}
                                          for l in lines], width, height)
            for line_no, candidate in REUSED_TEXT_ROWS.get(sid, []):
                target = lines[line_no - 1]
                crop, ctx = make_crops(sid, line_no, target["bbox_px"], width, height)
                target["flag_reason"] = "feedback_position_recheck"
                target["crop"], target["context_crop"] = crop, ctx
                text_rows.append({
                    "rank": len(text_rows) + 1, "sample_id": sid, "line_no": line_no, "source": "reused",
                    "bbox_px": bbox_str(target["bbox_px"]), "crop": crop, "context_crop": ctx,
                    "ocr_text": target["ocr_text"], "ocr_score": "",
                    "flag_reason": f"feedback_position_recheck;pair_candidate={candidate}",
                    "suggestion": candidate,
                })
            image_rows.append({
                "rank": order, "sample_id": sid, "task_id": task["task_id"], "origin": "reused",
                "prior_snapshot": task["prior_annotation"]["snapshot"], "width": width, "height": height,
                "error_type": task["error_type"], "corrected_text": task["corrected_text"],
                "overlay": overlay, "review_note": REUSED_NOTES[sid], "missing_hints": [],
                "lines": [{"line_no": l["line_no"], "bbox_px": bbox_str(l["bbox_px"]), "text": l["ocr_text"],
                           "legible": l["legible"],
                           "note": "RD既有·反馈目标行" if l["is_feedback_target"] else "RD既有"} for l in lines],
            })
            sample_meta.update({"width": width, "height": height, "overlay": overlay,
                                "review_note": REUSED_NOTES[sid], "missing_hints": [], "lines": lines,
                                "prior_total_amount": ann["total_amount"]})

        candidate, alt, evidence, confidence, note, crop_box = AMOUNT_CANDIDATES[sid]
        amount_crop, crop_px = make_amount_crop(
            sid, crop_box, [{"bbox": l["bbox_px"], "text": l["ocr_text"]} for l in sample_meta["lines"]],
            candidate, width, height)
        amount_row = {
            "rank": order, "sample_id": sid, "task_id": task["task_id"],
            "task_url": BASE_URL + str(task["task_id"]),
            "preview": f"../handoffs/a_fb1_previews/{sid}.jpg", "amount_crop": amount_crop,
            "crop_px": f"{crop_px} / {width}x{height}", "width": width, "height": height,
            "candidate_amount": candidate, "alt_candidate": alt, "evidence_line": evidence,
            "confidence": confidence, "ai_note": note,
        }
        amount_rows.append(amount_row)
        sample_meta["amount"] = amount_row
        samples.append(sample_meta)

    write_text_page(text_rows, TEXT_CSV, TEXT_HTML)
    write_image_page(image_rows, IMG_CSV, IMG_HTML)
    write_amount_page(amount_rows, AMOUNT_CSV, AMOUNT_HTML)

    draft_plan = {
        "kind": "a_fb1_ai_draft_plan_v1",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "note": "AI/OCR/既有标注草稿与待人工确认页面；不是人工确认，不得直接写入 Label Studio 或快照。",
        "project_id": 4, "selection_sha256": plan["selection_sha256"],
        "runtime": plan["runtime"], "protocol_sha256": plan["protocol_sha256"],
        "threshold": SCORE_THRESHOLD, "strict_samples_note": sorted(STRICT_SAMPLES),
        "text_row_count": len(text_rows), "samples": samples,
    }
    DRAFT_PLAN.write_text(json.dumps(draft_plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    per_sample = []
    for s in samples:
        lines = s["lines"]
        per_sample.append({
            "sample_id": s["sample_id"], "task_id": s["task_id"], "origin": s["origin"],
            "feedback": f"{s['error_type']}:{s['corrected_text']}",
            "draft_boxes": len(lines),
            "auto_boxes": sum(1 for l in lines if l["status"] == "auto"),
            "uncertain_boxes": sum(1 for l in lines if l["status"] == "uncertain"),
            "reused_boxes": sum(1 for l in lines if l["status"] == "reused"),
            "text_confirm_rows": sum(1 for r in text_rows if r["sample_id"] == s["sample_id"]),
            "missing_hints": [h["title"] for h in s["missing_hints"]],
            "amount_candidate": s["amount"]["candidate_amount"],
            "review_note": s["review_note"],
        })
    summary = {
        "kind": "a_fb1_ai_draft_summary_v1",
        "created_at": draft_plan["created_at"],
        "status": "awaiting_human_confirmation",
        "note": "草稿/候选均由既有已确认标注(重叠8图)或 PaddleOCR 与 AI 初读生成，尚未经 A 人工确认；不得视为最终真值。",
        "project_id": 4, "runtime": plan["runtime"],
        "selection_sha256": plan["selection_sha256"],
        "threshold": SCORE_THRESHOLD,
        "samples": per_sample,
        "totals": {
            "samples": len(samples), "new_samples": sum(1 for s in samples if s["origin"] == "new"),
            "reused_samples": sum(1 for s in samples if s["origin"] == "reused"),
            "draft_boxes": sum(x["draft_boxes"] for x in per_sample),
            "auto_boxes": sum(x["auto_boxes"] for x in per_sample),
            "uncertain_boxes": sum(x["uncertain_boxes"] for x in per_sample),
            "reused_boxes": sum(x["reused_boxes"] for x in per_sample),
            "text_confirm_rows": len(text_rows),
            "missing_hint_rows": sum(len(x["missing_hints"]) for x in per_sample),
        },
        "pages": {
            "text_confirm_html": "data/audits/a_fb1_text_confirm_v1.html",
            "image_check_html": "data/audits/a_fb1_image_check_v1.html",
            "amount_confirm_html": "data/audits/a_fb1_amount_confirm_v1.html",
        },
        "expected_filled_csvs": [
            "data/audits/a_fb1_text_confirm_v1_filled.csv",
            "data/audits/a_fb1_image_check_v1_filled.csv",
            "data/audits/a_fb1_amount_confirm_v1_filled.csv",
        ],
    }
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"totals": summary["totals"], "text_rows": len(text_rows)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
