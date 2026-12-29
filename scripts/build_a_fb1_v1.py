"""Build and self-check independent FB1 snapshot ds-fb1-v1.

Parent is ds-r0-v1 (not the RD1/RD2 chain). Counts: 44 train (initial 24 +
FB1 20) / 6 unchanged val / 100 remaining pool (no truth). Initial 24 train and
6 val images/annotations stay byte-identical; only the FB1 20 images gain truth.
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

PARENT = ROOT / "data/snapshots/ds-r0-v1"
TARGET = ROOT / "data/snapshots/ds-fb1-v1"
ZIP = ROOT / "data/snapshots/ds-fb1-v1.zip"
PLAN = ROOT / "data/handoffs/a_fb1_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_fb1_review_export_final_v1.json"
SUMMARY = ROOT / "docs/evidence/A_fb1_review_export_summary_v1.json"
CONFIRM_EV = ROOT / "docs/evidence/A_fb1_human_confirmation_v1.json"
AMT_CSV = ROOT / "data/audits/a_fb1_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_fb1_amount_apply_v1.json"
SELECTION_GPU = ROOT / "docs/data/FB1_selection_gpu_runtime.json"
TASK_MAPPING_CSV = ROOT / "docs/evidence/A_fb1_task_mapping_v1.csv"
TIMING_LOG = ROOT / "data/handoffs/a_fb1_timing_log_v1.csv"
DELIVERY = ROOT / "docs/evidence/A_fb1_delivery_summary_v1.json"
BUILD_AUDIT = ROOT / "data/audits/a_fb1_build_v1.json"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")
EXPECTED_SELECTION_SHA256 = "5f4484114614016e6665faca915f1e6b50e14afc52f1bbaa8fea97de8a427f05"
EXPECTED_PROTOCOL_SHA256 = "35791aa0d9c04760a7fc6b4c6be5c3bd609c53f1be5b8fdf0565b9ed5da94cff"
EXPECTED_BUNDLE_SHA256 = "ee521eae6f80d47d988beddd42878bbc6c6bb4d9a815fa2da584d897ef6ee71c"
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
    for path in (ZIP, DELIVERY, BUILD_AUDIT):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite existing FB1 artifact: {path}")
    if (TARGET / "snapshot.json").exists():
        raise FileExistsError(f"Refusing to overwrite existing FB1 snapshot: {TARGET}")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if (plan.get("kind") != "a_fb1_final_plan_v1" or plan.get("parent_intended") != "ds-r0-v1"
            or plan.get("runtime") != "local-gpu-v1" or plan.get("model_version") != "R0"
            or plan.get("protocol_sha256") != EXPECTED_PROTOCOL_SHA256
            or plan.get("bundle_sha256") != EXPECTED_BUNDLE_SHA256
            or plan.get("selection_sha256") != EXPECTED_SELECTION_SHA256):
        raise ValueError("Unexpected FB1 final plan identity/parent")
    selected = [s["sample_id"] for s in plan["samples"]]
    plan_by_sid = {s["sample_id"]: s for s in plan["samples"]}
    if len(selected) != 20 or len(plan_by_sid) != 20:
        raise ValueError("Final plan must contain 20 FB1 samples")
    selection_bytes = SELECTION_GPU.read_bytes()
    selection = json.loads(selection_bytes)
    if (digest(SELECTION_GPU) != EXPECTED_SELECTION_SHA256
            or selection.get("selected_ids") != selected
            or selection.get("branch") != "FB" or selection.get("round") != 1
            or selection.get("model_version") != "R0"
            or selection.get("protocol_sha256") != EXPECTED_PROTOCOL_SHA256):
        raise ValueError("FB1 frozen selection differs from final plan")
    if digest(EXPORT) != plan["export_sha256"]:
        raise ValueError("Export bytes differ from final plan hash")
    with TASK_MAPPING_CSV.open(encoding="utf-8-sig", newline="") as stream:
        mapping_csv = list(csv.DictReader(stream))
    if [r["sample_id"] for r in mapping_csv] != selected:
        raise ValueError("Task mapping CSV order differs from FB1 selection")
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    if (summary["export_sha256"] != plan["export_sha256"]
            or summary["selection_sha256"] != EXPECTED_SELECTION_SHA256
            or not summary["amount_review_complete"]):
        raise ValueError("FB1 review summary mismatch")
    if summary["counts"] != {"images": 20, "boxes": 305, "legible": 305, "unreadable": 0}:
        raise ValueError(f"Unexpected FB1 counts: {summary['counts']}")
    if summary["origin_stats"] != {
            "new": {"samples": 12, "boxes": 181, "legible": 181, "unreadable": 0,
                    "added_boxes": 3, "deleted_draft_boxes": 32},
            "reused": {"samples": 8, "boxes": 124, "legible": 124, "unreadable": 0,
                       "added_boxes": 3, "deleted_draft_boxes": 0}}:
        raise ValueError("Unexpected FB1 origin stats")
    export_tasks = json.loads(EXPORT.read_text(encoding="utf-8"))
    if not isinstance(export_tasks, list) or len(export_tasks) != 20:
        raise ValueError("FB1 export must contain 20 tasks")
    export_by_sid = {t["data"]["sample_id"]: t for t in export_tasks}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(selected):
        raise ValueError("FB1 export sample identities differ from selection")
    plan_mapping = {m["sample_id"]: m for m in plan["task_mapping"]}
    if len(plan_mapping) != 20 or set(plan_mapping) != set(selected):
        raise ValueError("Final plan task mapping incomplete")
    for row in mapping_csv:
        m = plan_mapping[row["sample_id"]]
        if (int(row["task_id"]) != int(m["task_id"]) or row["feedback_id"] != m["feedback_id"]
                or row["prediction_id"] != m["prediction_id"]
                or row["idempotency_key"] != m["idempotency_key"]
                or str(row["annotation_id"]) != str(m["annotation_id"])):
            raise ValueError(f"Task mapping CSV differs from final plan for {row['sample_id']}")
    for sid in selected:
        t = export_by_sid[sid]
        m = plan_mapping[sid]
        if (int(t["id"]) != int(m["task_id"]) or t["id"] != plan_by_sid[sid]["task_id"]
                or m["feedback_id"] != plan_by_sid[sid]["feedback_id"]
                or m["prediction_id"] != plan_by_sid[sid]["prediction_id"]):
            raise ValueError(f"Task mapping differs for {sid}")
        if (t["data"].get("feedback_id") != m["feedback_id"]
                or t["data"].get("prediction_id") != m["prediction_id"]
                or t["data"].get("idempotency_key") != m["idempotency_key"]):
            raise ValueError(f"Exported task data mapping differs for {sid}")
        if not t.get("predictions"):
            raise ValueError(f"Exported task lost prediction for {sid}")
    for sid, snap in REUSED_PRIOR_SNAPSHOT.items():
        prior = plan_by_sid[sid].get("prior_annotation")
        ann_path = ROOT / "data/snapshots" / snap / "annotations" / f"{sid}.json"
        if not prior or prior.get("prior_snapshot") != snap or prior.get("prior_annotation_sha256") != digest(ann_path):
            raise ValueError(f"Reused prior provenance mismatch for {sid}")
    if {s for s in selected if plan_by_sid[s]["origin"] == "reused"} != set(REUSED_PRIOR_SNAPSHOT):
        raise ValueError("Reused origin set differs from expected 8 overlap samples")

    amount_rows = {}
    with AMT_CSV.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            amount_rows[row["sample_id"]] = row
    if list(amount_rows) != selected or len(amount_rows) != 20:
        raise ValueError("Amount audit CSV must match selection order")
    amt_apply = json.loads(AMT_JSON.read_text(encoding="utf-8"))
    if amt_apply["reliable_non_null"] != 20 or amt_apply["null_rows"] != 0:
        raise ValueError("Unexpected amount reliability counts")
    for sid in selected:
        row = amount_rows[sid]
        if not row["reviewer"].strip():
            raise ValueError(f"Missing amount reviewer for {sid}")
        if row["reviewed_at"].strip():
            raise ValueError(f"Unexpected reviewed_at value for {sid}; human time must stay blank")
        if row["visual_total_amount"] != plan_by_sid[sid]["total_amount"]:
            raise ValueError(f"Amount differs from final plan for {sid}")
        if row["visual_total_amount"] == "null" or not AMOUNT_RE.match(row["visual_total_amount"]):
            raise ValueError(f"Invalid/unreliable amount for FB1 sample {sid}: {row['visual_total_amount']!r}")
    if digest(AMT_CSV) != summary["amount_review"]["audit_csv_sha256"]:
        raise ValueError("Amount audit CSV hash differs from review summary")
    changes = [c["sample_id"] for c in amt_apply["value_changes_vs_ai_candidate"]]
    if changes != ["cord_train_0182"] or amount_rows["cord_train_0182"]["visual_total_amount"] != "18000":
        raise ValueError("Unexpected amount override vs AI candidate")

    parent_snapshot = json.loads((PARENT / "snapshot.json").read_text(encoding="utf-8"))
    parent_rows = read_jsonl(PARENT / "samples.jsonl")
    parent_by_sid = {r["sample_id"]: r for r in parent_rows}
    if (parent_snapshot.get("dataset_version") != "ds-r0-v1"
            or parent_snapshot.get("schema_version") != "receipt-dataset-v1"
            or parent_snapshot.get("label_schema_version") != "text_line-v1"):
        raise ValueError("Unexpected ds-r0-v1 parent metadata")
    if len(parent_rows) != 150 or len(parent_by_sid) != 150:
        raise ValueError("Unexpected ds-r0-v1 row count")
    parent_counts = Counter(r["usage"] for r in parent_rows)
    if parent_counts != Counter({"train": 24, "val": 6, "pool": 120}):
        raise ValueError(f"Unexpected ds-r0-v1 counts: {parent_counts}")
    if len(list((PARENT / "annotations").glob("*.json"))) != 30 or len(list((PARENT / "images").glob("*.png"))) != 150:
        raise ValueError("Unexpected ds-r0-v1 file counts")
    pool_rows = {r["sample_id"]: r for r in parent_rows if r["usage"] == "pool"}
    if set(selected) - set(pool_rows):
        raise ValueError("FB1 selection contains non-pool samples")
    for sid in selected:
        if "annotation_path" in pool_rows[sid] or "annotation_sha256" in pool_rows[sid]:
            raise ValueError(f"Parent pool row has truth fields: {sid}")

    (TARGET / "images").mkdir(parents=True, exist_ok=True)
    (TARGET / "annotations").mkdir(parents=True, exist_ok=True)
    old_train, old_val, existing_stats = [], [], Counter()
    old_train_files, old_val_files = [], []
    for row in parent_rows:
        if row["usage"] not in {"train", "val"}:
            continue
        sid = row["sample_id"]
        img_dst = TARGET / row["image_path"]
        ann_dst = TARGET / row["annotation_path"]
        shutil.copyfile(PARENT / row["image_path"], img_dst)
        shutil.copyfile(PARENT / row["annotation_path"], ann_dst)
        if digest(img_dst) != row["image_sha256"] or digest(ann_dst) != row["annotation_sha256"]:
            raise ValueError(f"Parent image/annotation bytes changed for {sid}")
        new_row = dict(row)
        annotation = json.loads(ann_dst.read_text(encoding="utf-8"))
        existing_stats.update(line_stats(annotation, sid))
        if row["usage"] == "train":
            old_train.append(new_row)
            old_train_files.append({"sample_id": sid, "image_sha256": row["image_sha256"],
                                    "annotation_sha256": row["annotation_sha256"]})
        else:
            old_val.append(new_row)
            old_val_files.append({"sample_id": sid, "image_sha256": row["image_sha256"],
                                  "annotation_sha256": row["annotation_sha256"]})
    if len(old_train) != 24 or len(old_val) != 6:
        raise ValueError("Parent train/val split differs from 24/6")

    new_rows, new_stats, per_sample, per_sample_origin = [], Counter(), {}, {}
    for sid in selected:
        p = plan_by_sid[sid]
        task = export_by_sid[sid]
        image_src = PARENT / pool_rows[sid]["image_path"]
        image_dst = TARGET / f"images/{sid}.png"
        shutil.copyfile(image_src, image_dst)
        image_sha = digest(image_dst)
        if image_sha != pool_rows[sid]["image_sha256"]:
            raise ValueError(f"FB1 image bytes differ from ds-r0-v1 pool for {sid}")
        with Image.open(image_dst) as im:
            width, height = im.size
        if (width, height) != (p["width"], p["height"]):
            raise ValueError(f"Image size differs from final plan for {sid}")
        lines = reviewed_lines(task, width, height)
        if normalized(lines) != normalized(p["lines"]):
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
            out_lines.append({"line_id": line["line_id"], "bbox": line["bbox"],
                              "text": line["text"], "legible": line["legible"]})
        if len({l["line_id"] for l in out_lines}) != len(out_lines):
            raise ValueError(f"Duplicate line_id in {sid}")
        if len({tuple(l["bbox"]) for l in out_lines}) != len(out_lines):
            raise ValueError(f"Duplicate bbox in {sid}")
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
        st = line_stats(annotation, sid)
        expected_st = {k: p["stats"][k] for k in ("boxes", "legible", "unreadable")}
        if st != expected_st:
            raise ValueError(f"Per-sample stats differ from final plan for {sid}: {st} vs {expected_st}")
        per_sample[sid] = st
        per_sample_origin[sid] = p["origin"]
        new_stats.update(st)

    kept_pool = []
    for row in parent_rows:
        if row["usage"] != "pool" or row["sample_id"] in set(selected):
            continue
        if "annotation_path" in row or "annotation_sha256" in row:
            raise ValueError(f"Kept pool row has truth fields: {row['sample_id']}")
        img_dst = TARGET / row["image_path"]
        shutil.copyfile(PARENT / row["image_path"], img_dst)
        if digest(img_dst) != row["image_sha256"]:
            raise ValueError(f"Pool image bytes changed for {row['sample_id']}")
        kept_pool.append(dict(row))

    rows = old_train + new_rows + old_val + kept_pool
    counts = Counter(r["usage"] for r in rows)
    if counts != Counter({"train": 44, "val": 6, "pool": 100}) or len(rows) != 150:
        raise ValueError(f"Wrong FB1 usage counts: {counts} / {len(rows)}")
    if len({r["sample_id"] for r in rows}) != 150:
        raise ValueError("Duplicate sample_id in FB1 snapshot")
    if len(list((TARGET / "annotations").glob("*.json"))) != 50:
        raise ValueError("Expected 50 annotation files")
    if len(list((TARGET / "images").glob("*.png"))) != 150:
        raise ValueError("Expected 150 images")
    if new_stats != Counter({"boxes": 305, "legible": 305, "unreadable": 0}):
        raise ValueError(f"Unexpected new FB1 stats: {new_stats}")
    if len(kept_pool) != 100:
        raise ValueError("Expected 100 remaining pool samples with no truth")
    for r in kept_pool:
        if "annotation_path" in r or "annotation_sha256" in r:
            raise ValueError("Kept pool row must have no truth")

    snapshot = {
        "schema_version": parent_snapshot["schema_version"],
        "dataset_version": "ds-fb1-v1",
        "parent_version": "ds-r0-v1",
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

    created_at = datetime.now(timezone.utc).isoformat()
    hc = summary["human_confirmation"]
    origin_stats = summary["origin_stats"]
    total_stats = {
        "boxes": existing_stats["boxes"] + new_stats["boxes"],
        "legible": existing_stats["legible"] + new_stats["legible"],
        "unreadable": existing_stats["unreadable"] + new_stats["unreadable"],
    }
    delivery = {
        "kind": "A_fb1_delivery_summary_v1",
        "dataset_version": "ds-fb1-v1",
        "parent_version": "ds-r0-v1",
        "parent_chain_note": "独立 FB1 快照，直接父版本 ds-r0-v1；不是 ds-rd1-v1 / ds-rd2-v1 的后继，不继承 RD1/RD2 的其他标签。",
        "created_at": created_at,
        "source_revision": snapshot["source_revision"],
        "label_schema_version": snapshot["label_schema_version"],
        "locked_test_sha256": snapshot["locked_test_sha256"],
        "counts": {"train": 44, "val": 6, "pool": 100},
        "initial_24_train_and_6_val_bytes_unchanged": True,
        "existing_30_annotations_unchanged": True,
        "remaining_pool_100_unchanged_no_truth": True,
        "no_test_content_added": True,
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": summary["visual_text_accuracy_note"],
        "fb1_new_20": {
            "sample_ids": selected,
            "origin_counts": {"new": 12, "reused": 8},
            "origin_stats": origin_stats,
            "boxes": 305, "legible": 305, "unreadable": 0,
            "new_boxes_added_by_A": 6,
            "deleted_draft_noise_boxes": 32,
            "reused_boxes": 121,
            "text_edited_boxes": 7,
            "reliable_total_amounts": 20, "amount_null": 0,
            "per_sample_lines": per_sample,
            "per_sample_origin": per_sample_origin,
            "amounts": {sid: amount_rows[sid]["visual_total_amount"] for sid in selected},
            "reused_prior_snapshots": REUSED_PRIOR_SNAPSHOT,
            "prelabel_model": "PaddleOCR 3.2.0 cached pretrained PP-OCRv5_server_det + en_PP-OCRv5_mobile_rec (CPU, English); 仅作草稿，不是 R0/RD1/RD2 模型推理，也不代表已认证全量文字准确率。",
        },
        "actual_review_scope": {
            "text_confirm_rows": hc["text_rows"],
            "text_confirm_new_uncertain_rows": 78,
            "text_confirm_reused_feedback_rows": 2,
            "text_decisions": hc["text_decisions"],
            "text_edited_rows": hc["text_edited_rows"],
            "text_edit_detail": hc["text_edited_detail"],
            "image_check_rows": hc["image_check_rows"],
            "image_check_new": 12, "image_check_reused": 8,
            "image_passed": hc["image_passed"],
            "image_needs_fix": hc["image_needs_fix"],
            "deleted_noise_boxes": hc["image_deleted_boxes_total"],
            "image_note_deleted_boxes": hc["image_note_deleted_boxes_total"],
            "text_confirm_only_deleted_boxes": hc["text_confirm_only_deleted_boxes_total"],
            "added_missing_boxes": hc["additions"],
            "missing_hints_not_added": hc["missing_hints_not_added"],
            "amount_rows_confirmed": 20,
            "amount_reliable": 20, "amount_null": 0,
            "amount_reviewer": summary["amount_review"]["reviewer"],
            "amount_reviewed_at": None,
            "amount_value_changes_vs_ai_candidate": summary["amount_review"]["value_changes_vs_ai_candidate"],
            "auto_ocr_lines_kept_after_image_check": 132,
            "reused_prior_boxes_kept": 121,
            "note": "A 逐条确认全部 78 条新图 OCR 不确定行 + 2 条复用反馈行（48 确认可读 / 32 删除框），对 20 张整图叠加图逐张检查并确认 6 个漏框，对照总额区裁图独立确认 20/20 总额（无 null，0182 取 18,000）；高置信自动行与复用既有行按整图级检查保留，未逐字重新转写。",
        },
        "existing_30_annotation_stats": dict(existing_stats),
        "total_annotation_stats": total_stats,
        "timing": {
            "actual_manual_seconds": None,
            "timing_log_csv": "data/handoffs/a_fb1_timing_log_v1.csv",
            "timing_log_sha256": digest(TIMING_LOG),
            "timing_log_rows": 20,
            "timing_log_filled": False,
            "note": "A 在本地 HTML 确认页批量填写 3 份表，未逐图记录真实起止/暂停时间；前瞻计时模板 20 条保持空白、未知留空、不估算、不倒填。C 的 20 条服务器提交跨 0.631353 秒是系统提交时间，不是人工耗时。",
        },
        "task_mapping": plan["task_mapping"],
        "provenance": {
            "fb1_selection_json_sha256": digest(SELECTION_GPU),
            "selection_protocol_sha256": selection.get("protocol_sha256"),
            "selection_feedback_sha256": selection.get("feedback_sha256"),
            "bundle_sha256_from_protocol": EXPECTED_BUNDLE_SHA256,
            "review_export_sha256": digest(EXPORT),
            "review_export_summary_sha256": digest(SUMMARY),
            "human_confirmation_evidence_sha256": digest(CONFIRM_EV),
            "task_mapping_csv_sha256": digest(TASK_MAPPING_CSV),
            "final_plan_sha256": digest(PLAN),
            "text_confirm_filled_sha256": plan["raw_filled_csvs"]["text"]["sha256"],
            "image_check_filled_sha256": plan["raw_filled_csvs"]["image"]["sha256"],
            "amount_confirm_filled_sha256": plan["raw_filled_csvs"]["amount"]["sha256"],
            "amount_audit_csv_sha256": digest(AMT_CSV),
            "amount_apply_audit_sha256": digest(AMT_JSON),
            "local_parent_base": "data/snapshots/ds-r0-v1（24 train / 6 val / 120 pool；初始 24 图与标注、6 固定验证原字节保留；120 pool 中选入 FB1 20 图后余 100 pool 无真值）",
        },
        "artifacts": {
            "snapshot_json_sha256": digest(TARGET / "snapshot.json"),
            "samples_jsonl_sha256": digest(TARGET / "samples.jsonl"),
            "zip_path": "data/snapshots/ds-fb1-v1.zip",
            "zip_sha256": digest(ZIP),
            "zip_bytes": ZIP.stat().st_size,
            "file_count": len([p for p in TARGET.rglob("*") if p.is_file()]),
        },
    }
    DELIVERY.write_text(json.dumps(delivery, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_audit = {
        "built_at": created_at, "dataset_version": "ds-fb1-v1",
        "parent_version": "ds-r0-v1", "target": str(TARGET), "zip": str(ZIP),
        "counts": dict(counts), "new_stats": dict(new_stats),
        "origin_stats": origin_stats,
        "existing_30_annotation_stats": dict(existing_stats),
        "total_annotation_stats": total_stats,
        "per_sample_lines": per_sample,
        "per_sample_origin": per_sample_origin,
        "amounts": {sid: amount_rows[sid]["visual_total_amount"] for sid in selected},
        "old_24_train_files": old_train_files,
        "old_6_val_files": old_val_files,
        "kept_pool_100_ids": [r["sample_id"] for r in kept_pool],
        "new_20_rows": new_rows,
        "source_revision": snapshot["source_revision"],
        "locked_test_sha256": snapshot["locked_test_sha256"],
        "provenance": delivery["provenance"],
        "zip_sha256": delivery["artifacts"]["zip_sha256"], "zip_bytes": ZIP.stat().st_size,
    }
    BUILD_AUDIT.write_text(json.dumps(build_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "zip": str(ZIP), "zip_sha256": delivery["artifacts"]["zip_sha256"],
        "zip_bytes": ZIP.stat().st_size,
        "samples_sha256": delivery["artifacts"]["samples_jsonl_sha256"],
        "snapshot_json_sha256": delivery["artifacts"]["snapshot_json_sha256"],
        "counts": dict(counts), "new_stats": dict(new_stats),
        "origin_stats": origin_stats,
        "existing_stats": dict(existing_stats), "total_stats": total_stats,
        "delivery": str(DELIVERY),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
