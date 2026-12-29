"""Convert the pinned CORD v2 Parquet files to images and training annotations.

The original Parquet files remain untouched. This script creates source-format
exports; it does not select a cold-start subset or configure a training run.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path

import pyarrow.parquet as pq
from PIL import Image


SOURCE_SPLITS = {"train": "train", "validation": "validation", "test": "locked_test"}


def clean_text(value: str) -> str:
    # PaddleOCR uses one tab-delimited label per crop.
    return " ".join(str(value).replace("\t", " ").splitlines()).strip()


def line_annotation(item: dict, width: int, height: int) -> dict | None:
    words = item.get("words") or []
    if not words:
        return None
    xs = [word["quad"][f"x{i}"] for word in words for i in range(1, 5)]
    ys = [word["quad"][f"y{i}"] for word in words for i in range(1, 5)]
    x1, y1 = max(0, int(min(xs))), max(0, int(min(ys)))
    x2, y2 = min(width, int(max(xs)) + 1), min(height, int(max(ys)) + 1)
    if x2 <= x1 or y2 <= y1:
        return None
    return {
        "box": [x1, y1, x2, y2],
        "text": clean_text(" ".join(word.get("text", "") for word in words)),
        "category": item.get("category"),
        "group_id": item.get("group_id"),
        "sub_group_id": item.get("sub_group_id"),
    }


def convert(source: Path, output: Path) -> dict:
    stats = {}
    seen_ids: set[str] = set()
    for source_split, export_split in SOURCE_SPLITS.items():
        files = sorted((source / "data").glob(f"{source_split}-*.parquet"))
        if not files:
            raise FileNotFoundError(f"No Parquet files for {source_split}")
        image_dir = output / "images" / export_split
        yolo_dir = output / "labels" / export_split
        crop_dir = output / "ocr" / "crops" / export_split
        for directory in (image_dir, yolo_dir, crop_dir, output / "annotations", output / "ocr"):
            directory.mkdir(parents=True, exist_ok=True)

        count = lines_total = crops_total = invalid_total = 0
        ann_path = output / "annotations" / f"{export_split}.jsonl"
        ocr_path = output / "ocr" / f"{export_split}.txt"
        with ann_path.open("w", encoding="utf-8") as ann_out, ocr_path.open(
            "w", encoding="utf-8"
        ) as ocr_out:
            for parquet_path in files:
                parquet = pq.ParquetFile(parquet_path)
                for batch in parquet.iter_batches(batch_size=8):
                    for row in batch.to_pylist():
                        ground_truth = json.loads(row["ground_truth"])
                        meta = ground_truth["meta"]
                        image_id = f"cord_{source_split}_{int(meta['image_id']):04d}"
                        if image_id in seen_ids:
                            raise ValueError(f"Duplicate image ID: {image_id}")
                        seen_ids.add(image_id)
                        image_bytes = row["image"]["bytes"]
                        if not image_bytes:
                            raise ValueError(f"Missing image bytes: {image_id}")
                        with Image.open(io.BytesIO(image_bytes)) as image:
                            width, height = image.size
                            if (width, height) != (
                                meta["image_size"]["width"],
                                meta["image_size"]["height"],
                            ):
                                raise ValueError(f"Image size mismatch: {image_id}")
                            image_path = image_dir / f"{image_id}.png"
                            image_path.write_bytes(image_bytes)
                            lines = []
                            yolo_rows = []
                            for raw_line in ground_truth.get("valid_line", []):
                                line = line_annotation(raw_line, width, height)
                                if line is None:
                                    invalid_total += 1
                                    continue
                                index = len(lines)
                                x1, y1, x2, y2 = line["box"]
                                # One YOLO class: text_line. Coordinates are normalized.
                                yolo_rows.append(
                                    f"0 {(x1 + x2) / (2 * width):.8f} "
                                    f"{(y1 + y2) / (2 * height):.8f} "
                                    f"{(x2 - x1) / width:.8f} "
                                    f"{(y2 - y1) / height:.8f}"
                                )
                                if line["text"]:
                                    crop_path = crop_dir / f"{image_id}_{index:03d}.png"
                                    image.crop((x1, y1, x2, y2)).save(crop_path)
                                    relative = crop_path.relative_to(output).as_posix()
                                    ocr_out.write(f"{relative}\t{line['text']}\n")
                                    crops_total += 1
                                lines.append(line)
                            (yolo_dir / f"{image_id}.txt").write_text(
                                "\n".join(yolo_rows) + ("\n" if yolo_rows else ""),
                                encoding="utf-8",
                            )
                        total = ground_truth.get("gt_parse", {}).get("total", {})
                        total_price = total.get("total_price") if isinstance(total, dict) else None
                        record = {
                            "image_id": image_id,
                            "source_split": source_split,
                            "image": image_path.relative_to(output).as_posix(),
                            "image_sha256": hashlib.sha256(image_bytes).hexdigest(),
                            "width": width,
                            "height": height,
                            "text_lines": lines,
                            "total_price": total_price,
                        }
                        ann_out.write(json.dumps(record, ensure_ascii=False) + "\n")
                        count += 1
                        lines_total += len(lines)
                        if count % 100 == 0:
                            print(f"{export_split}: {count} images", flush=True)
        stats[export_split] = {
            "images": count,
            "text_line_boxes": lines_total,
            "ocr_crops": crops_total,
            "invalid_lines_skipped": invalid_total,
        }
    (output / "conversion_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=Path("datasets/cord-v2"))
    parser.add_argument("--output", type=Path, default=Path("datasets/cord-v2/converted"))
    args = parser.parse_args()
    print(json.dumps(convert(args.source, args.output), ensure_ascii=False, indent=2))
