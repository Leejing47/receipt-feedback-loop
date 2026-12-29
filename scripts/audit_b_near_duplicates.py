"""Flag visually similar images in B's draft for human review (not automatic exclusion)."""

from __future__ import annotations

import itertools
import json
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data" / "snapshots" / "ds-r0-draft-v1"


def dhash(path: Path) -> int:
    with Image.open(path) as source:
        pixels = list(source.convert("L").resize((9, 8)).get_flattened_data())
    return sum((pixels[y * 9 + x] > pixels[y * 9 + x + 1]) << (y * 8 + x)
               for y in range(8) for x in range(8))


def main() -> None:
    samples = [json.loads(row) for row in (SNAPSHOT / "samples.jsonl").read_text(encoding="utf-8").splitlines()]
    hashes = {sample["sample_id"]: dhash(SNAPSHOT / sample["image_path"]) for sample in samples}
    close = [
        {"a": a, "b": b, "distance": (hashes[a] ^ hashes[b]).bit_count()}
        for a, b in itertools.combinations(hashes, 2)
        if (hashes[a] ^ hashes[b]).bit_count() <= 5
    ]
    result = {"method": "64-bit dHash; Hamming distance <= 5", "note": "Candidate pairs need visual review",
              "pairs": close}
    target = SNAPSHOT / "near_duplicate_candidates.json"
    target.write_bytes((json.dumps(result, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps({"candidate_pairs": len(close), "pairs": close[:20]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
