"""Build and self-check the independent RD1 snapshot ds-rd1-v1.

44 train (original 24 + 20 frozen RD1) / 6 val / 100 pool (no truth),
parent_version=ds-r0-v1, identical source revision and locked-test digest,
original images/annotations kept byte-for-byte.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import zipfile
from collections import OrderedDict, Counter

from PIL import Image

from build_a_r0_v1 import reviewed_lines
from local_label_studio import ROOT

R0 = ROOT / "data/snapshots/ds-r0-v1"
R0_ZIP = ROOT / "data/snapshots/ds-r0-v1.zip"
TARGET = ROOT / "data/snapshots/ds-rd1-v1"
ZIP = ROOT / "data/snapshots/ds-rd1-v1.zip"
PLAN = ROOT / "data/handoffs/a_rd1_review_plan.json"
SELECTION = ROOT / "docs/data/RD1_selection.json"
SELECTION_SHA = "a61c288f11c275f34f23e75b1a257f54fb2e61d13e08eeeb5ea0a71435aa4030"
EXPORT_V2 = ROOT / "data/handoffs/a_rd1_review_export_final_v2.json"
AMOUNT_CSV = ROOT / "data/audits/a_rd1_amount_review_v1.csv"
AMOUNT_AUDIT = ROOT / "data/audits/a_rd1_amount_apply_v1.json"
TEXT_AUDIT = ROOT / "data/audits/a_rd1_text_confirm_applied_v1.json"
SUMMARY_V2 = ROOT / "docs/evidence/A_rd1_review_export_summary_v2.json"
DELIVERY = ROOT / "docs/evidence/A_rd1_delivery_summary_v1.json"
AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")


def digest(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if TARGET.exists() or ZIP.exists() or DELIVERY.exists():
        raise FileExistsError("Refusing to overwrite existing RD1 snapshot/release")
    selection_bytes = SELECTION.read_bytes()
    if hashlib.sha256(selection_bytes).hexdigest() != SELECTION_SHA:
        raise ValueError("RD1_selection.json bytes differ from B's frozen selection hash")
    selection = json.loads(selection_bytes)
    selected = list(selection["selected_ids"])
    plan = json.loads(PLAN.read_text(encoding="utf-8"))["tasks"]
    if [p["sample_id"] for p in plan] != selected or len(selected) != 20:
        raise ValueError("Review plan order differs from frozen RD1 selection order")
    r0_snapshot = json.loads((R0 / "snapshot.json").read_text(encoding="utf-8"))
    r0_rows = [json.loads(line) for line in (R0 / "samples.jsonl").read_text(encoding="utf-8").splitlines() if line]
    r0_by_id = {row["sample_id"]: row for row in r0_rows}
    if len(r0_rows) != 150 or len(r0_by_id) != 150:
        raise ValueError("Unexpected ds-r0-v1 sample count")
    pool_ids = [row["sample_id"] for row in r0_rows if row["usage"] == "pool"]
    if set(selected) - set(pool_ids):
        raise ValueError("RD1 selection contains non-pool samples")

    tasks = {t["data"]["sample_id"]: t for t in json.loads(EXPORT_V2.read_text(encoding="utf-8"))}
    amounts = {r["sample_id"]: r for r in csv.DictReader(AMOUNT_CSV.open(encoding="utf-8-sig"))}
    if list(amounts) != selected:
        raise ValueError("Amount audit rows differ from RD1 selection")
    if not all(AMOUNT_RE.match(amounts[s]["visual_total_amount"]) and amounts[s]["reviewer"]
               and amounts[s]["reviewed_at"] for s in selected):
        raise ValueError("Amount audit incomplete")

    (TARGET / "images").mkdir(parents=True)
    (TARGET / "annotations").mkdir(parents=True)
    new_stats = {"boxes": 0, "legible": 0, "unreadable": 0}
    per_sample = {}
    new_rows = []
    for sid in selected:
        r0_row = r0_by_id[sid]
        image_src = R0 / "images" / f"{sid}.png"
        image_dst = TARGET / "images" / f"{sid}.png"
        shutil.copyfile(image_src, image_dst)
        image_sha = digest(image_dst)
        if image_sha != r0_row["image_sha256"]:
            raise ValueError(f"Image bytes differ from ds-r0-v1 for {sid}")
        width, height = Image.open(image_dst).size
        lines = reviewed_lines(tasks[sid], width, height)
        out_lines = [{"line_id": l["line_id"], "bbox": l["bbox"], "text": l["text"],
                      "legible": l["legible"]} for l in lines]
        legible = sum(1 for l in out_lines if l["legible"])
        unreadable = len(out_lines) - legible
        if len({l["line_id"] for l in out_lines}) != len(out_lines):
            raise ValueError(f"Duplicate line_id in {sid}")
        if len({tuple(l["bbox"]) for l in out_lines}) != len(out_lines):
            raise ValueError(f"Duplicate bbox in {sid}")
        for line in out_lines:
            x1, y1, x2, y2 = line["bbox"]
            if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                raise ValueError(f"Out-of-bounds bbox in {sid}")
            if line["legible"] and not line["text"].strip():
                raise ValueError(f"Readable line without text in {sid}")
            if not line["legible"] and line["text"] != "":
                raise ValueError(f"Unreadable line with text in {sid}")
        annotation = {"lines": out_lines, "total_amount": amounts[sid]["visual_total_amount"]}
        annotation_path = TARGET / "annotations" / f"{sid}.json"
        annotation_path.write_text(json.dumps(annotation, ensure_ascii=False, indent=2) + "\n",
                                   encoding="utf-8")
        new_rows.append({
            "sample_id": sid, "source": r0_row["source"],
            "original_split": r0_row["original_split"], "group_id": r0_row["group_id"],
            "usage": "train", "image_path": f"images/{sid}.png", "image_sha256": image_sha,
            "annotation_path": f"annotations/{sid}.json", "annotation_sha256": digest(annotation_path),
        })
        per_sample[sid] = {"boxes": len(out_lines), "legible": legible, "unreadable": unreadable}
        new_stats["boxes"] += len(out_lines)
        new_stats["legible"] += legible
        new_stats["unreadable"] += unreadable

    rows = []
    old_counts = Counter()
    r0_train = [r for r in r0_rows if r["usage"] == "train"]
    r0_val = [r for r in r0_rows if r["usage"] == "val"]
    for r in r0_train + r0_val:
        shutil.copyfile(R0 / r["image_path"], TARGET / r["image_path"])
        shutil.copyfile(R0 / r["annotation_path"], TARGET / r["annotation_path"])
        if digest(TARGET / r["image_path"]) != r["image_sha256"] or digest(TARGET / r["annotation_path"]) != r["annotation_sha256"]:
            raise ValueError(f"Original bytes changed for {r['sample_id']}")
        annotation = json.loads((TARGET / r["annotation_path"]).read_text(encoding="utf-8"))
        old_counts["boxes"] += len(annotation["lines"])
        old_counts["legible"] += sum(1 for l in annotation["lines"] if l["legible"])
        old_counts["unreadable"] += sum(1 for l in annotation["lines"] if not l["legible"])
        rows.append(dict(r))
    rows = [r for r in rows if r["usage"] == "train"] + new_rows + [r for r in rows if r["usage"] == "val"]
    kept_pool = [r for r in r0_rows if r["usage"] == "pool" and r["sample_id"] not in set(selected)]
    for r in kept_pool:
        if "annotation_path" in r or "annotation_sha256" in r:
            raise ValueError(f"Pool row has truth fields: {r['sample_id']}")
        shutil.copyfile(R0 / r["image_path"], TARGET / r["image_path"])
        if digest(TARGET / r["image_path"]) != r["image_sha256"]:
            raise ValueError(f"Pool image bytes changed for {r['sample_id']}")
        rows.append(dict(r))

    counts = Counter(r["usage"] for r in rows)
    if counts != Counter({"train": 44, "val": 6, "pool": 100}) or len(rows) != 150:
        raise ValueError(f"Wrong RD1 usage counts: {counts}")
    if len({r["sample_id"] for r in rows}) != 150:
        raise ValueError("Duplicate sample_id")
    if len(list((TARGET / "annotations").glob("*.json"))) != 50:
        raise ValueError("Expected exactly 50 annotation files")
    if len(list((TARGET / "images").glob("*.png"))) != 150:
        raise ValueError("Expected exactly 150 images")

    snapshot = {
        "schema_version": "receipt-dataset-v1",
        "dataset_version": "ds-rd1-v1",
        "parent_version": "ds-r0-v1",
        "source_revision": r0_snapshot["source_revision"],
        "label_schema_version": r0_snapshot["label_schema_version"],
        "locked_test_sha256": r0_snapshot["locked_test_sha256"],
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

    summary_v2 = json.loads(SUMMARY_V2.read_text(encoding="utf-8"))
    summary_v2["text_review"]["audit_sha256"] = digest(TEXT_AUDIT)
    summary_v2["text_review"]["followup_correction"] = "0147 的 Gula Merah 单位经高分辨率裁片复核改为 100g（见 applied audit）"
    SUMMARY_V2.write_text(json.dumps(summary_v2, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    delivery = {
        "dataset_version": "ds-rd1-v1",
        "parent_version": "ds-r0-v1",
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "source_revision": snapshot["source_revision"],
        "locked_test_sha256": snapshot["locked_test_sha256"],
        "counts": {"train": 44, "val": 6, "pool": 100},
        "original_30_unchanged": True,
        "visual_text_accuracy_certified": False,
        "visual_text_accuracy_note": "仅 48 条标记行经 A 对照原图逐条确认修正，其余 326 条高置信可读行未逐字人工复读；不宣称全量视觉文字准确率已认证。",
        "rd1_new_20": {"sample_ids": selected, **new_stats, "reliable_total_amounts": 20,
                       "amount_null": 0, "per_sample_lines": per_sample},
        "original_30_annotation_stats": dict(old_counts),
        "timing": {
            "actual_manual_seconds": None,
            "note": "未用秒表记录真实人工耗时；Label Studio 项目 7 lead_time 合计 "
                    f"{summary_v2.get('sum_label_studio_lead_time_seconds')} 秒为首轮提交时的页面停留时间"
                    "（含查看/闲置，且早于复核修正），不作实测耗时。不估算不倒填。",
        },
        "provenance": {
            "rd1_selection_json_sha256": SELECTION_SHA,
            "rd1_selection_protocol_sha256": selection["protocol_sha256"],
            "review_export_v2_sha256": digest(EXPORT_V2),
            "review_summary_v2_sha256": digest(SUMMARY_V2),
            "text_confirm_applied_audit_sha256": digest(TEXT_AUDIT),
            "amount_audit_csv_sha256": digest(AMOUNT_CSV),
            "amount_apply_audit_sha256": digest(AMOUNT_AUDIT),
        },
        "artifacts": {
            "snapshot_json_sha256": digest(TARGET / "snapshot.json"),
            "samples_jsonl_sha256": digest(TARGET / "samples.jsonl"),
            "zip_path": "data/snapshots/ds-rd1-v1.zip",
            "zip_sha256": digest(ZIP),
            "zip_bytes": ZIP.stat().st_size,
        },
    }
    DELIVERY.write_text(json.dumps(delivery, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"zip": str(ZIP), "zip_sha256": delivery["artifacts"]["zip_sha256"],
                      "zip_bytes": ZIP.stat().st_size, "samples_sha256": delivery["artifacts"]["samples_jsonl_sha256"],
                      "new_stats": new_stats, "old_counts": dict(old_counts),
                      "counts": dict(counts), "delivery": str(DELIVERY)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
