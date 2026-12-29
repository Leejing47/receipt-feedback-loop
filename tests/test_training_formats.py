"""Format preflight uses synthetic annotations and stub files, never trains a network."""

from pathlib import Path

import pytest
import yaml
from PIL import Image

from receipt_b.io import read_json, sha256_file, write_json
from receipt_b.protocol import verify_training_snapshot
from receipt_b.training import prepare_run
from test_data_protocol import rewrite_rows


def test_remaining_pool_identity_cannot_be_replaced(sample_snapshot, protocol):
    snapshot, rows = sample_snapshot
    rows[30]["sample_id"] = "unexpected-new-candidate"
    rewrite_rows(snapshot, rows)
    with pytest.raises(ValueError, match="Remaining candidate pool"):
        verify_training_snapshot(snapshot, protocol, "R0", 0, [])


def test_validation_truth_cannot_be_edited_mid_experiment(sample_snapshot, protocol):
    snapshot, rows = sample_snapshot
    path = snapshot.parent / rows[24]["annotation_path"]
    annotation = read_json(path)
    annotation["lines"][0]["text"] = "changed truth"
    write_json(path, annotation, overwrite=True)
    rows[24]["annotation_sha256"] = sha256_file(path)
    rewrite_rows(snapshot, rows)
    with pytest.raises(ValueError, match="Validation samples/images/labels changed"):
        verify_training_snapshot(snapshot, protocol, "R0", 0, [])


def test_preflight_writes_consistent_yolo_and_ocr_formats(tmp_path, sample_snapshot, protocol, monkeypatch):
    root = tmp_path / "project"
    config = protocol["config"]
    source = root / config["ocr"]["source_dir"]
    source_config = source / config["ocr"]["source_config"]
    source_config.parent.mkdir(parents=True)
    dictionary = source / "ppocr" / "utils" / "en_dict.txt"
    dictionary.parent.mkdir(parents=True)
    dictionary.write_text("\n".join("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"), encoding="utf-8")
    template = {"Global": {"character_dict_path": "ppocr/utils/en_dict.txt"},
        "Optimizer": {"lr": {}}, "Architecture": {"Head": {"head_list": [{"NRTRHead": {"max_text_length": 25}}]}},
        "Train": {"dataset": {}, "loader": {}, "sampler": {}}, "Eval": {"dataset": {}, "loader": {}}}
    source_config.write_text(yaml.safe_dump(template), encoding="utf-8")
    monkeypatch.setattr("receipt_b.training.git_state", lambda _: {"code_commit": protocol["code_commit"], "code_dirty": False})
    # This test writes formats only; real Windows native I/O is checked separately.
    monkeypatch.setattr("receipt_b.training.native_path", lambda path: Path(path).as_posix())
    def checked_output(command, **kwargs):
        if "freeze" in command:
            return "numpy==1.26.4\n"
        return config["ocr"]["source_commit"] if "rev-parse" in command else ""
    monkeypatch.setattr("receipt_b.training.subprocess.check_output", checked_output)
    output = tmp_path / "preflight"
    run = prepare_run(sample_snapshot[0], protocol, "R0", 0, [], output, root)
    assert run["status"] == "prepared"
    assert run["train_image_count"] == 24 and run["train_crop_count"] == 24
    assert not (output / "detector" / "weights" / "best.pt").exists()
    detector_data = yaml.safe_load((output / "prepared" / "data.yaml").read_text())
    assert detector_data["names"] == {0: "text_line"}
    label_paths = list((output / "prepared" / "labels" / "train").glob("*.txt"))
    assert len(label_paths) == 24
    for path in label_paths:
        values = path.read_text().split()
        assert values[0] == "0" and all(0 < float(value) <= 1 for value in values[1:])
    for split, count in (("train", 24), ("val", 6)):
        lines = (output / "prepared" / ("ocr_" + split + ".txt")).read_text().splitlines()
        assert len(lines) == count
        for line in lines:
            relative, text = line.split("\t")
            assert text == "TOTAL 10000"
            with Image.open(output / "prepared" / relative) as crop:
                assert crop.size == (114, 24)
    ocr_options = yaml.safe_load((output / "ocr_train.yaml").read_text())
    assert ocr_options["Global"]["checkpoints"] is None
    assert ocr_options["Global"]["seed"] == config["seed"]
    assert ocr_options["Architecture"]["Head"]["head_list"][0]["NRTRHead"]["max_text_length"] == 100
    assert ocr_options["Train"]["loader"]["drop_last"] is False
    assert "sampler" not in ocr_options["Train"]
    assert yaml.safe_load(source_config.read_text()) == template
