"""Validate A's filled RD1 amount-confirmation CSV and write the amount audit.

The reviewer (A) chose every row in the local HTML confirmation sheet.  For the
16 high-confidence rows the AI candidate was pre-filled and A confirmed it; for
the 4 disputed rows A supplied/confirmed the final value against the crop.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone

from local_label_studio import ROOT

FILLED = ROOT.parent / "a_rd1_amount_confirm_v1_filled.csv"
CONFIRM = ROOT / "data/audits/a_rd1_amount_confirm_v1.csv"
BLIND = ROOT / "data/audits/a_rd1_amount_review_blind_v1.csv"
AUDIT_CSV = ROOT / "data/audits/a_rd1_amount_review_v1.csv"
AUDIT_JSON = ROOT / "data/audits/a_rd1_amount_apply_v1.json"
SAVED_FILLED = ROOT / "data/audits/a_rd1_amount_confirm_v1_filled.csv"
SUMMARY = ROOT / "docs/evidence/A_rd1_review_export_summary_v2.json"

AMOUNT_RE = re.compile(r"^(0|[1-9][0-9]*)(\.[0-9]{1,2})?$")
DISPUTED_NOTES = {
    "cord_train_0544": "依据行：KARTU KREDIT 196,000.00（Total Amount 196,350.00 经 Pembulatan -350.00）",
    "cord_train_0147": "依据行：FLAZZ 17,000（1 Total 17,001 经 Rounding -1）",
    "cord_train_0555": "依据行：CARD2 90,000（Total 行被反光/笔迹遮挡，明细合计一致）",
    "cord_train_0535": "依据行：TOTAL 14,000（字迹较淡）",
}


def main() -> None:
    for path in (AUDIT_CSV, AUDIT_JSON, SAVED_FILLED):
        if path.exists():
            raise FileExistsError(f"Refusing to overwrite: {path}")
    confirm = list(csv.DictReader(CONFIRM.open(encoding="utf-8-sig")))
    filled = list(csv.DictReader(FILLED.open(encoding="utf-8-sig")))
    blind = {r["sample_id"]: r for r in csv.DictReader(BLIND.open(encoding="utf-8-sig"))}
    if len(filled) != 20 or [r["sample_id"] for r in filled] != [r["sample_id"] for r in confirm]:
        raise ValueError("Filled CSV must have the same 20 samples in the same order")
    rows = []
    reviewer_set, time_set = set(), set()
    for cf, ff, bl in zip(confirm, filled, [blind[r["sample_id"]] for r in filled]):
        sid = cf["sample_id"]
        decision = ff["decision"].strip()
        amount = ff["final_amount"].strip()
        note = ff["review_note"].strip()
        reviewer = ff["reviewer"].strip()
        reviewed_at = ff["reviewed_at"].strip()
        if decision not in {"确认", "不可靠(null)"}:
            raise ValueError(f"Row {sid}: decision not finalised")
        if not reviewer or not reviewed_at:
            raise ValueError(f"Row {sid}: reviewer/reviewed_at missing")
        reviewer_set.add(reviewer)
        time_set.add(reviewed_at)
        if decision == "确认":
            if not AMOUNT_RE.match(amount):
                raise ValueError(f"Row {sid}: bad amount {amount!r}")
            if sid in DISPUTED_NOTES:
                audit_note = DISPUTED_NOTES[sid]
            else:
                if amount != cf["ai_candidate_amount"]:
                    raise ValueError(f"Row {sid}: high-confidence value changed without note: {amount}")
                audit_note = cf["ai_evidence_line"]
        else:
            if note == "":
                raise ValueError(f"Row {sid}: null decision needs reason")
            amount = "null"
            audit_note = note
        rows.append({
            "sample_id": sid, "split": "train_new", "task_url": bl["task_url"],
            "visual_total_amount": amount, "reviewer": reviewer, "reviewed_at": reviewed_at,
            "review_note": audit_note, "_decision": decision,
            "_ai_confidence": cf["ai_confidence"],
            "_ai_candidate": cf["ai_candidate_amount"] or cf["ai_alt_amount"],
        })
    if len(reviewer_set) != 1 or len(time_set) != 1:
        raise ValueError("Reviewer / reviewed_at must be consistent across rows")
    with AUDIT_CSV.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["sample_id", "split", "task_url",
                                                    "visual_total_amount", "reviewer",
                                                    "reviewed_at", "review_note"])
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row[k] for k in writer.fieldnames})
    shutil.copyfile(FILLED, SAVED_FILLED)
    reliable = sum(1 for r in rows if r["visual_total_amount"] != "null")
    audit = {
        "applied_at": datetime.now(timezone.utc).isoformat(),
        "filled_csv_source": str(FILLED),
        "filled_csv_sha256": hashlib.sha256(FILLED.read_bytes()).hexdigest(),
        "audit_csv_sha256": hashlib.sha256(AUDIT_CSV.read_bytes()).hexdigest(),
        "reviewer": rows[0]["reviewer"], "reviewed_at": rows[0]["reviewed_at"],
        "total_rows": len(rows), "reliable_non_null": reliable, "null_rows": len(rows) - reliable,
        "method": "盲表：A 只对照原图/总额区放大裁图在本地 HTML 确认页逐行确认；"
                  "16 行 AI 候选预填后 A 确认，4 行（0544/0147/0555/0535）由 A 判定最终值；"
                  "A 填写复核人与时间，未逐行手写备注——审计 review_note 的依据行取自确认页证据行"
                  "（争议行按 A 选定值对应的实际行改写）。",
        "value_changes_vs_ai_candidate": [
            {"sample_id": r["sample_id"], "ai_candidate": r["_ai_candidate"],
             "final": r["visual_total_amount"]}
            for r in rows if r["_ai_candidate"] != r["visual_total_amount"]
        ],
        "rows": rows,
    }
    AUDIT_JSON.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    summary = json.loads(SUMMARY.read_text(encoding="utf-8"))
    summary["amount_review_complete"] = True
    summary["amount_review"] = {
        "audit_csv": "data/audits/a_rd1_amount_review_v1.csv",
        "audit_csv_sha256": audit["audit_csv_sha256"],
        "rows": len(rows), "reliable_non_null": reliable,
        "reviewer": rows[0]["reviewer"], "reviewed_at": rows[0]["reviewed_at"],
    }
    SUMMARY.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(rows), "reliable_non_null": reliable,
                      "reviewer": rows[0]["reviewer"], "reviewed_at": rows[0]["reviewed_at"],
                      "changed_vs_ai": [r for r in audit["value_changes_vs_ai_candidate"]],
                      "audit_csv_sha256": audit["audit_csv_sha256"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
