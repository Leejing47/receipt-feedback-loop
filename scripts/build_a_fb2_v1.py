"""Build and self-check FB2 snapshot ds-fb2-v1.

Parent is ds-fb1-v1 (44 train / 6 val / 100 pool, no truth in pool).
Counts: 64 train (44 existing + 20 new FB2) / 6 val / 80 pool (no truth).
Existing 44 train + 6 val images and annotations keep parent bytes; FB2 adds
only the 20 frozen FB2 samples as train. Nine FB2 samples overlap ds-rd3-v1:
7 passed images are exact byte copies of ds-rd3-v1 annotations, 0158/0373
keep prior line_ids/bboxes/text with A-requested deletions and additions.
No locked test content enters the snapshot.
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

PARENT = ROOT / "data/snapshots/ds-fb1-v1"
TARGET = ROOT / "data/snapshots/ds-fb2-v1"
ZIP = ROOT / "data/snapshots/ds-fb2-v1.zip"
PRIOR_RD3 = ROOT / "data/snapshots/ds-rd3-v1"
PLAN = ROOT / "data/handoffs/a_fb2_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_fb2_review_export_final_v1.json"
SUMMARY = ROOT / "docs/evidence/A_fb2_review_export_summary_v1.json"
CONFIRM_EV = ROOT / "docs/evidence/A_fb2_human_confirmation_v1.json"
TASK_MAPPING = ROOT / "docs/evidence/A_fb2_task_mapping_v1.csv"
AMT_CSV = ROOT / "data/audits/a_fb2_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_fb2_amount_apply_v1.json"
FB2_DIR = ROOT / "data/handoffs/received_from_B/FB2_local_gpu_v1_20261227/extracted"
SELECTION = FB2_DIR / "FB2.json"
FB2_TASKS = FB2_DIR / "FB2_tasks_for_A.csv"
DELIVERY = ROOT / "docs/evidence/A_fb2_delivery_summary_v1.json"
BUILD_AUDIT = ROOT / "data/audits/a_fb2_build_v1.json"
REVIEW_PLAN = ROOT / "data/handoffs/a_fb2_review_plan.json"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")
EXPECTED_NEW = Counter({"boxes": 268, "legible": 259, "unreadable": 9})
EXPECTED_EXISTING = Counter({"boxes": 892, "legible": 892, "unreadable": 0})
EXPECTED_LOCKED_TEST_SHA = "b76ccb8cdb0d44917a3397088d5aa26ecff36b6195120f5eeff7efb8a31d5c27"
EXPECTED_SELECTION_SHA = "7fc6c0b7c19f035cc4870a2a80429ae63c2e6f855ae72b93007537db8c61beeb"
EXPECTED_PROTOCOL_SHA = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
PASSED_IMAGES = {
    "cord_train_0381", "cord_train_0400", "cord_train_0506", "cord_train_0536",
    "cord_train_0541", "cord_train_0579", "cord_train_0595",
}
EDITED_REUSE = {"cord_train_0158", "cord_train_0373"}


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
            raise FileExistsError(f"Refusing to overwrite existing FB2 artifact: {path}")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan.get("kind") != "a_fb2_final_plan_v1" or plan.get("parent_intended") != "ds-fb1-v1":
        raise ValueError("Unexpected FB2 final plan kind/parent")
    selected = [s["sample_id"] for s in plan["samples"]]
    plan_by_sid = {s["sample_id"]: s for s in plan["samples"]}
    if len(selected) != 20 or len(plan_by_sid) != 20:
        raise ValueError("Final plan must contain 20 samples")
    selection_bytes = SELECTION.read_bytes()
    selection = json.loads(selection_bytes)
    if digest(SELECTION) != EXPECTED_SELECTION_SHA or digest(SELECTION) != plan["selection_sha256"]:
        raise ValueError("B FB2.json bytes differ from frozen selection hash")
    if selection["selected_ids"] != selected:
        raise ValueError("FB2 selection differs from final plan")
    if selection.get("protocol_sha256") != EXPECTED_PROTOCOL_SHA or selection.get("protocol_sha256") != plan["protocol_sha256"]:
        raise ValueError("FB2 protocol hash differs")
    if selection.get("branch") != "FB" or selection.get("round") != 2 or selection.get("model_version") != "FB1":
        raise ValueError("FB2 selection branch/round/model mismatch")
    if {v.get("strategy") for v in selection["reasons"].values()} != {"user_feedback"}:
        raise ValueError("Unexpected FB2 selection strategy")
    if digest(EXPORT) != plan["export_sha256"]:
        raise ValueError("Export bytes differ from final plan hash")
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    if summary["export_sha256"] != plan["export_sha256"] or not summary["amount_review_complete"]:
        raise ValueError("Review summary mismatch")
    if summary["counts"] != {"images": 20, "boxes": 268, "legible": 259, "unreadable": 9}:
        raise ValueError(f"Unexpected FB2 counts: {summary['counts']}")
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
    review = json.loads(REVIEW_PLAN.read_text(encoding="utf-8"))
    review_meta = {t["sample_id"]: t for t in review["tasks"]}
    if [r["sample_id"] for r in mapping_rows] != selected:
        raise ValueError("Task mapping CSV differs from selection")
    for index, row in enumerate(mapping_rows, 1):
        sid = row["sample_id"]
        m = review_meta[sid]
        if int(row["rank"]) != index or int(row["project_id"]) != 10 or row["selection_branch"] != "FB" \
                or int(row["selection_round"]) != 2 or row["total_amount"] != amount_rows[sid]["visual_total_amount"] \
                or int(row["task_id"]) != m["task_id"] or row["feedback_id"] != m["feedback_id"] \
                or row["prediction_id"] != m["prediction_id"] \
                or int(row["annotation_id"]) != plan_by_sid[sid]["annotation_id"]:
            raise ValueError(f"Bad task mapping row for {sid}")

    parent_snapshot = json.loads((PARENT / "snapshot.json").read_text(encoding="utf-8"))
    if parent_snapshot.get("dataset_version") != "ds-fb1-v1" \
            or parent_snapshot.get("locked_test_sha256") != EXPECTED_LOCKED_TEST_SHA:
        raise ValueError("Unexpected parent snapshot identity")
    parent_rows = read_jsonl(PARENT / "samples.jsonl")
    parent_by_sid = {r["sample_id"]: r for r in parent_rows}
    if len(parent_rows) != 150 or len(parent_by_sid) != 150:
        raise ValueError("Unexpected ds-fb1-v1 row count")
    parent_counts = Counter(r["usage"] for r in parent_rows)
    if parent_counts != Counter({"train": 44, "val": 6, "pool": 100}):
        raise ValueError(f"Unexpected parent counts: {parent_counts}")
    pool_rows = {r["sample_id"]: r for r in parent_rows if r["usage"] == "pool"}
    if set(selected) - set(pool_rows):
        raise ValueError("FB2 selection contains non-pool samples")
    for sid in selected:
        if "annotation_path" in pool_rows[sid] or "annotation_sha256" in pool_rows[sid]:
            raise ValueError(f"Pool row has truth fields: {sid}")

    reuse_meta = plan["rd3_reuse"]
    if set(reuse_meta) != PASSED_IMAGES | EDITED_REUSE:
        raise ValueError("Unexpected rd3_reuse sample set in final plan")
    prior_docs = {}
    for sid in sorted(PASSED_IMAGES | EDITED_REUSE):
        prior_path = PRIOR_RD3 / f"annotations/{sid}.json"
        if digest(prior_path) != reuse_meta[sid]["prior_annotation_sha256"]:
            raise ValueError(f"ds-rd3-v1 prior annotation hash changed for {sid}")
        prior_docs[sid] = json.loads(prior_path.read_text(encoding="utf-8"))
    for sid in sorted(PASSED_IMAGES):
        if reuse_meta[sid]["copy_mode"] != "exact_copy_prior_lines":
            raise ValueError(f"Passed image not marked exact copy: {sid}")
    for sid in sorted(EDITED_REUSE):
        if reuse_meta[sid]["copy_mode"] != "prior_line_ids_reused_with_edits":
            raise ValueError(f"Edited reuse not marked with edits: {sid}")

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
    reuse_checks = {}
    for sid in selected:
        task = export_by_sid[sid]
        if task["id"] != plan_by_sid[sid]["task_id"]:
            raise ValueError(f"Task ID mismatch for {sid}")
        image_src = PARENT / pool_rows[sid]["image_path"]
        image_dst = TARGET / f"images/{sid}.png"
        shutil.copyfile(image_src, image_dst)
        image_sha = digest(image_dst)
        if image_sha != pool_rows[sid]["image_sha256"] or image_sha != review_meta[sid]["image_sha256"]:
            raise ValueError(f"Image bytes differ from ds-fb1-v1 pool/B task list for {sid}")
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
        annotation = {"lines": out_lines, "total_amount": amount_rows[sid]["visual_total_amount"]}
        ann_path = TARGET / f"annotations/{sid}.json"
        ann_path.write_text(json.dumps(annotation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if sid in PASSED_IMAGES:
            prior = prior_docs[sid]
            if normalized(out_lines) != normalized(prior["lines"]) \
                    or amount_rows[sid]["visual_total_amount"] != str(prior["total_amount"]):
                raise ValueError(f"Passed image differs from ds-rd3-v1 truth: {sid}")
            if [l["line_id"] for l in out_lines] != [l["line_id"] for l in prior["lines"]]:
                raise ValueError(f"Passed image does not keep ds-rd3-v1 line order: {sid}")
            reuse_checks[sid] = {
                "copy_mode": "exact_copy_prior_lines",
                "prior_annotation_sha256": reuse_meta[sid]["prior_annotation_sha256"],
                "new_annotation_sha256": digest(ann_path),
                "annotation_bytes_identical_to_prior": digest(ann_path) == reuse_meta[sid]["prior_annotation_sha256"],
                "lines": len(out_lines), "total_amount": amount_rows[sid]["visual_total_amount"],
            }
        elif sid in EDITED_REUSE:
            prior = prior_docs[sid]
            prior_by_id = {l["line_id"]: l for l in prior["lines"]}
            changed = []
            for line in out_lines:
                pl = prior_by_id.get(line["line_id"])
                if pl is None:
                    changed.append({"new_line_id": line["line_id"], "bbox": line["bbox"], "text": line["text"]})
                    continue
                if line["bbox"] != pl["bbox"] or line["text"] != pl["text"] \
                        or bool(line["legible"]) != bool(pl["legible"]):
                    raise ValueError(f"Edited reuse changed a retained prior line: {sid} {line['line_id']}")
            kept_ids = [l["line_id"] for l in out_lines if l["line_id"] in prior_by_id]
            prior_kept = [l["line_id"] for l in prior["lines"] if l["line_id"] in set(kept_ids)]
            if kept_ids != prior_kept:
                raise ValueError(f"Edited reuse does not preserve prior line order: {sid}")
            removed = [l["line_id"] for l in prior["lines"] if l["line_id"] not in set(kept_ids)]
            expected_new = 2 if sid == "cord_train_0158" else 3  # 0158 补 2 框；0373 补 3 框并删 1 行
            if len(changed) != expected_new or len(removed) != (0 if sid == "cord_train_0158" else 1):
                raise ValueError(f"Unexpected edit counts for reused {sid}: added={len(changed)} removed={len(removed)}")
            reuse_checks[sid] = {
                "copy_mode": "prior_line_ids_reused_with_edits",
                "prior_annotation_sha256": reuse_meta[sid]["prior_annotation_sha256"],
                "new_annotation_sha256": digest(ann_path),
                "lines": len(out_lines),
                "kept_prior_line_ids": kept_ids, "removed_prior_line_ids": removed,
                "added_lines": changed, "total_amount": amount_rows[sid]["visual_total_amount"],
            }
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
    if counts != Counter({"train": 64, "val": 6, "pool": 80}) or len(rows) != 150:
        raise ValueError(f"Wrong FB2 usage counts: {counts} / {len(rows)}")
    if len({r["sample_id"] for r in rows}) != 150:
        raise ValueError("Duplicate sample_id in FB2")
    if len(list((TARGET / "annotations").glob("*.json"))) != 70:
        raise ValueError("Expected 70 annotation files")
    if len(list((TARGET / "images").glob("*.png"))) != 150:
        raise ValueError("Expected 150 images")
    if new_stats != EXPECTED_NEW:
        raise ValueError(f"Unexpected new FB2 stats: {new_stats}")
    total_stats = {
        "boxes": existing_stats["boxes"] + new_stats["boxes"],
        "legible": existing_stats["legible"] + new_stats["legible"],
        "unreadable": existing_stats["unreadable"] + new_stats["unreadable"],
    }
    if total_stats != {"boxes": 1160, "legible": 1151, "unreadable": 9}:
        raise ValueError(f"Unexpected total stats: {total_stats}")

    snapshot = {
        "schema_version": parent_snapshot["schema_version"],
        "dataset_version": "ds-fb2-v1",
        "parent_version": "ds-fb1-v1",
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
        if len(zip_names) != 222 or len([n for n in zip_names if n.startswith("images/")]) != 150 \
                or len([n for n in zip_names if n.startswith("annotations/")]) != 70:
            raise ValueError(f"Unexpected ZIP member layout: {len(zip_names)} files")
        for name in zip_names:
            if archive.read(name) != (TARGET / name).read_bytes():
                raise ValueError(f"ZIP member differs from snapshot directory: {name}")

    created_at = datetime.now(timezone.utc).isoformat()
    delivery = {
        "dataset_version": "ds-fb2-v1",
        "parent_version": "ds-fb1-v1",
        "created_at": created_at,
        "source_revision": snapshot["source_revision"],
        "label_schema_version": snapshot["label_schema_version"],
        "locked_test_sha256": snapshot["locked_test_sha256"],
        "counts": {"train": 64, "val": 6, "pool": 80},
        "existing_44_train_images_unchanged": True,
        "fixed_val_unchanged": True,
        "existing_50_annotations_unchanged": True,
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "FB2 20 张：11 张新图以 PaddleOCR 3.2.0 预训练模型草稿为起点（69 条不确定行由 A 逐行确认），"
                                     "9 张复用 ds-rd3-v1 已复核标注（7 张通过图逐行精确复制先验，0158/0373 保留先验 line_id/bbox/文本并增删补框）；"
                                     "A 在 3 份确认页复核：文字 69 条不确定行（确认可读 31 含改字 15、删除框 29、标记不可读 9）、"
                                     "20 张整图检查（通过 7/需修正 13，删 31 行、补 8 框、0102 合并 5 组）、金额 20/20 独立确认；"
                                     "高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证。",
        "fb2_new_20": {
            "sample_ids": selected, "boxes": 268, "legible": 259, "unreadable": 9,
            "reliable_total_amounts": 20, "amount_null": 0,
            "per_sample_lines": per_sample,
            "per_sample_amounts": {sid: amount_rows[sid]["visual_total_amount"] for sid in selected},
            "prelabel_model": "11 张新图：PaddleOCR 3.2.0 cached pretrained PP-OCRv5_server_det + en_PP-OCRv5_mobile_rec (CPU, English)；"
                              "9 张复用图：ds-rd3-v1 已人工复核标注复用草稿；均不是 FB1 模型推理",
            "human_review_summary": {
                "draft_rows": 298, "deleted_draft_rows": 31, "kept_draft_rows": 267,
                "merges": 5, "merged_members_absorbed": 12, "additions": 8,
                "text_edited_rows": 15,
                "text_confirm_decisions": {"确认可读": 31, "删除框": 29, "标记不可读": 9},
                "normalized_fullwidth_rows": summary["human_confirmation"]["text_fullwidth_normalized"],
                "auto_text_normalizations": summary["human_confirmation"]["auto_text_normalizations"],
            },
            "rd3_reuse": reuse_checks,
            "feedback_loop_mapping": [{
                "rank": int(r["rank"]), "sample_id": r["sample_id"],
                "feedback_id": r["feedback_id"], "prediction_id": r["prediction_id"],
                "label_studio_task_id": int(r["task_id"]),
                "label_studio_annotation_id": int(r["annotation_id"]),
            } for r in mapping_rows],
        },
        "existing_50_annotation_stats": dict(existing_stats),
        "total_annotation_stats": total_stats,
        "timing": {
            "actual_manual_seconds": None,
            "timing_log_sha256": plan["timing"]["timing_log_sha256"],
            "note": "A 使用本地 HTML 确认页批量填写 3 份确认表；未逐图记录真实起止/暂停时间，"
                    "前瞻计时模板 data/handoffs/a_fb2_timing_log_v1.csv 保持空白，不用 lead_time 或估算倒填。",
        },
        "provenance": {
            "B_FB2_json_sha256": digest(SELECTION),
            "B_FB2_tasks_for_A_csv_sha256": digest(FB2_TASKS),
            "fb2_selection_protocol_sha256": selection["protocol_sha256"],
            "fb2_selection_branch_round_model": "FB/2/FB1",
            "fb2_selection_feedback_sha256": selection["feedback_sha256"],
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
            "raw_filled_csvs_archived_local": "data/handoffs/received_from_user/fb2_confirm_20261228/ (not in git)",
        },
        "artifacts": {
            "snapshot_json_sha256": digest(TARGET / "snapshot.json"),
            "samples_jsonl_sha256": digest(TARGET / "samples.jsonl"),
            "zip_path": "data/snapshots/ds-fb2-v1.zip",
            "zip_sha256": digest(ZIP),
            "zip_bytes": ZIP.stat().st_size,
            "file_count": len([p for p in TARGET.rglob("*") if p.is_file()]),
        },
    }
    DELIVERY.write_text(json.dumps(delivery, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_audit = {
        "built_at": created_at, "dataset_version": "ds-fb2-v1",
        "parent_version": "ds-fb1-v1", "target": str(TARGET), "zip": str(ZIP),
        "counts": dict(counts), "new_stats": dict(new_stats),
        "existing_50_annotation_stats": dict(existing_stats),
        "total_annotation_stats": total_stats,
        "per_sample_lines": per_sample,
        "amounts": {sid: amount_rows[sid]["visual_total_amount"] for sid in selected},
        "old_44_train_files": [{"sample_id": s, "image_sha256": img, "annotation_sha256": ann} for s, img, ann in old_train_files],
        "old_6_val_files": [{"sample_id": s, "image_sha256": img, "annotation_sha256": ann} for s, img, ann in old_val_files],
        "kept_80_pool": [{"sample_id": r["sample_id"], "image_sha256": r["image_sha256"]} for r in kept_pool],
        "new_20": [{"sample_id": sid, "image_sha256": new_image_shas[sid],
                    "annotation_sha256": new_annotation_shas[sid], **per_sample[sid]} for sid in selected],
        "zip_sha256": delivery["artifacts"]["zip_sha256"],
        "zip_bytes": ZIP.stat().st_size,
        "zip_files": 222,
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
