from __future__ import annotations

from pathlib import Path
from typing import Any

from .config import Settings


def _resolve_inside(root: Path, relative: str | Path) -> Path:
    candidate = (root / relative).resolve()
    root = root.resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError(f"path escapes artifacts root: {relative}")
    return candidate


def check_admission(settings: Settings, model_version: str, bundle_sha256: str | None,
                    backend: str, metrics_path: str | None = None,
                    benchmark_path: str | None = None,
                    protocol_path: str | None = None) -> dict[str, Any]:
    """Run B's ``admission_check`` on the fixed validation results.

    Only validation-split artifacts that belong to the frozen protocol and to this exact
    model bundle/backend can pass. Anything missing or mismatched is a rejection, never a pass.
    """
    root = settings.artifacts_root
    try:
        metrics_file = _resolve_inside(root, metrics_path or Path(model_version) / "validation" / "metrics.json")
        benchmark_file = _resolve_inside(root, benchmark_path or Path(model_version) / "validation" / "benchmark.json")
        protocol_file = _resolve_inside(root, protocol_path or Path("protocol.json"))
    except ValueError as exc:
        return {"eligible": False, "failed_checks": ["invalid_artifact_path"], "detail": str(exc)}

    missing = [str(path) for path in (metrics_file, benchmark_file, protocol_file) if not path.is_file()]
    if missing:
        return {"eligible": False, "failed_checks": ["validation_artifacts_missing"], "missing": missing}

    try:
        from receipt_b.evaluation import admission_check
        from receipt_b.io import read_json

        metrics = read_json(metrics_file)
        benchmark = read_json(benchmark_file)
        protocol = read_json(protocol_file)
        decision = admission_check(metrics, benchmark, protocol)
    except Exception as exc:  # malformed artifacts must reject, not crash the service
        return {"eligible": False, "failed_checks": ["admission_error"], "detail": str(exc)}

    extra_failures: list[str] = []
    if decision.get("model_version") != model_version:
        extra_failures.append("model_version_mismatch")
    if bundle_sha256 and decision.get("bundle_sha256") != bundle_sha256:
        extra_failures.append("bundle_sha256_mismatch")
    if decision.get("backend") != backend:
        extra_failures.append("backend_mismatch")
    if "eligible" in decision and not decision.get("eligible") and "integration_only" in decision.get("failed_checks", []):
        pass
    if extra_failures:
        decision = {
            **decision,
            "eligible": False,
            "failed_checks": list(decision.get("failed_checks", [])) + extra_failures,
        }
    decision["metrics_path"] = str(metrics_file)
    decision["benchmark_path"] = str(benchmark_file)
    decision["protocol_path"] = str(protocol_file)
    return decision