"""The completed result must coexist with the earlier training curve data."""

import importlib.util
import json
from datetime import datetime, timezone
from pathlib import Path


def test_complete_metrics_do_not_replace_ocr_curve_records(tmp_path, monkeypatch):
    script = Path(__file__).resolve().parents[1] / "scripts/training_dashboard.py"
    spec = importlib.util.spec_from_file_location("training_dashboard_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    status = tmp_path / "status.json"
    status.write_text(json.dumps({"pid": 123, "updated_at": datetime.now(timezone.utc).isoformat()}))
    log = tmp_path / "ocr.log"
    log.write_text("[2026/12/25 18:00:00] ppocr INFO: cur metric, acc: 0.9, norm_edit_dis: 0.99\n")
    directory = tmp_path / "outputs/R0/preliminary-validation/torch"
    directory.mkdir(parents=True)
    (directory / "metrics.json").write_text(json.dumps({"ocr_line_accuracy": 0.9363}))
    (directory / "benchmark.json").write_text(json.dumps({"latency_p95_ms": 19607}))
    monkeypatch.setattr(module, "ROOT", tmp_path)
    monkeypatch.setattr(module, "FILES", {"status": status, "ocr-log": log, "detector-csv": tmp_path / "absent.csv"})
    monkeypatch.setattr(module, "process_alive", lambda _: False)
    result = module.snapshot()
    assert isinstance(result["ocr_metrics"], list)
    assert result["ocr_metrics"][0]["accuracy"] == 0.9
    assert result["final_results"]["torch"]["metrics"]["ocr_line_accuracy"] == 0.9363
