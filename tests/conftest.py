"""Synthetic fixtures only. They never become CORD results or training evidence."""

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from receipt_b.io import read_json, sha256_file, write_json, write_jsonl
from receipt_b.protocol import freeze


@pytest.fixture
def sample_snapshot(tmp_path):
    root = tmp_path / "synthetic_snapshot"
    (root / "images").mkdir(parents=True)
    (root / "annotations").mkdir()
    rows = []
    for index in range(150):
        usage = "train" if index < 24 else "val" if index < 30 else "pool"
        sample_id = "synthetic-{:03d}".format(index)
        image_path = root / "images" / (sample_id + ".png")
        image = Image.new("RGB", (120, 40), color=(index, 230, 240))
        ImageDraw.Draw(image).text((2, 2), "TOTAL 10000 / " + str(index), fill=(0, 0, 0))
        image.save(image_path)
        row = {"sample_id": sample_id, "source": "SYNTHETIC_TEST_ONLY", "original_split": "train",
               "group_id": "group-" + str(index), "usage": usage,
               "image_path": "images/" + image_path.name, "image_sha256": sha256_file(image_path)}
        if usage != "pool":
            annotation_path = root / "annotations" / (sample_id + ".json")
            write_json(annotation_path, {"lines": [{"line_id": "line-0", "bbox": [1, 1, 115, 25],
                                                    "text": "TOTAL 10000", "legible": True}], "total_amount": "10000"})
            row.update({"annotation_path": "annotations/" + annotation_path.name,
                        "annotation_sha256": sha256_file(annotation_path)})
        rows.append(row)
    write_jsonl(root / "samples.jsonl", rows)
    metadata = {"schema_version": "receipt-dataset-v1", "dataset_version": "SYNTHETIC_TEST_ONLY-r0",
                "source_revision": "a" * 40, "label_schema_version": "text_line-v1",
                "locked_test_sha256": "b" * 64, "samples_file": "samples.jsonl", "parent_version": None}
    write_json(root / "snapshot.json", metadata)
    return root / "snapshot.json", rows


@pytest.fixture
def protocol(tmp_path, sample_snapshot, monkeypatch):
    root = tmp_path / "project"
    (root / "weights").mkdir(parents=True)
    config = read_json(Path(__file__).resolve().parents[1] / "configs" / "experiment.json")
    config["signoff"] = {role: "SYNTHETIC_TEST_ONLY" for role in ("A", "B", "C")}
    config["deployment_gate"] = {"yolo_map50_min": 0.3, "ocr_line_accuracy_min": 0.5,
        "end_to_end_accuracy_min": 0.2, "total_amount_accuracy_min": 0.4, "latency_p95_ms_max": 5000}
    (root / config["detector"]["pretrained"]).write_bytes(b"SYNTHETIC_TEST_ONLY_NOT_A_MODEL")
    (root / config["ocr"]["pretrained"]).write_bytes(b"SYNTHETIC_TEST_ONLY_NOT_A_MODEL")
    write_json(root / "config.json", config)
    monkeypatch.setattr("receipt_b.protocol.git_state", lambda _: {"code_commit": "c" * 40, "code_dirty": False})
    lock = freeze(root / "config.json", sample_snapshot[0], root / "protocol.json", root)
    return lock
