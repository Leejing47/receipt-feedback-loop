"""Build and self-check RD3 snapshot ds-rd3-v1.

Parent is ds-rd2-v1 (64 train / 6 val / 80 pool, no truth in pool).
Counts: 84 train (64 existing + 20 new RD3) / 6 val / 60 pool (no truth).
Existing 64 train + 6 val images and annotations keep parent bytes; RD3 adds
only the 20 frozen RD3 samples as train. cord_train_0037 overlaps FB1; it is
reused from ds-fb1-v1 as recheck draft, re-confirmed by A, and keeps FB1
line_ids. No locked test content enters the snapshot.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT

PARENT = ROOT / "data/snapshots/ds-rd2-v1"
TARGET = ROOT / "data/snapshots/ds-rd3-v1"
ZIP = ROOT / "data/snapshots/ds-rd3-v1.zip"
PLAN = ROOT / "data/handoffs/a_rd3_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_rd3_review_export_final_v1.json"
SUMMARY = ROOT / "docs/evidence/A_rd3_review_export_summary_v1.json"
CONFIRM_EV = ROOT / "docs/evidence/A_rd3_human_confirmation_v1.json"
TASK_MAPPING = ROOT / "docs/evidence/A_rd3_task_mapping_v1.csv"
AMT_CSV = ROOT / "data/audits/a_rd3_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_rd3_amount_apply_v1.json"
SELECTION = ROOT / "docs/data/RD3_selection.json"
PRIOR_FB1 = ROOT / "data/snapshots/ds-fb1-v1/annotations/cord_train_0037.json"
DELIVERY = ROOT / "docs/evidence/A_rd3_delivery_summary_v1.json"
BUILD_AUDIT = ROOT / "data/audits/a_rd3_build_v1.json"
REUSE_SID = "cord_train_0037"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")
EXPECTED_NEW = Counter({"boxes": 353, "legible": 346, "unreadable": 7})
EXPECTED_EXISTING = Counter({"boxes": 1277, "legible": 1267, "unreadable": 10})
EXPECTED_LOCKED_TEST_SHA = "b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def normalized(lines: list[dict]) -> list[tuple]:
    return sorted((l["line_id"], tuple(l["bbox"]), l["text"], bool(l["legible"])) for l in lines)


def line_stats(annotation: dict, sid: str) -> dict:
    lines = annotation["lines"]
    if len({l["line_id"] for l in lines}) != len(lines):
        raise ValueError(f"Duplicate line_id in {sid}")
    if len({tuple(l["bbox"]) for l in lines}) != len(lines):
        raise ValueError(f"Duplicate bbox in {sid}")
    return {"boxes": len(lines), "legible": sum(1 for l in lines if l["legible"]),
            "unreadable": sum(1 for l in lines if not l["legible"])}


def main() -> None:
    for path in (TARGET, ZIP, DELIVERY, BUILD_AUDIT):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing RD3 artifact: {path}")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan.get("kind") != "a_rd3_final_plan_v1" or plan.get("parent_intended") != "ds-rd2-v1":
        raise ValueError("Unexpected RD3 final plan kind/parent")
    selected = [s["sample_id"] for s in plan["samples"]]
    plan_by_sid = {s["sample_id"]: s for s in plan["samples"]}
    if len(selected) != 20 or len(plan_by_sid) != 20:
        raise ValueError("Final plan must contain 20 samples")
    selection_bytes = SELECTION.read_bytes()
    selection = json.loads(selection_bytes)
    if digest(SELECTION) != plan["selection_sha256"] or selection["selected_ids"] != selected:
        raise ValueError("RD3 selection differs from final plan")
    if selection.get("protocol_sha256") != plan["protocol_sha256"]:
        raise ValueError("RD3 protocol hash differs from final plan")
    seeds = {v.get("seed") for v in selection.get("reasons", {}).values()}
    if seeds != {2029}:
        raise ValueError(f"Unexpected RD3 selection seeds: {seeds}")
    if digest(EXPORT) != plan["export_sha256"]:
        raise ValueError("Export bytes differ from final plan hash")
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    if summary["export_sha256"] != plan["export_sha256"] or not summary["amount_review_complete"]:
        raise ValueError("Review summary mismatch")
    if summary["counts"] != {"images": 20, "boxes": 353, "legible": 346, "unreadable": 7}:
        raise ValueError(f"Unexpected RD3 counts: {summary['counts']}")
    if summary.get("visual_text_accuracy_certified") is not False:
        raise ValueError("visual_text_accuracy_certified must remain false")
    export_tasks = json.loads(EXPORT.read_text(encoding="utf-8"))
    if not isinstance(export_tasks, list) or len(export_tasks) != 20:
        raise ValueError("Export must contain 20 tasks")
    export_by_sid = {t["data"]["sample_id"]: t for t in export_tasks}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(selected):
        raise ValueError("Export sample identities differ from selection")

    amount_rows = {}
    with AMT_CSV.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            amount_rows[row["sample_id"]] = row
    if list(amount_rows) != selected or len(amount_rows) != 20:
        raise ValueError("Amount audit CSV must match selection order")
    for sid in selected:
        row = amount_rows[sid]
        if row["reviewer"] != "陈泳锟" or not row["reviewed_at"].strip():
            raise ValueError(f"Incomplete amount audit for {sid}")
        if row["visual_total_amount"] != plan_by_sid[sid]["total_amount"]:
            raise ValueError(f"Amount differs from final plan for {sid}")
        if not AMOUNT_RE.match(row["visual_total_amount"]):
            raise ValueError(f"Invalid/unknown amount for {sid}: {row['visual_total_amount']!r}")
    with TASK_MAPPING.open(encoding="utf-8-sig", newline="") as stream:
        mapping_rows = list(csv.DictReader(stream))
    if [r["sample_id"] for r in mapping_rows] != selected:
        raise ValueError("Task mapping CSV differs from selection")
    for index, row in enumerate(mapping_rows, 1):
        if int(row["rank"]) != index or int(row["project_id"]) != 9 or row["selection_branch"] != "RD" \
                or int(row["selection_round"]) != 3 or row["total_amount"] != amount_rows[row["sample_id"]]["visual_total_amount"]:
            raise ValueError(f"Bad task mapping row for {row['sample_id']}")

    parent_snapshot = json.loads((PARENT / "snapshot.json").read_text(encoding="utf-8"))
    if parent_snapshot.get("dataset_version") != "ds-rd2-v1" \
            or parent_snapshot.get("locked_test_sha256") != EXPECTED_LOCKED_TEST_SHA:
        raise ValueError("Unexpected parent snapshot identity")
    parent_rows = read_jsonl(PARENT / "samples.jsonl")
    parent_by_sid = {r["sample_id"]: r for r in parent_rows}
    if len(parent_rows) != 150 or len(parent_by_sid) != 150:
        raise ValueError("Unexpected ds-rd2-v1 row count")
    parent_counts = Counter(r["usage"] for r in parent_rows)
    if parent_counts != Counter({"train": 64, "val": 6, "pool": 80}):
        raise ValueError(f"Unexpected parent counts: {parent_counts}")
    pool_rows = {r["sample_id"]: r for r in parent_rows if r["usage"] == "pool"}
    if set(selected) - set(pool_rows):
        raise ValueError("RD3 selection contains non-pool samples")
    for sid in selected:
        if "annotation_path" in pool_rows[sid] or "annotation_sha256" in pool_rows[sid]:
            raise ValueError(f"Pool row has truth fields: {sid}")

    # Validate ds-fb1-v1 truth for the overlapping sample before reusing provenance claims.
    prior_fb1_doc = json.loads(PRIOR_FB1.read_text(encoding="utf-8"))
    if digest(PRIOR_FB1) != plan["reuse_from_fb1"]["prior_annotation_sha256"]:
        raise ValueError("ds-fb1-v1 0037 annotation hash differs from plan")
    if str(prior_fb1_doc["total_amount"]) != "13500" or len(prior_fb1_doc["lines"]) != 12:
        raise ValueError("Unexpected ds-fb1-v1 0037 truth")
    prior_fb1_by_id = {l["line_id"]: l for l in prior_fb1_doc["lines"]}

    (TARGET / "images").mkdir(parents=True)
    (TARGET / "annotations").mkdir(parents=True)
    old_train, old_val, existing_stats = [], [], Counter()
    old_train_files, old_val_files = [], []
    for row in parent_rows:
        if row["usage"] not in {"train", "val"}:
            continue
        sid = row["sample_id"]
        img_dst = TARGET / row["image_path"]
        shutil.copyfile(PARENT / row["image_path"], img_dst)
        if digest(img_dst) != row["image_sha256"]:
            raise ValueError(f"Parent image bytes changed for {sid}")
        ann_dst = TARGET / row["annotation_path"]
        shutil.copyfile(PARENT / row["annotation_path"], ann_dst)
        if digest(ann_dst) != row["annotation_sha256"]:
            raise ValueError(f"Parent annotation bytes changed for {sid}")
        annotation = json.loads(ann_dst.read_text(encoding="utf-8"))
        existing_stats.update(line_stats(annotation, sid))
        if row["usage"] == "train":
            old_train.append(dict(row))
            old_train_files.append((sid, row["image_sha256"], row["annotation_sha256"]))
        else:
            old_val.append(dict(row))
            old_val_files.append((sid, row["image_sha256"], row["annotation_sha256"]))
    if existing_stats != EXPECTED_EXISTING:
        raise ValueError(f"Unexpected parent annotation stats: {existing_stats}")

    new_rows, new_stats, per_sample = [], Counter(), {}
    new_annotation_shas, new_image_shas = {}, {}
    for sid in selected:
        task = export_by_sid[sid]
        if task["id"] != plan_by_sid[sid]["task_id"]:
            raise ValueError(f"Task ID mismatch for {sid}")
        image_src = PARENT / pool_rows[sid]["image_path"]
        image_dst = TARGET / f"images/{sid}.png"
        shutil.copyfile(image_src, image_dst)
        image_sha = digest(image_dst)
        if image_sha != pool_rows[sid]["image_sha256"]:
            raise ValueError(f"Image bytes differ from ds-rd2-v1 pool for {sid}")
        with Image.open(image_dst) as im:
            width, height = im.size
        if (width, height) != (plan_by_sid[sid]["width"], plan_by_sid[sid]["height"]):
            raise ValueError(f"Image size differs from final plan for {sid}")
        lines = reviewed_lines(task, width, height)
        if normalized(lines) != normalized(plan_by_sid[sid]["lines"]):
            raise ValueError(f"Export lines differ from final plan for {sid}")
        out_lines = []
        for line in lines:
            x1, y1, x2, y2 = line["bbox"]
            if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                raise ValueError(f"Out-of-bounds bbox in {sid}")
            if line["legible"] and not line["text"].strip():
                raise ValueError(f"Readable line without text in {sid}")
            if not line["legible"] and line["text"] != "":
                raise ValueError(f"Unreadable line with text in {sid}")
            if any(not (32 <= ord(ch) < 127) for ch in line["text"]):
                raise ValueError(f"Non-ASCII text in {sid}: {line['text']!r}")
            out_lines.append({"line_id": line["line_id"], "bbox": line["bbox"],
                              "text": line["text"], "legible": line["legible"]})
        if len({l["line_id"] for l in out_lines}) != len(out_lines):
            raise ValueError(f"Duplicate line_id in {sid}")
        if len({tuple(l["bbox"]) for l in out_lines}) != len(out_lines):
            raise ValueError(f"Duplicate bbox in {sid}")
        if sid == REUSE_SID:
            if len(out_lines) != 12:
                raise ValueError("RD3 0037 must retain 12 rechecked lines")
            changes = []
            for line in out_lines:
                if line["line_id"] not in prior_fb1_by_id:
                    raise ValueError("RD3 0037 line_id not reused from ds-fb1-v1")
                prior_line = prior_fb1_by_id[line["line_id"]]
                if line["bbox"] != prior_line["bbox"]:
                    raise ValueError(f"RD3 0037 bbox changed vs ds-fb1-v1 at {line['line_id']}")
                if line["text"] != prior_line["text"]:
                    changes.append({"line_id": line["line_id"], "from": prior_line["text"], "to": line["text"]})
            if len(changes) != 5:
                raise ValueError(f"Expected 5 RD3 0037 text edits vs ds-fb1-v1, got {len(changes)}")
            if amount_rows[sid]["visual_total_amount"] != "13500":
                raise ValueError("RD3 0037 amount must be re-confirmed 13500")
        annotation = {"lines": out_lines, "total_amount": amount_rows[sid]["visual_total_amount"]}
        ann_path = TARGET / f"annotations/{sid}.json"
        ann_path.write_text(json.dumps(annotation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        row = {
            "sample_id": sid, "source": pool_rows[sid]["source"],
            "original_split": pool_rows[sid]["original_split"], "group_id": pool_rows[sid]["group_id"],
            "usage": "train", "image_path": f"images/{sid}.png", "image_sha256": image_sha,
            "annotation_path": f"annotations/{sid}.json", "annotation_sha256": digest(ann_path),
        }
        new_rows.append(row)
        new_annotation_shas[sid] = row["annotation_sha256"]
        new_image_shas[sid] = image_sha
        st = line_stats(annotation, sid)
        per_sample[sid] = st
        new_stats.update(st)

    kept_pool = []
    for row in parent_rows:
        if row["usage"] != "pool" or row["sample_id"] in set(selected):
            continue
        if "annotation_path" in row or "annotation_sha256" in row:
            raise ValueError(f"Pool row has truth fields: {row['sample_id']}")
        img_dst = TARGET / row["image_path"]
        shutil.copyfile(PARENT / row["image_path"], img_dst)
        if digest(img_dst) != row["image_sha256"]:
            raise ValueError(f"Pool image bytes changed for {row['sample_id']}")
        kept_pool.append(dict(row))

    rows = old_train + new_rows + old_val + kept_pool
    counts = Counter(r["usage"] for r in rows)
    if counts != Counter({"train": 84, "val": 6, "pool": 60}) or len(rows) != 150:
        raise ValueError(f"Wrong RD3 usage counts: {counts} / {len(rows)}")
    if len({r["sample_id"] for r in rows}) != 150:
        raise ValueError("Duplicate sample_id in RD3")
    if len(list((TARGET / "annotations").glob("*.json"))) != 90:
        raise ValueError("Expected 90 annotation files")
    if len(list((TARGET / "images").glob("*.png"))) != 150:
        raise ValueError("Expected 150 images")
    if new_stats != EXPECTED_NEW:
        raise ValueError(f"Unexpected new RD3 stats: {new_stats}")
    total_stats = {
        "boxes": existing_stats["boxes"] + new_stats["boxes"],
        "legible": existing_stats["legible"] + new_stats["legible"],
        "unreadable": existing_stats["unreadable"] + new_stats["unreadable"],
    }
    if total_stats != {"boxes": 1630, "legible": 1613, "unreadable": 17}:
        raise ValueError(f"Unexpected total stats: {total_stats}")

    snapshot = {
        "schema_version": parent_snapshot["schema_version"],
        "dataset_version": "ds-rd3-v1",
        "parent_version": "ds-rd2-v1",
        "source_revision": parent_snapshot["source_revision"],
        "label_schema_version": parent_snapshot["label_schema_version"],
        "locked_test_sha256": parent_snapshot["locked_test_sha256"],
        "samples_file": "samples.jsonl",
    }
    (TARGET / "snapshot.json").write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with (TARGET / "samples.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")

    with zipfile.ZipFile(ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(TARGET.rglob("*")):
            if path.is_file():
                info = zipfile.ZipInfo(path.relative_to(TARGET).as_posix(), date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    with zipfile.ZipFile(ZIP) as archive:
        if archive.testzip() is not None:
            raise ValueError("ZIP CRC self-check failed")
        zip_names = archive.namelist()
        if len(zip_names) != 242 or len([n for n in zip_names if n.startswith("images/")]) != 150 \
                or len([n for n in zip_names if n.startswith("annotations/")]) != 90:
            raise ValueError(f"Unexpected ZIP member layout: {len(zip_names)} files")

    created_at = datetime.now(timezone.utc).isoformat()
    delivery = {
        "dataset_version": "ds-rd3-v1",
        "parent_version": "ds-rd2-v1",
        "created_at": created_at,
        "source_revision": snapshot["source_revision"],
        "locked_test_sha256": snapshot["locked_test_sha256"],
        "counts": {"train": 84, "val": 6, "pool": 60},
        "existing_64_train_images_unchanged": True,
        "fixed_val_unchanged": True,
        "existing_70_annotations_unchanged": True,
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "19 张新图为 PaddleOCR 3.2.0 预训练模型草稿，cord_train_0037 复用 ds-fb1-v1 已复核 12 行作草稿后由 A 逐行复查；"
                                     "A 在 3 份确认页复核：文字 191 条不确定行（确认可读 127 含改字 34、删除框 57、标记不可读 7）、"
                                     "20 张整图检查（通过 3/需修正 17，删 10 条自动行、补 7 框、扩展修正 0574 L10 1 框）、金额 20/20 独立确认；"
                                     "高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证。",
        "rd3_new_20": {
            "sample_ids": selected, "boxes": 353, "legible": 346, "unreadable": 7,
            "reliable_total_amounts": 20, "amount_null": 0,
            "per_sample_lines": per_sample,
            "per_sample_amounts": {sid: amount_rows[sid]["visual_total_amount"] for sid in selected},
            "prelabel_model": "19 张新图：PaddleOCR 3.2.0 cached pretrained PP-OCRv5_server_det + en_PP-OCRv5_mobile_rec (CPU, English)；"
                              "cord_train_0037：复用 ds-fb1-v1 已复核标注作复查草稿；均不是 R0/RD1/RD2 模型推理",
            "human_review_summary": {
                "draft_rows": 413, "deleted_draft_rows": 67, "kept_draft_rows": 346,
                "additions": 7, "auto_box_edits": 1, "text_edited_rows": 34,
                "image_deleted_boxes_total": 64,
                "text_confirm_decisions": {"确认可读": 127, "删除框": 57, "标记不可读": 7},
            },
            "fb1_reuse": {
                "sample_id": REUSE_SID, "prior_snapshot": "ds-fb1-v1",
                "prior_annotation_sha256": digest(PRIOR_FB1),
                "prior_total_amount": "13500", "prior_line_count": 12,
                "prior_line_ids_reused": True, "rd3_total_amount": "13500",
                "amount_reconfirmed_equal": True,
                "text_changes_vs_prior": plan["reuse_from_fb1"]["text_changes_vs_prior"],
                "note": plan["reuse_from_fb1"]["note"],
            },
        },
        "existing_70_annotation_stats": dict(existing_stats),
        "total_annotation_stats": total_stats,
        "timing": {
            "actual_manual_seconds": None,
            "timing_log_sha256": plan["timing"]["timing_log_sha256"],
            "note": "A 使用本地 HTML 确认页批量填写 3 份确认表；未逐图记录真实起止/暂停时间，"
                    "前瞻计时模板 data/handoffs/a_rd3_timing_log_v1.csv 保持空白，不用 lead_time 或估算倒填。",
        },
        "provenance": {
            "rd3_selection_json_sha256": digest(SELECTION),
            "rd3_selection_protocol_sha256": selection.get("protocol_sha256"),
            "rd3_selection_seed": 2029,
            "review_export_sha256": digest(EXPORT),
            "review_export_summary_sha256": digest(SUMMARY),
            "human_confirmation_evidence_sha256": digest(CONFIRM_EV),
            "task_mapping_csv_sha256": digest(TASK_MAPPING),
            "text_confirm_filled_sha256": plan["raw_filled_csvs"]["text"]["sha256"],
            "image_check_filled_sha256": plan["raw_filled_csvs"]["image"]["sha256"],
            "amount_confirm_filled_sha256": plan["raw_filled_csvs"]["amount"]["sha256"],
            "amount_audit_csv_sha256": digest(AMT_CSV),
            "amount_apply_audit_sha256": digest(AMT_JSON),
            "text_template_sha256": plan["text_template_sha256"],
            "fb1_prior_0037_annotation_sha256": digest(PRIOR_FB1),
            "raw_filled_csvs_archived_local": "data/handoffs/received_from_user/rd3_confirm_20261227/ (not in git)",
        },
        "artifacts": {
            "snapshot_json_sha256": digest(TARGET / "snapshot.json"),
            "samples_jsonl_sha256": digest(TARGET / "samples.jsonl"),
            "zip_path": "data/snapshots/ds-rd3-v1.zip",
            "zip_sha256": digest(ZIP),
            "zip_bytes": ZIP.stat().st_size,
            "file_count": len([p for p in TARGET.rglob("*") if p.is_file()]),
        },
    }
    DELIVERY.write_text(json.dumps(delivery, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_audit = {
        "built_at": created_at, "dataset_version": "ds-rd3-v1",
        "parent_version": "ds-rd2-v1", "target": str(TARGET), "zip": str(ZIP),
        "counts": dict(counts), "new_stats": dict(new_stats),
        "existing_70_annotation_stats": dict(existing_stats),
        "total_annotation_stats": total_stats,
        "per_sample_lines": per_sample,
        "amounts": {sid: amount_rows[sid]["visual_total_amount"] for sid in selected},
        "old_64_train_files": [{"sample_id": s, "image_sha256": img, "annotation_sha256": ann} for s, img, ann in old_train_files],
        "old_6_val_files": [{"sample_id": s, "image_sha256": img, "annotation_sha256": ann} for s, img, ann in old_val_files],
        "kept_60_pool": [{"sample_id": r["sample_id"], "image_sha256": r["image_sha256"]} for r in kept_pool],
        "new_20": [{"sample_id": sid, "image_sha256": new_image_shas[sid],
                    "annotation_sha256": new_annotation_shas[sid], **per_sample[sid]} for sid in selected],
        "zip_sha256": delivery["artifacts"]["zip_sha256"],
        "zip_bytes": ZIP.stat().st_size,
        "zip_files": 242,
        "zip_crc_ok": True,
    }
    BUILD_AUDIT.write_text(json.dumps(build_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "zip": str(ZIP), "zip_sha256": delivery["artifacts"]["zip_sha256"],
        "zip_bytes": ZIP.stat().st_size,
        "snapshot_json_sha256": delivery["artifacts"]["snapshot_json_sha256"],
        "samples_sha256": delivery["artifacts"]["samples_jsonl_sha256"],
        "counts": dict(counts), "new_stats": dict(new_stats),
        "existing_stats": dict(existing_stats), "total_stats": total_stats,
        "delivery": str(DELIVERY),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
