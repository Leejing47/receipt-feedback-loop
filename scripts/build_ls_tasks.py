"""Build cold-start Label Studio tasks without copying ground-truth labels.

The generated JSON is an input to Label Studio's public import API. It must
not contain CORD's text-line truth or total-price truth before human review.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", type=Path, default=Path("docs/data/split_v0.json"))
    parser.add_argument("--output", type=Path, default=Path("datasets/a_v0/label_studio/tasks_v000.json"))
    args = parser.parse_args()
    split = json.loads(args.split.read_text(encoding="utf-8"))
    tasks = []
    for section, folder in (("cold_start_train", "train"), ("cold_start_validation", "val")):
        for image_id in split[section]:
            relative = f"a_cold_start_source_v000/images/{folder}/{image_id}.png"
            tasks.append({
                "data": {
                    "image": f"/data/local-files/?d={relative}",
                    "sample_id": image_id,
                    "planned_split": folder,
                    "dataset_version": split["version"],
                }
            })
    if len(tasks) != 30:
        raise ValueError(f"Cold-start task count is {len(tasks)}, expected 30")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(tasks)} tasks to {args.output}")


if __name__ == "__main__":
    main()
