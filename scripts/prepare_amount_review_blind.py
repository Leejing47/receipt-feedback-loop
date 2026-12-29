"""Make a blind amount review sheet with direct image-task links."""

from __future__ import annotations

import csv
import json

from local_label_studio import ROOT, local_env, paged


OUT = ROOT / "data" / "audits" / "a_amount_review_blind_v1.csv"
SPLIT = ROOT / "docs" / "data" / "split_v1.json"


def main() -> None:
    if OUT.exists():
        raise FileExistsError(f"Refusing to overwrite review sheet: {OUT}")
    settings = local_env()
    tasks = paged(settings, "/api/tasks/?project=2&page_size=100")
    by_id = {task["data"]["sample_id"]: task["id"] for task in tasks}
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    order = [(sample_id, part) for key, part in (("cold_start_train", "train"),
                                                   ("cold_start_validation", "val"))
             for sample_id in split[key]]
    if len(by_id) != 30 or set(by_id) != {sample_id for sample_id, _ in order}:
        raise RuntimeError("Review project task mapping differs from frozen cold split")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["sample_id", "split", "task_url", "visual_total_amount",
                         "reviewer", "reviewed_at", "review_note"])
        for sample_id, part in order:
            writer.writerow([sample_id, part,
                             f"http://127.0.0.1:{settings['LS_PORT']}/projects/2/data?tab=2&task={by_id[sample_id]}",
                             "", "", "", ""])
    print(json.dumps({"rows": len(order), "sheet": str(OUT)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
