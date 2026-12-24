"""Check the v1 Label Studio review project through task-detail REST responses."""

from __future__ import annotations

import json

from local_label_studio import api, local_env, paged


def main() -> None:
    settings = local_env()
    tasks = paged(settings, "/api/tasks/?project=2&page_size=100")
    details = [api(settings, "GET", "/api/tasks/{}/".format(task["id"])) for task in tasks]
    predictions = [prediction for task in details for prediction in task.get("predictions", [])]
    counts = {"tasks": len(details), "predictions": len(predictions),
              "annotations": sum(len(task.get("annotations", [])) for task in details),
              "choices": sum(result.get("type") == "choices" for prediction in predictions
                             for result in prediction.get("result", [])),
              "rectangles": sum(result.get("type") == "rectanglelabels" for prediction in predictions
                                for result in prediction.get("result", []))}
    if (counts["tasks"] != 30 or counts["predictions"] != 30 or
            counts["choices"] != 597 or counts["rectangles"] != 597 or
            not 0 <= counts["annotations"] <= 30):
        raise RuntimeError(f"Unexpected review project state: {counts}")
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == "__main__":
    main()
