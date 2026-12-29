"""Export the two completed timing projects through Label Studio public API."""

from __future__ import annotations

import hashlib
import json

from local_label_studio import ROOT, api, local_env


ARMS = {"manual": 5, "prelabel": 6}
OUT = ROOT / "data/handoffs"


def main() -> None:
    settings = local_env()
    OUT.mkdir(parents=True, exist_ok=True)
    for mode, project_id in ARMS.items():
        tasks = api(settings, "GET", f"/api/projects/{project_id}/export?exportType=JSON")
        if not isinstance(tasks, list) or len(tasks) != 6:
            raise ValueError(f"Expected six exported tasks for {mode}")
        if any(len(task.get("annotations", [])) != 1 or
               task.get("data", {}).get("timing_mode") != mode for task in tasks):
            raise ValueError(f"Unexpected annotation or mode for {mode}")
        path = OUT / f"a_annotation_timing_v1_{mode}_export.json"
        payload = (json.dumps(tasks, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        path.write_bytes(payload)
        print(mode, "tasks", len(tasks), "bytes", len(payload),
              "sha256", hashlib.sha256(payload).hexdigest())


if __name__ == "__main__":
    main()
