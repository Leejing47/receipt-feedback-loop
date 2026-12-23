"""Package the frozen reviewed cold-start dataset for private teammate transfer."""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "datasets" / "a_v0" / "b_cold_start_v000"
ARCHIVE = PACKAGE.with_suffix(".zip")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    if ARCHIVE.exists():
        raise FileExistsError(f"Refusing to overwrite {ARCHIVE}")
    manifest = json.loads((PACKAGE / "manifest.json").read_text(encoding="utf-8"))
    if manifest["counts"]["train"]["images"] != 24 or manifest["counts"]["val"]["images"] != 6:
        raise ValueError("Reviewed package count mismatch")
    files = sorted(path for path in PACKAGE.rglob("*") if path.is_file())
    with zipfile.ZipFile(ARCHIVE, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as output:
        for path in files:
            output.write(path, path.relative_to(PACKAGE.parent))
    with zipfile.ZipFile(ARCHIVE) as input_archive:
        if input_archive.testzip() is not None or len(input_archive.namelist()) != len(files):
            raise RuntimeError("Archive integrity check failed")
    print(json.dumps({"archive": str(ARCHIVE), "bytes": ARCHIVE.stat().st_size,
                      "sha256": sha256(ARCHIVE), "files": len(files)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
