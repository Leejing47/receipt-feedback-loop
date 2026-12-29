"""Export 30 human-reviewed Label Studio tasks to a frozen YOLO/OCR package.

Run only after all cold-start tasks have been corrected and submitted. The
script reads Label Studio through its public export API and refuses partial or
ambiguous annotations. It never reads the source CORD annotation files.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from PIL import Image

from local_label_studio import ROOT, api, local_env, paged


PACKAGE = ROOT / "datasets" / "a_v0" / "b_cold_start_v000"
RAW_EXPORT = ROOT / "datasets" / "a_v0" / "label_studio" / "reviewed_export_v000.json"
SPLIT = ROOT / "docs" / "data" / "split_v0.json"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def parse_annotation(task: dict, width: int, height: int) -> list[dict]:
    annotations = [a for a in task.get("annotations", []) if not a.get("was_cancelled")]
    if len(annotations) != 1:
        raise ValueError(f"Task {task['id']} needs exactly one submitted annotation")
    by_region: dict[str, dict] = {}
    for result in annotations[0].get("result", []):
        region_id = result.get("id")
        if not region_id:
            continue
        region = by_region.setdefault(region_id, {})
        kind = result.get("type")
        if kind == "rectanglelabels" and result.get("from_name") == "label":
            if "box" in region or result["value"].get("rectanglelabels") != ["text_line"]:
                raise ValueError(f"Invalid rectangle in task {task['id']}")
            region["box"] = result["value"]
        elif kind == "textarea" and result.get("from_name") == "transcription":
            if "text" in region:
                raise ValueError(f"Repeated transcription in task {task['id']}")
            values = result["value"].get("text", [])
            region["text"] = values[0].strip() if len(values) == 1 else ""
    if not by_region:
        raise ValueError(f"Task {task['id']} has no reviewed text lines")
    lines = []
    for region in by_region.values():
        if "box" not in region or not region.get("text"):
            raise ValueError(f"Task {task['id']} has a box without text or vice versa")
        box = region["box"]
        x1, y1 = box["x"] * width / 100, box["y"] * height / 100
        x2, y2 = x1 + box["width"] * width / 100, y1 + box["height"] * height / 100
        if not (0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
            raise ValueError(f"Task {task['id']} has an out-of-image box")
        lines.append({"box": [round(x1), round(y1), round(x2), round(y2)], "text": region["text"]})
    return lines


def main() -> None:
    if PACKAGE.exists() or RAW_EXPORT.exists():
        raise FileExistsError("Frozen reviewed export/package already exists; refusing to overwrite")
    settings = local_env()
    projects = paged(settings, "/api/projects/?page_size=100")
    matches = [p for p in projects if p.get("title") == "CORD v2 小票文本行冷启动 v000"]
    if len(matches) != 1:
        raise RuntimeError("Expected exactly one cold-start project")
    project_id = matches[0]["id"]
    exported = api(settings, "GET", f"/api/projects/{project_id}/export?exportType=JSON&download_all_tasks=true")
    if not isinstance(exported, list) or len(exported) != 30:
        raise RuntimeError(f"Expected 30 exported tasks; got {len(exported) if isinstance(exported,list) else type(exported)}")
    split = json.loads(SPLIT.read_text(encoding="utf-8"))
    planned = {image_id: "train" for image_id in split["cold_start_train"]}
    planned.update({image_id: "val" for image_id in split["cold_start_validation"]})
    if {task.get("data", {}).get("sample_id") for task in exported} != set(planned):
        raise ValueError("Exported task IDs differ from the frozen split")
    staged: list[tuple[str, str, Path, list[dict], int, int]] = []
    for task in exported:
        image_id = task["data"]["sample_id"]
        image_ref = task["data"]["image"].split("?d=", 1)[1]
        image_path = ROOT / "datasets" / "a_v0" / image_ref
        with Image.open(image_path) as image:
            width, height = image.size
        lines = parse_annotation(task, width, height)
        staged.append((image_id, planned[image_id], image_path, lines, width, height))
    PACKAGE.mkdir(parents=True)
    RAW_EXPORT.write_bytes((json.dumps(exported, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    counts = {"train": {"images": 0, "text_lines": 0}, "val": {"images": 0, "text_lines": 0}}
    records = []
    ocr_lines = {"train": [], "val": []}
    for image_id, part, image_path, lines, width, height in staged:
        image_target = PACKAGE / "images" / part / f"{image_id}.png"
        label_target = PACKAGE / "labels" / part / f"{image_id}.txt"
        image_target.parent.mkdir(parents=True, exist_ok=True)
        label_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(image_path, image_target)
        yolo = []
        with Image.open(image_path) as image:
            for index, line in enumerate(lines):
                x1, y1, x2, y2 = line["box"]
                yolo.append(f"0 {(x1+x2)/(2*width):.6f} {(y1+y2)/(2*height):.6f} {(x2-x1)/width:.6f} {(y2-y1)/height:.6f}")
                crop = PACKAGE / "ocr" / "crops" / part / f"{image_id}_{index:03d}.png"
                crop.parent.mkdir(parents=True, exist_ok=True)
                image.crop((x1, y1, x2, y2)).save(crop)
                ocr_lines[part].append(f"ocr/crops/{part}/{crop.name}\t{line['text']}")
        label_target.write_text("\n".join(yolo) + "\n", encoding="utf-8")
        records.append({"image_id": image_id, "split": part, "image_sha256": digest(image_target),
                        "text_lines": lines})
        counts[part]["images"] += 1
        counts[part]["text_lines"] += len(lines)
    for part in counts:
        (PACKAGE / "ocr" / f"{part}.txt").write_text("\n".join(ocr_lines[part]) + "\n", encoding="utf-8")
    (PACKAGE / "annotations.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    (PACKAGE / "data.yaml").write_text(
        "path: .\ntrain: images/train\nval: images/val\nnames:\n  0: text_line\n", encoding="utf-8")
    manifest = {"dataset_version": "b_cold_start_v000", "review_status": "submitted_in_label_studio",
                "label_studio_project_id": project_id, "export_sha256": digest(RAW_EXPORT),
                "split_manifest_sha256": digest(SPLIT), "counts": counts,
                "source": "CORD v2 images; Label Studio reviewed annotations"}
    (PACKAGE / "manifest.json").write_bytes((json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
