"""Prepare one independently checked image and annotation for B's first review."""

from __future__ import annotations

import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "snapshots" / "ds-r0-draft-v1"
OUTPUT = ROOT / "data" / "handoff" / "first-sample-v1"
SAMPLE_ID = "cord_train_0026"


def main() -> None:
    if OUTPUT.exists():
        raise FileExistsError(f"Refusing to overwrite first sample: {OUTPUT}")
    source_image = SOURCE / "images" / f"{SAMPLE_ID}.png"
    annotation = json.loads((SOURCE / "annotations" / f"{SAMPLE_ID}.json").read_text(encoding="utf-8"))
    # Independently checked against the source image and pinned CORD field:
    # the payable Total reads "Rp 16.500", distinct from subtotal and cash.
    if not any(line["text"] == "Rp 16.500" for line in annotation["lines"]):
        raise ValueError("Reviewed total line differs from the independently checked image")
    annotation["total_amount"] = "16500"
    OUTPUT.mkdir(parents=True)
    shutil.copy2(source_image, OUTPUT / source_image.name)
    (OUTPUT / f"{SAMPLE_ID}.json").write_bytes(
        (json.dumps(annotation, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(json.dumps({"image": str(OUTPUT / source_image.name),
                      "annotation": str(OUTPUT / f"{SAMPLE_ID}.json"),
                      "lines": len(annotation["lines"]), "total_amount": "16500"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
