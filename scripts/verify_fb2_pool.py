from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify FB2 candidate images and manifest")
    parser.add_argument("root", type=Path, help="extracted FB2 pool directory")
    args = parser.parse_args()
    root = args.root
    pool = json.loads((root / "FB2_eligible_pool.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (root / "FB2_image_manifest.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    expected = {row["sample_id"]: row["image_sha256"] for row in pool["eligible_samples"]}
    actual = {row["sample_id"]: row["image_sha256"] for row in rows}
    failures: list[str] = []
    if pool.get("count") != 100 or len(rows) != 100:
        failures.append(f"expected 100 images, pool={pool.get('count')} manifest={len(rows)}")
    if expected != actual:
        failures.append("manifest sample_id/image_sha256 differs from FB2_eligible_pool.json")
    checked = 0
    for row in rows:
        path = root / row["image_path"]
        if not path.is_file():
            failures.append(f"missing image: {row['image_path']}")
            continue
        checked += 1
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != row["image_sha256"]:
            failures.append(f"sha256 mismatch: {row['sample_id']}")
    result = {"ok": not failures, "checked_images": checked, "pool_count": pool.get("count"), "failures": failures}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
