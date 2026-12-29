"""Verify and unpack the offline handoff in a separate Cloud Studio directory.

This command does not install ML packages, modify the course repository, or train.
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

SOURCE_COMMIT = "3fea6f2b2d9912393592a85dad5944c77d6b8d25"


def sha256(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def extract_dataset(archive, target):
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zipped:
        for member in zipped.infolist():
            dest = (target / member.filename).resolve()
            if target.resolve() not in dest.parents and dest != target.resolve():
                raise ValueError("Archive path escapes its destination.")
            if member.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zipped.open(member) as stream:
                data = stream.read()
            if dest.exists():
                if sha256(dest) != hashlib.sha256(data).hexdigest():
                    raise ValueError("Existing dataset file differs; refusing overwrite: " + str(dest))
            else:
                dest.write_bytes(data)


def prepare(package, runtime):
    package, runtime = Path(package).resolve(), Path(runtime).resolve()
    manifest = json.loads((package / "starter-manifest.json").read_text(encoding="utf-8"))
    for item in manifest["files"]:
        path = package / item["path"]
        if path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]:
            raise ValueError("Handoff checksum mismatch: " + item["path"])
    runtime.mkdir(parents=True, exist_ok=True)
    project = runtime / "project"
    if not project.exists():
        subprocess.run(["git", "clone", str(package / "training-source.bundle"), str(project)], check=True)
        subprocess.run(["git", "-C", str(project), "checkout", "--detach", SOURCE_COMMIT], check=True)
    actual_commit = subprocess.check_output(["git", "-C", str(project), "rev-parse", "HEAD"], text=True).strip()
    if actual_commit != SOURCE_COMMIT:
        raise ValueError("Existing project has a different commit; use a new runtime directory.")
    state = subprocess.check_output(["git", "-C", str(project), "status", "--porcelain"], text=True)
    if state.strip():
        raise ValueError("Training checkout has changes; preserve them before preparing another run.")
    payload = package / "payload"
    for name, version in (("ds-r0-v1.zip", "ds-r0-v1"),
                          ("ds-rd1-v1-dotfix1.zip", "ds-rd1-v1-dotfix1")):
        extract_dataset(payload / name, project / "data" / "snapshots" / version)
    for item in manifest["files"]:
        relative = Path(item["path"])
        if relative.parts[:2] == ("payload", "weights"):
            dest = project / "weights" / relative.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.exists() and sha256(dest) != item["sha256"]:
                raise ValueError("Existing initial weight differs: " + str(dest))
            if not dest.exists():
                shutil.copyfile(package / relative, dest)
    records = runtime / "handoff-records"
    records.mkdir(exist_ok=True)
    for name in ("protocol.json", "selection-policy-v1.json"):
        dest = records / name
        if not dest.exists():
            shutil.copyfile(payload / name, dest)
        elif sha256(dest) != sha256(payload / name):
            raise ValueError("Existing handoff record differs: " + name)
    for path in (payload / "selections").glob("*.json"):
        dest = records / "selections" / path.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            shutil.copyfile(path, dest)
        elif sha256(dest) != sha256(path):
            raise ValueError("Existing selection differs: " + path.name)
    packages = {}
    for name in ("torch", "torchvision", "paddlepaddle", "paddlepaddle-gpu", "numpy",
                 "nvidia-cudnn-cu11", "nvidia-cudnn-cu12", "nvidia-cublas-cu11", "nvidia-cublas-cu12"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.free",
                          "--format=csv"], capture_output=True, text=True, timeout=20)
    report = {
        "observed_at": datetime.now(timezone.utc).isoformat(), "host": platform.node(),
        "platform": platform.platform(), "python": platform.python_version(),
        "runtime": str(runtime), "project": str(project), "source_commit": SOURCE_COMMIT,
        "handoff_file_checks_passed": len(manifest["files"]),
        "packages": packages, "gpu_query_exit_code": gpu.returncode, "gpu": gpu.stdout.strip(),
        "gpu_query_error": gpu.stderr.strip(),
        "disk_free_gib": round(shutil.disk_usage(runtime).free / 2**30, 2),
        "PaddleOCR_source_prepared": False, "dependencies_installed": False,
        "formal_cloud_protocol_created": False, "cloud_training_started": False,
        "next": "Use the actual package/GPU report to prepare an isolated GPU training pilot; retain old protocol bytes.",
    }
    report_path = runtime / "environment-report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=True, indent=2))
    print("REPORT_FILE=" + str(report_path))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", default=str(Path(__file__).resolve().parent))
    parser.add_argument("--runtime", default="/workspace/receipt-cloud-runtime")
    args = parser.parse_args()
    if os.name == "nt":
        parser.error("Run this preparation command inside the Linux Cloud Studio terminal.")
    prepare(args.package, args.runtime)


if __name__ == "__main__":
    main()
