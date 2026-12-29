"""Build and self-check RD2 snapshot ds-rd2-v1.

Parent is ds-rd1-v1-dotfix1. Local base is ds-rd1-v1 plus the B-confirmed raw
byte revision of cord_train_0650 line 7af1e20597e3 (U+00B7 -> ASCII '.'),
whose annotation SHA256 must equal B's 910bf2e2...28ce.
Counts: 64 train (44 existing + 20 new RD2) / 6 val / 80 pool (no truth).
"""

from __future__ import annotations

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

PARENT = ROOT / "data/snapshots/ds-rd1-v1"
TARGET = ROOT / "data/snapshots/ds-rd2-v1"
ZIP = ROOT / "data/snapshots/ds-rd2-v1.zip"
PLAN = ROOT / "data/handoffs/a_rd2_final_plan.json"
EXPORT = ROOT / "data/handoffs/a_rd2_review_export_final_v1.json"
SUMMARY = ROOT / "docs/evidence/A_rd2_review_export_summary_v1.json"
CONFIRM_EV = ROOT / "docs/evidence/A_rd2_human_confirmation_v1.json"
AMT_CSV = ROOT / "data/audits/a_rd2_amount_review_v1.csv"
AMT_JSON = ROOT / "data/audits/a_rd2_amount_apply_v1.json"
SELECTION_GPU = ROOT / "docs/data/RD2_selection_gpu_runtime.json"
SELECTION_OLD = ROOT / "docs/data/RD2_selection.json"
DELIVERY = ROOT / "docs/evidence/A_rd2_delivery_summary_v1.json"
BUILD_AUDIT = ROOT / "data/audits/a_rd2_build_v1.json"
DOTFIX_LINE = "7af1e20597e3"
DOTFIX_SHA = "910bf2e272f8042a6dee4bbc4c9e93ff53c23f683987e6be41e05b0a19ac28ce"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")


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
            raise FileExistsError(f"Refusing to overwrite existing RD2 artifact: {path}")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    if plan.get("parent_intended") != "ds-rd1-v1-dotfix1":
        raise ValueError("Unexpected final plan parent")
    selected = [s["sample_id"] for s in plan["samples"]]
    plan_by_sid = {s["sample_id"]: s for s in plan["samples"]}
    if len(selected) != 20 or len(plan_by_sid) != 20:
        raise ValueError("Final plan must contain 20 samples")
    selection_gpu_bytes = SELECTION_GPU.read_bytes()
    selection_gpu = json.loads(selection_gpu_bytes)
    if (digest(SELECTION_GPU) != plan["selection_sha256_gpu_runtime"]
            or selection_gpu["selected_ids"] != selected):
        raise ValueError("GPU runtime RD2 selection differs from final plan")
    if not SELECTION_OLD.exists():
        raise FileNotFoundError(SELECTION_OLD)
    selection_old = json.loads(SELECTION_OLD.read_text(encoding="utf-8"))
    if selection_old["selected_ids"] != selected:
        raise ValueError("Old-protocol RD2 selection IDs differ")
    if digest(EXPORT) != plan["export_sha256"]:
        raise ValueError("Export bytes differ from final plan hash")
    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    if summary["export_sha256"] != plan["export_sha256"] or not summary["amount_review_complete"]:
        raise ValueError("Review summary mismatch")
    if summary["counts"] != {"images": 20, "boxes": 306, "legible": 306, "unreadable": 0}:
        raise ValueError(f"Unexpected RD2 counts: {summary['counts']}")
    export_tasks = json.loads(EXPORT.read_text(encoding="utf-8"))
    if not isinstance(export_tasks, list) or len(export_tasks) != 20:
        raise ValueError("Export must contain 20 tasks")
    export_by_sid = {t["data"]["sample_id"]: t for t in export_tasks}
    if len(export_by_sid) != 20 or set(export_by_sid) != set(selected):
        raise ValueError("Export sample identities differ from selection")

    amount_rows = {}
    import csv
    with AMT_CSV.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            amount_rows[row["sample_id"]] = row
    if list(amount_rows) != selected or len(amount_rows) != 20:
        raise ValueError("Amount audit CSV must match selection order")
    for sid in selected:
        row = amount_rows[sid]
        if not row["reviewer"].strip() or not row["reviewed_at"].strip():
            raise ValueError(f"Incomplete amount audit for {sid}")
        if row["visual_total_amount"] != plan_by_sid[sid]["total_amount"]:
            raise ValueError(f"Amount differs from final plan for {sid}")
        if not AMOUNT_RE.match(row["visual_total_amount"]):
            raise ValueError(f"Invalid/unknown amount for {sid}: {row['visual_total_amount']!r}")

    parent_snapshot = json.loads((PARENT / "snapshot.json").read_text(encoding="utf-8"))
    parent_rows = read_jsonl(PARENT / "samples.jsonl")
    parent_by_sid = {r["sample_id"]: r for r in parent_rows}
    if len(parent_rows) != 150 or len(parent_by_sid) != 150:
        raise ValueError("Unexpected ds-rd1-v1 row count")
    parent_counts = Counter(r["usage"] for r in parent_rows)
    if parent_counts != Counter({"train": 44, "val": 6, "pool": 100}):
        raise ValueError(f"Unexpected parent counts: {parent_counts}")
    pool_rows = {r["sample_id"]: r for r in parent_rows if r["usage"] == "pool"}
    if set(selected) - set(pool_rows):
        raise ValueError("RD2 selection contains non-pool samples")
    for sid in selected:
        if "annotation_path" in pool_rows[sid] or "annotation_sha256" in pool_rows[sid]:
            raise ValueError(f"Pool row has truth fields: {sid}")

    # Validate B's confirmed 0650 dotfix byte revision before building.
    p650 = PARENT / "annotations/cord_train_0650.json"
    p650_bytes = p650.read_bytes()
    p650_doc = json.loads(p650_bytes.decode("utf-8"))
    if parent_by_sid["cord_train_0650"]["annotation_sha256"] != hashlib.sha256(p650_bytes).hexdigest():
        raise ValueError("Parent 0650 annotation hash mismatch")
    target650 = [l for l in p650_doc["lines"] if l["line_id"] == DOTFIX_LINE]
    if len(target650) != 1 or target650[0]["text"] != "\u00b7100,000":
        raise ValueError("Unexpected parent 0650 target line")
    if p650_bytes.count("\u00b7".encode("utf-8")) != 1:
        raise ValueError("Expected exactly one U+00B7 byte sequence in 0650 annotation")
    fixed650_bytes = p650_bytes.replace("\u00b7".encode("utf-8"), b".")
    if hashlib.sha256(fixed650_bytes).hexdigest() != DOTFIX_SHA:
        raise ValueError("0650 dotfix SHA does not match B-confirmed 910bf2e2...28ce")
    fixed650_doc = json.loads(fixed650_bytes.decode("utf-8"))
    changed = [l["line_id"] for l, o in zip(fixed650_doc["lines"], p650_doc["lines"]) if l != o]
    if changed != [DOTFIX_LINE] or [l for l in fixed650_doc["lines"] if l["line_id"] == DOTFIX_LINE][0]["text"] != ".100,000":
        raise ValueError("0650 revision changed more than the single dot character")

    (TARGET / "images").mkdir(parents=True)
    (TARGET / "annotations").mkdir(parents=True)
    old_train, old_val, existing_stats = [], [], Counter()
    old_train_images, old_val_files = [], []
    for row in parent_rows:
        if row["usage"] not in {"train", "val"}:
            continue
        sid = row["sample_id"]
        img_dst = TARGET / row["image_path"]
        shutil.copyfile(PARENT / row["image_path"], img_dst)
        if digest(img_dst) != row["image_sha256"]:
            raise ValueError(f"Parent image bytes changed for {sid}")
        if sid == "cord_train_0650":
            ann_dst = TARGET / row["annotation_path"]
            ann_dst.write_bytes(fixed650_bytes)
            new_row = dict(row)
            new_row["annotation_sha256"] = DOTFIX_SHA
            ann_sha = DOTFIX_SHA
        else:
            ann_dst = TARGET / row["annotation_path"]
            shutil.copyfile(PARENT / row["annotation_path"], ann_dst)
            if digest(ann_dst) != row["annotation_sha256"]:
                raise ValueError(f"Parent annotation bytes changed for {sid}")
            new_row = dict(row)
            ann_sha = row["annotation_sha256"]
        if digest(ann_dst) != ann_sha:
            raise ValueError(f"Target annotation hash mismatch for {sid}")
        annotation = json.loads(ann_dst.read_text(encoding="utf-8"))
        existing_stats.update(line_stats(annotation, sid))
        if row["usage"] == "train":
            old_train.append(new_row)
            old_train_images.append((sid, row["image_sha256"], row["annotation_sha256"]))
        else:
            old_val.append(new_row)
            old_val_files.append((sid, row["image_sha256"], ann_sha))

    new_rows, new_stats, per_sample = [], Counter(), {}
    for sid in selected:
        task = export_by_sid[sid]
        if task["id"] != plan_by_sid[sid]["task_id"]:
            raise ValueError(f"Task ID mismatch for {sid}")
        image_src = PARENT / pool_rows[sid]["image_path"]
        image_dst = TARGET / f"images/{sid}.png"
        shutil.copyfile(image_src, image_dst)
        image_sha = digest(image_dst)
        if image_sha != pool_rows[sid]["image_sha256"]:
            raise ValueError(f"Image bytes differ from ds-rd1-v1 pool for {sid}")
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
        raise ValueError(f"Wrong RD2 usage counts: {counts} / {len(rows)}")
    if len({r["sample_id"] for r in rows}) != 150:
        raise ValueError("Duplicate sample_id in RD2")
    if len(list((TARGET / "annotations").glob("*.json"))) != 70:
        raise ValueError("Expected 70 annotation files")
    if len(list((TARGET / "images").glob("*.png"))) != 150:
        raise ValueError("Expected 150 images")
    if new_stats != Counter({"boxes": 306, "legible": 306, "unreadable": 0}):
        raise ValueError(f"Unexpected new RD2 stats: {new_stats}")

    snapshot = {
        "schema_version": parent_snapshot["schema_version"],
        "dataset_version": "ds-rd2-v1",
        "parent_version": "ds-rd1-v1-dotfix1",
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
    delivery = {
        "dataset_version": "ds-rd2-v1",
        "parent_version": "ds-rd1-v1-dotfix1",
        "created_at": created_at,
        "source_revision": snapshot["source_revision"],
        "locked_test_sha256": snapshot["locked_test_sha256"],
        "counts": {"train": 64, "val": 6, "pool": 80},
        "existing_44_train_images_unchanged": True,
        "fixed_val_unchanged": True,
        "existing_annotations_unchanged_except_0650_dotfix": True,
        "parent_0650_ascii_dot_revision": {
            "sample_id": "cord_train_0650", "line_id": DOTFIX_LINE,
            "old_text": "\u00b7100,000", "new_text": ".100,000",
            "revised_annotation_sha256": DOTFIX_SHA,
            "note": "本地父快照 ds-rd1-v1 + 与 B 的 ds-rd1-v1-dotfix1 相同的单字节修订；原中点已清除，修订后标注 SHA 与 B 回执一致。",
        },
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "PaddleOCR 预训练模型生成草稿；A 对 146 条不确定行逐条确认、20 张整图叠加检查删多余框/补漏框，并确认补 0183 15,000 与 3 处明显 OCR 笔误修正；高置信自动行未逐字人工复读，不宣称全量视觉文字准确率已认证。",
        "rd2_new_20": {
            "sample_ids": selected, "boxes": 306, "legible": 306, "unreadable": 0,
            "reliable_total_amounts": 20, "amount_null": 0, "per_sample_lines": per_sample,
            "prelabel_model": "PaddleOCR 3.2.0 cached pretrained PP-OCRv5_server_det + en_PP-OCRv5_mobile_rec (CPU, English); 不是 R0/RD1 模型推理",
        },
        "existing_50_annotation_stats": dict(existing_stats),
        "total_annotation_stats": {
            "boxes": existing_stats["boxes"] + new_stats["boxes"],
            "legible": existing_stats["legible"] + new_stats["legible"],
            "unreadable": existing_stats["unreadable"] + new_stats["unreadable"],
        },
        "timing": {
            "actual_manual_seconds": None,
            "note": "A 使用本地 HTML 确认页批量填写 3 份确认表；未逐图记录真实起止/暂停时间，前瞻计时模板 data/handoffs/a_rd2_timing_log_v1.csv 保持空白，不用 lead_time 或估算倒填。",
        },
        "provenance": {
            "rd2_selection_gpu_runtime_json_sha256": digest(SELECTION_GPU),
            "rd2_selection_gpu_runtime_protocol_sha256": selection_gpu.get("protocol_sha256"),
            "rd2_selection_old_json_sha256": digest(SELECTION_OLD),
            "rd2_selection_old_protocol_sha256": selection_old.get("protocol_sha256"),
            "review_export_sha256": digest(EXPORT),
            "review_export_summary_sha256": digest(SUMMARY),
            "human_confirmation_evidence_sha256": digest(CONFIRM_EV),
            "text_confirm_filled_sha256": plan["raw_filled_csvs"]["text"]["sha256"],
            "image_check_filled_sha256": plan["raw_filled_csvs"]["image"]["sha256"],
            "amount_confirm_filled_sha256": plan["raw_filled_csvs"]["amount"]["sha256"],
            "amount_audit_csv_sha256": digest(AMT_CSV),
            "amount_apply_audit_sha256": digest(AMT_JSON),
            "local_parent_base": "data/snapshots/ds-rd1-v1 (未修订字节) + B 回执确认的 0650 单字节修订 = ds-rd1-v1-dotfix1；未把未修订包冒称 dotfix1",
        },
        "artifacts": {
            "snapshot_json_sha256": digest(TARGET / "snapshot.json"),
            "samples_jsonl_sha256": digest(TARGET / "samples.jsonl"),
            "zip_path": "data/snapshots/ds-rd2-v1.zip",
            "zip_sha256": digest(ZIP),
            "zip_bytes": ZIP.stat().st_size,
            "file_count": len([p for p in TARGET.rglob("*") if p.is_file()]),
        },
    }
    DELIVERY.write_text(json.dumps(delivery, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    build_audit = {
        "built_at": created_at, "dataset_version": "ds-rd2-v1",
        "parent_version": "ds-rd1-v1-dotfix1", "target": str(TARGET), "zip": str(ZIP),
        "counts": dict(counts), "new_stats": dict(new_stats),
        "existing_50_annotation_stats": dict(existing_stats),
        "total_annotation_stats": delivery["total_annotation_stats"],
        "per_sample_lines": per_sample, "amounts": {sid: amount_rows[sid]["visual_total_amount"] for sid in selected},
        "old_44_train_images": [{"sample_id": s, "image_sha256": img, "parent_annotation_sha256": ann} for s, img, ann in old_train_images],
        "old_6_val_files": [{"sample_id": s, "image_sha256": img, "annotation_sha256": ann} for s, img, ann in old_val_files],
        "zip_sha256": delivery["artifacts"]["zip_sha256"], "zip_bytes": ZIP.stat().st_size,
    }
    BUILD_AUDIT.write_text(json.dumps(build_audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "zip": str(ZIP), "zip_sha256": delivery["artifacts"]["zip_sha256"],
        "zip_bytes": ZIP.stat().st_size,
        "samples_sha256": delivery["artifacts"]["samples_jsonl_sha256"],
        "counts": dict(counts), "new_stats": dict(new_stats),
        "existing_stats": dict(existing_stats), "total_stats": delivery["total_annotation_stats"],
        "delivery": str(DELIVERY), "0650_sha": DOTFIX_SHA,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
