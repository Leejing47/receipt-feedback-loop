from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from receipt_b.pipeline import ReceiptModel


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pool", type=Path, default=Path("artifacts/fb2-pool100-local-gpu-v1"))
    parser.add_argument("--model-root", type=Path, default=Path("artifacts/fb1-local-gpu-v1-handoff/models"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/fb2-local-gpu-v1/predictions.jsonl"))
    args = parser.parse_args()
    manifest = [json.loads(line) for line in (args.pool / "FB2_image_manifest.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    model = ReceiptModel(model_root=str(args.model_root), backend="torch", detector_device="cpu", ocr_device="cpu", threads=4)
    model.load("FB1")
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        for index, item in enumerate(manifest, start=1):
            result = model.predict(str(args.pool / item["image_path"]), sample_id=item["sample_id"])
            handle.write(json.dumps(result, ensure_ascii=False) + "\n")
            handle.flush()
            print(f"{index}/{len(manifest)} {item['sample_id']} lines={len(result.get('lines', []))} total={result.get('total_amount')}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
