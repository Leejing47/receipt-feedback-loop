"""Freeze v1 candidate list after visual near-duplicate review.

Keep split v0 and its image package for audit; replace one duplicate candidate
with the first parked image. Cold-start train/val and locked test stay fixed.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "docs" / "data" / "split_v0.json"
NEW = ROOT / "docs" / "data" / "split_v1.json"
OLD_POOL = ROOT / "datasets" / "a_v0" / "candidate_images_v000"
NEW_POOL = ROOT / "datasets" / "a_v0" / "candidate_images_v001"
SOURCE = ROOT.parent / "datasets" / "cord-v2" / "converted"
REMOVE = "cord_train_0764"
KEEP = "cord_train_0595"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    if NEW.exists() or NEW_POOL.exists():
        raise FileExistsError("Refusing to overwrite frozen v1 split or pool")
    old = json.loads(OLD.read_text(encoding="utf-8"))
    if REMOVE not in old["candidate_pool"] or KEEP not in old["candidate_pool"]:
        raise ValueError("Expected near-duplicate pair not in candidate pool")
    replacement = old["parked_train"][0]
    if replacement in old["candidate_pool"] or replacement in old["cold_start_train"] + old["cold_start_validation"]:
        raise ValueError("Replacement collides with an existing used image")
    revised = {**old, "version": "v001", "parent_split_manifest_sha256": sha256(OLD),
               "change_reason": "Visual review found near-identical pool images 0595/0764; kept 0595",
               "near_duplicate_pair": [KEEP, REMOVE], "candidate_replacement": replacement}
    revised["candidate_pool"] = [replacement if x == REMOVE else x for x in old["candidate_pool"]]
    revised["parked_train"] = [REMOVE if x == replacement else x for x in old["parked_train"]]
    if len(revised["candidate_pool"]) != 120 or len(set(revised["candidate_pool"])) != 120:
        raise ValueError("Revised candidate list is not 120 unique IDs")
    NEW_POOL.mkdir(parents=True)
    (NEW_POOL / "images").mkdir()
    source_manifest = json.loads((OLD_POOL / "candidate_manifest.json").read_text(encoding="utf-8"))
    hashes = {x["image_id"]: x["image_sha256"] for x in source_manifest["images"]}
    images = []
    for image_id in revised["candidate_pool"]:
        source = (SOURCE / "images" / "train" / f"{image_id}.png" if image_id == replacement else
                  OLD_POOL / "images" / f"{image_id}.png")
        target = NEW_POOL / "images" / f"{image_id}.png"
        shutil.copy2(source, target)
        actual = sha256(target)
        if image_id in hashes and actual != hashes[image_id]:
            raise ValueError(f"Image changed while copying: {image_id}")
        images.append({"image_id": image_id, "image_sha256": actual})
    (NEW_POOL / "candidate_manifest.json").write_bytes(
        (json.dumps({"version": "v001", "parent": "v000", "images": images,
                     "note": "Images and IDs only; no candidate truth"}, ensure_ascii=False, indent=2) + "\n").encode())
    NEW.write_bytes((json.dumps(revised, ensure_ascii=False, indent=2) + "\n").encode())
    print(json.dumps({"removed": REMOVE, "replacement": replacement,
                      "candidate_count": len(images)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
