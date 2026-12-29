"""Freeze configuration without requiring or manufacturing personal signatures."""

import copy

import pytest

from receipt_b.io import write_json
from receipt_b.protocol import freeze, verify_lock


@pytest.mark.parametrize("attribution", ["empty", "absent"])
def test_freeze_does_not_require_personal_attribution(protocol, sample_snapshot, tmp_path, attribution):
    config = copy.deepcopy(protocol["config"])
    if attribution == "empty":
        config["signoff"] = {role: "" for role in ("A", "B", "C")}
    else:
        config.pop("signoff", None)
    config_path = tmp_path / "optional_attribution.json"
    write_json(config_path, config)
    result = freeze(config_path, sample_snapshot[0], tmp_path / "frozen.json", tmp_path / "project")
    verify_lock(result)
    assert result["config"] == config
    assert result["created_at"]
    assert result["code_commit"] == "c" * 40
    if attribution == "empty":
        assert all(value == "" for value in result["config"]["signoff"].values())
    else:
        assert "signoff" not in result["config"]


def test_optional_attribution_does_not_allow_missing_thresholds(protocol, sample_snapshot, tmp_path):
    config = copy.deepcopy(protocol["config"])
    config["signoff"] = {role: "" for role in ("A", "B", "C")}
    config["deployment_gate"]["yolo_map50_min"] = None
    config_path = tmp_path / "incomplete.json"
    write_json(config_path, config)
    with pytest.raises(ValueError, match="yolo_map50_min"):
        freeze(config_path, sample_snapshot[0], tmp_path / "not_created.json", tmp_path / "project")
    assert not (tmp_path / "not_created.json").exists()
