"""Copy Label Studio's recorded task duration into A's timing sheet.

Only submitted annotations are read. The tool preserves user-entered timing
values and never treats an idle browser tab as verified active working time.
"""

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone

from local_label_studio import ROOT, api, local_env


SHEET = ROOT / "小票闭环_三人协作包/表格/预标注效率原始表.csv"
PROJECTS = {"manual": 5, "prelabel": 6}


def main() -> None:
    settings = local_env()
    with SHEET.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        rows = list(reader)
    if len(rows) != 12 or {row["mode"] for row in rows} != set(PROJECTS):
        raise ValueError("Unexpected timing sheet design")
    updated = 0
    pending = 0
    for row in rows:
        match = re.search(r"[?&]task=(\d+)", row["notes"])
        if not match:
            raise ValueError(f"Timing task URL missing: {row['sample_id']}")
        task_id = int(match.group(1))
        task = api(settings, "GET", f"/api/tasks/{task_id}/")
        if task.get("project") != PROJECTS[row["mode"]] or task["data"].get("sample_id") != row["sample_id"]:
            raise ValueError(f"Task identity differs from sheet: {task_id}")
        annotations = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
        if not annotations:
            pending += 1
            continue
        if len(annotations) != 1:
            raise ValueError(f"Expected exactly one submitted annotation: {task_id}")
        annotation = annotations[0]
        seconds = annotation.get("lead_time")
        submitted = annotation.get("created_at")
        if not isinstance(seconds, (int, float)) or seconds <= 0 or not submitted:
            raise ValueError(f"Missing Label Studio timing metadata: {task_id}")
        end = datetime.fromisoformat(submitted.replace("Z", "+00:00")).astimezone(timezone.utc)
        if not row["end_time"]:
            row["end_time"] = end.isoformat(timespec="seconds")
        if not row["manual_seconds"]:
            row["manual_seconds"] = f"{seconds:.3f}"
            row["notes"] += "; LS lead_time: page-open-to-submit, check for idle time"
            updated += 1
    if updated:
        with SHEET.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    print(f"timing_rows_updated={updated} pending={pending} total={len(rows)}")


if __name__ == "__main__":
    main()
