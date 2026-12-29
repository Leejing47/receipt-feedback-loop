"""Build the blind RD1 amount-review sheet and complete the 20 visual previews.

Only sample identity, task link and original receipt preview are exposed.  No
CORD ground-truth amount, OCR text, prediction or previous amount candidate is
written to the sheet, so A reviews each total directly from the original image.
"""

from __future__ import annotations

import csv
import json

from PIL import Image

from local_label_studio import ROOT

PLAN = ROOT / "data/handoffs/a_rd1_review_plan.json"
IMAGES = ROOT / "datasets/a_v0/candidate_images_v001/images"
PREVIEWS = ROOT / "data/handoffs/a_rd1_previews"
OUT = ROOT / "data/audits/a_rd1_amount_review_blind_v1.csv"


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite review sheet: {OUT}")
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    tasks = plan["tasks"]
    if plan.get("task_count") != 20 or len(tasks) != 20:
        raise ValueError("Unexpected RD1 task plan")
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    created = []
    for item in tasks:
        sample_id = item["sample_id"]
        target = PREVIEWS / f"{sample_id}.jpg"
        if target.exists():
            continue
        with Image.open(IMAGES / f"{sample_id}.png") as image:
            image.convert("RGB").save(target, quality=92)
        created.append(sample_id)
    missing = [item["sample_id"] for item in tasks if not (PREVIEWS / f"{item['sample_id']}.jpg").exists()]
    if missing:
        raise RuntimeError(f"Missing previews: {missing}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "split", "task_url", "preview",
                         "visual_total_amount", "reviewer", "reviewed_at", "review_note"])
        for item in tasks:
            sample_id = item["sample_id"]
            writer.writerow([
                sample_id, "train_new",
                f"http://127.0.0.1:8080/projects/7/data?task={item['task_id']}",
                f"a_rd1_previews/{sample_id}.jpg", "", "", "", "",
            ])
    print(json.dumps({"rows": len(tasks), "sheet": str(OUT), "previews_created": created,
                      "previews_total": len(tasks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
