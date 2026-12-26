"""Read-only runtime inspection. Run inside Cloud Studio before installing packages."""

import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone


def main():
    packages = {}
    for name in ("torch", "paddlepaddle", "paddlepaddle-gpu", "numpy", "onnxruntime", "onnx"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    gpu = {"command_found": bool(shutil.which("nvidia-smi"))}
    if gpu["command_found"]:
        try:
            result = subprocess.run(
                ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,memory.free", "--format=csv"],
                capture_output=True, text=True, timeout=15,
            )
            gpu.update(exit_code=result.returncode, output=result.stdout.strip(), error=result.stderr.strip())
        except (OSError, subprocess.TimeoutExpired) as exc:
            gpu["error_type"] = type(exc).__name__
    disk = shutil.disk_usage(os.getcwd())
    print(json.dumps({
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "host": platform.node(), "platform": platform.platform(),
        "python_version": platform.python_version(), "python_executable": sys.executable,
        "working_directory": os.getcwd(), "logical_cpu_count": os.cpu_count(),
        "disk_free_gib": round(disk.free / 2**30, 2),
        "installed_packages": packages, "gpu": gpu,
        "inspection_only": True, "packages_installed_by_this_command": False,
        "training_started_by_this_command": False,
        "note": "Package metadata and nvidia-smi do not establish model training compatibility. Platform quota and shutdown settings must be checked in the UI.",
    }, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
