"""Read-only, loopback-only dashboard for the existing R0 training run."""

from __future__ import annotations

import argparse
import csv
import ctypes
import json
import math
import os
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "scripts" / "training_dashboard.html"
FILES = {
    "status": ROOT / "outputs/training/R0/status.json",
    "ocr-log": ROOT / "runs/R0/ocr_train.log",
    "detector-csv": ROOT / "runs/R0/detector/results.csv",
    "detector-curves": ROOT / "runs/R0/detector/results.png",
    "detector-preview": ROOT / "runs/R0/detector/val_batch0_pred.jpg",
    "torch-metrics": ROOT / "outputs/R0/preliminary-validation/torch/metrics.json",
    "onnx-metrics": ROOT / "outputs/R0/preliminary-validation/onnx/metrics.json",
    "torch-benchmark": ROOT / "outputs/R0/preliminary-validation/torch/benchmark.json",
}


def read_tail(path: Path, limit: int = 24000) -> str:
    if not path.exists():
        return ""
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - limit))
        return stream.read().decode("utf-8", errors="replace")


def process_alive(pid: int | None) -> bool | None:
    if not pid:
        return None
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, int(pid))
    if not handle:
        return False if ctypes.get_last_error() == 87 else None
    try:
        code = wintypes.DWORD()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
            return None
        return code.value == 259
    finally:
        kernel.CloseHandle(handle)


def snapshot() -> dict:
    status_path = FILES["status"]
    status = json.loads(status_path.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    updated = datetime.fromisoformat(status["updated_at"])
    rows = []
    if FILES["detector-csv"].exists():
        with FILES["detector-csv"].open(encoding="utf-8", newline="") as stream:
            for raw in csv.DictReader(stream):
                try:
                    row = {k.strip(): float(v) for k, v in raw.items()}
                except (ValueError, TypeError, AttributeError):
                    continue  # A concurrently written final CSV row may be incomplete.
                if all(math.isfinite(v) for v in row.values()):
                    rows.append(row)
    log = read_tail(FILES["ocr-log"], 2_000_000)
    metrics = []
    for match in re.finditer(
        r"\[([^\]]+)\].*?cur metric, acc: ([\d.eE+-]+), norm_edit_dis: ([\d.eE+-]+)",
        log,
    ):
        metrics.append({"time": match[1], "accuracy": float(match[2]), "edit_similarity": float(match[3])})
    best = list(re.finditer(r"best metric, acc: ([\d.eE+-]+).*?best_epoch: (\d+)", log))
    best_metric = {"accuracy": float(best[-1][1]), "epoch": int(best[-1][2])} if best else None
    loss = [
        {"step": int(m[1]), "loss": float(m[2])}
        for m in re.finditer(r"global_step: (\d+),[^\n]*?(?<![A-Za-z])loss: ([\d.eE+-]+)", log)
    ]
    eval_scope = None
    source = ROOT / "third_party/PaddleOCR/tools/program.py"
    if source.exists():
        text = source.read_text(encoding="utf-8")
        start = text.find("def eval(")
        eval_source = text[start:start + 1500] if start >= 0 else ""
        if 'len(valid_dataloader) - 1' in eval_source and '"Windows"' in eval_source:
            # This is the upstream Windows loop, not our full frozen validation evaluator.
            import yaml

            config = yaml.safe_load((ROOT / "runs/R0/ocr/config.yml").read_text(encoding="utf-8"))
            batch = int(config["Eval"]["loader"]["batch_size_per_card"])
            count = int(status["validation_crops"])
            eval_scope = {"expected_crops": max(0, (math.ceil(count / batch) - 1) * batch),
                          "full_crops": count, "reason": "upstream_windows_skips_last_batch"}
    final_results = {}
    for backend in ("torch", "onnx"):
        directory = ROOT / "outputs/R0/preliminary-validation" / backend
        if (directory / "metrics.json").exists() and (directory / "benchmark.json").exists():
            final_metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))
            timing = json.loads((directory / "benchmark.json").read_text(encoding="utf-8"))
            final_results[backend] = {"metrics": final_metrics, "latency_p95_ms": timing["latency_p95_ms"]}
    return {
        "read_at": now.isoformat(), "root": str(ROOT), "status": status,
        "heartbeat_age_seconds": max(0, (now - updated).total_seconds()),
        "worker_alive": process_alive(status.get("pid")),
        "detector": rows, "ocr_metrics": metrics, "ocr_best": best_metric,
        "ocr_loss": loss, "ocr_internal_eval_scope": eval_scope,
        "final_results": final_results,
        "ocr_log_tail": "\n".join(log.splitlines()[-16:]),
        "previews": {k: p.exists() for k, p in FILES.items()},
        "bundle_manifest_exists": (ROOT / "models/R0/bundle.json").exists(),
        "final_metrics_available": (ROOT / "outputs/R0/preliminary-validation/torch/metrics.json").exists(),
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        route = self.path.split("?", 1)[0]
        try:
            if route == "/":
                payload, content_type = PAGE.read_bytes(), "text/html; charset=utf-8"
            elif route == "/api/status":
                payload = json.dumps(snapshot(), ensure_ascii=False, allow_nan=False).encode("utf-8")
                content_type = "application/json; charset=utf-8"
            elif route.startswith("/file/") and route[6:] in FILES:
                path = FILES[route[6:]]
                if not path.is_file():
                    self.send_error(404, "Training output does not exist yet")
                    return
                content_type = {".png": "image/png", ".jpg": "image/jpeg"}.get(path.suffix, "text/plain; charset=utf-8")
                payload = path.read_bytes()
            else:
                self.send_error(404)
                return
        except Exception as exc:
            self.send_error(503, "Training record temporarily unavailable: " + type(exc).__name__)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--snapshot", action="store_true", help="Print actual current data without starting a server")
    options = parser.parse_args()
    if options.snapshot:
        print(json.dumps(snapshot(), ensure_ascii=True, indent=2))
    else:
        server = ThreadingHTTPServer(("127.0.0.1", options.port), Handler)
        print(f"Read-only training dashboard: http://127.0.0.1:{options.port}", flush=True)
        server.serve_forever()
