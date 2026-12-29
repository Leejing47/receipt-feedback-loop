"""Derive an isolated, reviewable amount sheet from visual-review notes.

This is a draft. It never reads source CORD total_amount or model outputs and
does not freeze the test set. A can sign off the values before final snapshot.
"""

from __future__ import annotations

import csv
import json
import re

from local_label_studio import ROOT


BASE = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1"
DECISIONS = BASE / "test_ai_review_decisions.json"
BLIND = BASE / "test_amount_review_blind_v1.csv"
OUT = BASE / "test_amount_candidates_ai_v1.csv"

# These receipts have payment, cash or subtotal figures, but no reliable
# printed final payable amount. Keep their amount null in the draft.
NO_FINAL_TOTAL = {
    "cord_test_0009": "No explicit final Total; only subtotal/payment/change.",
    "cord_test_0018": "No separately printed final Total.",
    "cord_test_0039": "Only BAYAR CREDIT CARD; payment must not substitute for Total.",
    "cord_test_0057": "Only CASH and item prices; no printed final Total.",
    "cord_test_0071": "Only Sub Total and payment/change; no final Total.",
    "cord_test_0076": "Only CASH and item prices; no printed final Total.",
}


def normalize_amount(raw: str) -> str:
    raw = raw.strip().rstrip(".,")
    # Some receipts use decimal cents (,00 or .00); all these are zero cents.
    if re.search(r"[,.]00$", raw) and len(re.split(r"[,.]", raw)[-2]) != 1:
        raw = raw[:-3]
    digits = re.sub(r"[,.]", "", raw)
    if not digits.isdigit():
        raise ValueError(f"Unrecognized amount {raw!r}")
    return str(int(digits))


def main() -> None:
    decisions = json.loads(DECISIONS.read_text(encoding="utf-8"))
    with BLIND.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if len(rows) != 100:
        raise ValueError("Fixed test identity changed")
    fields = ["sample_id", "task_url", "visual_total_amount", "review_status",
              "reviewer", "review_note"]
    output = []
    for row in rows:
        sample_id = row["sample_id"]
        decision = decisions.get(sample_id)
        amount = ""
        status = "pending"
        note = ""
        if decision and decision.get("status") == "ai_visual_confirmed":
            if sample_id in NO_FINAL_TOTAL:
                amount = "null"
                note = NO_FINAL_TOTAL[sample_id]
            else:
                matches = re.findall(r"\breads\s+(?:Rp\.?\s*)?([0-9][0-9,.]*)", decision["note"], re.I)
                if len(matches) != 1:
                    raise ValueError(f"Review amount manually: {sample_id}: {decision['note']}")
                amount = normalize_amount(matches[0])
                note = decision["note"]
            status = "ai_visual_candidate"
        output.append({"sample_id": sample_id, "task_url": row["task_url"],
                       "visual_total_amount": amount, "review_status": status,
                       "reviewer": "AI-assisted A review" if decision else "",
                       "review_note": note})
    with OUT.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(output)
    print(json.dumps({"candidate": sum(x["review_status"] == "ai_visual_candidate" for x in output),
                      "null": sum(x["visual_total_amount"] == "null" for x in output),
                      "pending": sum(x["review_status"] == "pending" for x in output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
