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
        annotations = task.get("annotations", [])
        if annotations:
            # Earlier split-region submissions missed the legibility choice.
            # Repair only those known replacement IDs without changing any
            # existing boxes, text, or other reviewer edits.
            if len(annotations) != 1:
                raise ValueError(f"Unexpected annotation count in {sample_id}")
            replacement_ids = {region["id"] for regions in decision.get("replace_regions", {}).values()
                               for region in regions}
            current = annotations[0]["result"]
            present = {item["id"] for item in current if item["type"] == "choices"}
            missing = replacement_ids - present
            if missing:
                for region_id in sorted(missing):
                    if not any(item["id"] == region_id and item["type"] == "rectanglelabels"
                               for item in current):
                        raise ValueError(f"Missing replacement box {region_id} in {sample_id}")
                    current.append({"id": region_id, "from_name": "legibility", "to_name": "image",
                                    "type": "choices", "value": {"choices": ["可读"]}})
                api(settings, "PATCH", f"/api/annotations/{annotations[0]['id']}/", {"result": current})
                submitted.append(f"{sample_id}:repaired-{len(missing)}")
            continue
        result = prediction_result(records[sample_id])
        overrides = decision.get("text_overrides", {})
        region_ids = {item["id"] for item in result}
        drops = set(decision.get("drop_regions", []))
        unreadable = set(decision.get("unreadable_regions", []))
        if (not set(overrides) <= region_ids or not drops <= region_ids or
                not unreadable <= region_ids or drops & (set(overrides) | unreadable) or
                set(overrides) & unreadable):
            raise ValueError(f"Unknown region override in {sample_id}")
        # A region has both a rectangle and a textarea with the same ID.
        result = [item for item in result if item["id"] not in drops]
        for item in result:
            if item["type"] == "textarea" and item["id"] in overrides:
                item["value"]["text"] = [overrides[item["id"]]]
            if item["id"] in unreadable:
                if item["type"] == "textarea":
                    item["value"]["text"] = [""]
                elif item["type"] == "choices":
                    item["value"]["choices"] = ["不可读"]
        replacements = decision.get("replace_regions", {})
        if not set(replacements) <= region_ids or set(replacements) & (drops | set(overrides) | unreadable):
            raise ValueError(f"Invalid replacement source in {sample_id}")
        if replacements:
            result = [item for item in result if item["id"] not in replacements]
            existing = {item["id"] for item in result}
            for old_id, regions in replacements.items():
                if not regions:
                    raise ValueError(f"Empty replacement for {old_id}")
                for region in regions:
                    new_id = region["id"]
                    x, y, width, height = (float(region[key]) for key in ("x", "y", "width", "height"))
                    if (new_id in existing or not region["text"] or x < 0 or y < 0 or
                            width <= 0 or height <= 0 or x + width > 100 or y + height > 100):
                        raise ValueError(f"Invalid replacement region {new_id} in {sample_id}")
                    existing.add(new_id)
                    result.extend([
                        {"id": new_id, "from_name": "label", "to_name": "image",
                         "type": "rectanglelabels",
                         "value": {"x": x, "y": y, "width": width, "height": height,
                                   "rotation": 0, "rectanglelabels": ["text_line"]}},
                        {"id": new_id, "from_name": "transcription", "to_name": "image",
                         "type": "textarea",
                         "value": {"x": x, "y": y, "width": width, "height": height,
                                   "rotation": 0, "text": [region["text"]]}},
                        {"id": new_id, "from_name": "legibility", "to_name": "image",
                         "type": "choices", "value": {"choices": ["可读"]}},
                    ])
        response = api(settings, "POST", f"/api/tasks/{task_id}/annotations/", {"result": result})
        if not isinstance(response, dict) or not response.get("id"):
            raise RuntimeError(f"Annotation creation failed for {sample_id}: {response}")
        submitted.append(sample_id)
    print(json.dumps({"submitted": submitted, "count": len(submitted)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
