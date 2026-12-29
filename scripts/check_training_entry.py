"""Import the actual pinned upstream training entry and inspect --help; no training."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import read_json
from receipt_b.windows_paths import native_path


if __name__ == "__main__":
    config = read_json(ROOT / "configs" / "experiment.json")
    source = ROOT / config["ocr"]["source_dir"]
    print("SCOPE: actual official training entry import/argument check; no dataset or training run.", flush=True)
    result = subprocess.run([sys.executable, "tools/train.py", "--help"], cwd=native_path(source))
    raise SystemExit(result.returncode)
