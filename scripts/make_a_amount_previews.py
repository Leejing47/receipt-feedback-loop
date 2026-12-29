"""Create temporary downscaled image previews for visual amount audit."""

from __future__ import annotations

import csv
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
IMAGES = ROOT / "data" / "snapshots" / "ds-r0-draft-v1" / "images"
SHEET = ROOT / "data" / "audits" / "a_amount_review_blind_v1.csv"
OUT = ROOT / "data" / "audits" / "amount_previews"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with SHEET.open(encoding="utf-8-sig", newline="") as stream:
        ids = [row["sample_id"] for row in csv.DictReader(stream)]
    for image_id in ids:
        with Image.open(IMAGES / f"{image_id}.png") as image:
            width, height = image.size
            # Preserve the lower receipt content, where payable totals occur.
            preview = image.crop((0, int(height * 0.35), width, height))
            if preview.width > 1000:
                preview.thumbnail((1000, 1800))
            preview.save(OUT / f"{image_id}.png")
    print(f"Created {len(ids)} inspection previews under {OUT}")


if __name__ == "__main__":
    main()
