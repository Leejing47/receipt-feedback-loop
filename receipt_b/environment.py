"""Diagnostics never equate installed package metadata with a working runtime."""

import importlib.metadata
import json
import platform
import shutil
import subprocess
import sys

from .io import utc_now, write_json


def environment_report(output=None, probe=False):
    names = ["torch", "torchvision", "paddlepaddle", "paddlepaddle-gpu", "paddleocr",
             "ultralytics", "Pillow", "numpy", "opencv-python", "onnxruntime", "PyYAML"]
    versions = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    result = {"checked_at": utc_now(), "python": sys.version.split()[0],
              "python_executable": sys.executable, "platform": platform.platform(),
              "packages": versions, "gpu": None, "runtime_probes": {}}
    if shutil.which("nvidia-smi"):
        completed = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version", "--format=csv,noheader"],
                                   capture_output=True, text=True, timeout=20)
        result["gpu"] = completed.stdout.strip() if completed.returncode == 0 else None
    if probe:
        snippets = {
            "torch": "import torch,json;print(json.dumps({'version':torch.__version__,'cuda':torch.cuda.is_available(),'cuda_runtime':torch.version.cuda}))",
            "paddle": "import paddle,json;print(json.dumps({'version':paddle.__version__,'cuda':paddle.is_compiled_with_cuda()}))",
            "paddleocr": "from paddleocr import TextRecognition;print('TextRecognition import succeeded')",
            "dual_runtime": "import torch,paddle,json;td='cuda' if torch.cuda.is_available() else 'cpu';pd='gpu:0' if paddle.is_compiled_with_cuda() and paddle.device.cuda.device_count()>0 else 'cpu';paddle.set_device(pd);print(json.dumps({'torch_device':td,'torch_sum':torch.ones(4,device=td).sum().item(),'paddle_device':pd,'paddle_sum':float(paddle.ones([4]).sum().numpy())}))"}
        for name, snippet in snippets.items():
            try:
                completed = subprocess.run([sys.executable, "-c", snippet], capture_output=True, text=True,
                                           encoding="utf-8", errors="replace", timeout=90)
                result["runtime_probes"][name] = {"ok": completed.returncode == 0,
                    "output": completed.stdout[-1500:], "error": completed.stderr[-2000:] if completed.returncode else ""}
            except subprocess.TimeoutExpired:
                result["runtime_probes"][name] = {"ok": False, "error": "Import timed out after 90 seconds."}
    result["training_runtime_ready"] = (all(item["ok"] for item in result["runtime_probes"].values()) if probe else None)
    if output:
        write_json(output, result)
    return result
