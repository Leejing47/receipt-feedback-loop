from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify(root: Path) -> dict[str, object]:
    sums_path = root / "SHA256SUMS.txt"
    failures: list[str] = []
    checked = 0
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        expected, relative = line.split(maxsplit=1)
        target = root / relative
        if not target.is_file():
            failures.append(f"missing: {relative}")
            continue
        checked += 1
        actual = sha256_bytes(target.read_bytes())
        if actual != expected:
            failures.append(f"sha256: {relative}: {actual} != {expected}")
    bundle = json.loads((root / "models/FB1/bundle.json").read_text(encoding="utf-8"))
    pool = json.loads((root / "FB2_eligible_pool.json").read_text(encoding="utf-8"))
    if bundle.get("model_version") != "FB1":
        failures.append("bundle model_version is not FB1")
    if pool.get("model_version") != bundle.get("model_version"):
        failures.append("FB2 pool model_version does not match bundle")
    if pool.get("bundle_sha256") != bundle.get("bundle_sha256"):
        failures.append("FB2 pool bundle_sha256 does not match bundle")
    if pool.get("protocol_sha256") != bundle.get("protocol_sha256"):
        failures.append("FB2 pool protocol_sha256 does not match bundle")
    if pool.get("count") != len(pool.get("eligible_samples", [])):
        failures.append("FB2 pool count does not match eligible_samples")
    return {"checked_files": checked, "pool_count": pool.get("count"), "failures": failures, "ok": not failures}


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify B's FB1 handoff package")
    parser.add_argument("path", type=Path, help="extracted handoff directory or .zip file")
    args = parser.parse_args()
    if args.path.suffix.lower() == ".zip":
        with ZipFile(args.path) as archive:
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                archive.extractall(tmp)
                result = verify(Path(tmp))
    else:
        result = verify(args.path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
