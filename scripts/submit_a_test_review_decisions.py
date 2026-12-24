"""Submit explicitly AI-reviewed test annotations through Label Studio API.

The ignored local decisions file is the whitelist. This script never bulk
accepts the 100 imported CORD predictions, and refuses to overwrite reviews.
"""

from __future__ import annotations

import json

from local_label_studio import ROOT, api, local_env, paged
from prepare_a_locked_test_review import SOURCE_RECORDS, prediction_result


DECISIONS = ROOT / "datasets" / "a_v0" / "a_locked_test_review_v1" / "test_ai_review_decisions.json"


def main() -> None:
    records = {record["image_id"]: record for record in
               (json.loads(line) for line in SOURCE_RECORDS.read_text(encoding="utf-8").splitlines())}
    decisions = json.loads(DECISIONS.read_text(encoding="utf-8"))
    if len(decisions) != len(set(decisions)) or not set(decisions) <= set(records):
        raise ValueError("Invalid reviewed sample IDs")
    settings = local_env()
    tasks = paged(settings, "/api/tasks/?project=3&page_size=100")
    by_sample = {task["data"]["sample_id"]: task for task in tasks}
    if len(tasks) != 100 or set(by_sample) != set(records):
        raise ValueError("The fixed test task set changed")
    submitted = []
    for sample_id, decision in decisions.items():
        if decision.get("status") != "ai_visual_confirmed" or not decision.get("note"):
            continue
        task_id = by_sample[sample_id]["id"]
        task = api(settings, "GET", f"/api/tasks/{task_id}/")
        if task.get("annotations"):
            continue
        result = prediction_result(records[sample_id])
        overrides = decision.get("text_overrides", {})
        if not set(overrides) <= {item["id"] for item in result}:
            raise ValueError(f"Unknown region override in {sample_id}")
        for item in result:
            if item["type"] == "textarea" and item["id"] in overrides:
                item["value"]["text"] = [overrides[item["id"]]]
        response = api(settings, "POST", f"/api/tasks/{task_id}/annotations/", {"result": result})
        if not isinstance(response, dict) or not response.get("id"):
            raise RuntimeError(f"Annotation creation failed for {sample_id}: {response}")
        submitted.append(sample_id)
    print(json.dumps({"submitted": submitted, "count": len(submitted)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
