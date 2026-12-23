"""Verify downloaded initial weights and the upstream checkout, without opening data."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import read_json, sha256_file


def main():
    manifest = read_json(ROOT / "weights" / "pretrained-manifest.json")
    for item in manifest["assets"]:
        path = ROOT / "weights" / item["file"]
        if sha256_file(path) != item["sha256"] or path.stat().st_size != item["bytes"]:
            raise RuntimeError("Initial weight changed: " + item["file"])
    actual = subprocess.check_output(["git", "-C", str(ROOT / "third_party" / "PaddleOCR"), "rev-parse", "HEAD"], text=True).strip()
    if actual != manifest["ocr_source_commit"]:
        raise RuntimeError("Upstream source differs from the recorded commit.")
    print(json.dumps({"status": "verified", "assets": manifest["assets"],
                      "ocr_source_commit": actual,
                      "scope": "Shared initial pretrained weights only. Not trained R0 or experiment results."}, indent=2))


if __name__ == "__main__":
    main()
