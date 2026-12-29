"""One-epoch compatibility checks on copies of A's reviewed 24/6 data; never R0."""

import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYTHONUTF8", "1")
os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
os.environ.setdefault("YOLO_CONFIG_DIR", str(ROOT / ".cache" / "ultralytics"))
os.environ.setdefault("YOLO_AUTOINSTALL", "False")

import yaml

from receipt_b.io import read_json, sha256_file, utc_now, write_json
from receipt_b.training import _run_logged
from receipt_b.windows_paths import native_path


def main():
    import torch
    from ultralytics import YOLO, settings

    accepted_read = read_json(ROOT / "outputs/a_handoff/legacy-readability.json")
    if accepted_read.get("status") != "readability_checks_passed":
        raise ValueError("First complete the actual legacy file-readability check.")
    original = ROOT / "b_cold_start_v000/b_cold_start_v000"
    config = read_json(ROOT / "configs/experiment.json")
    output = ROOT / ".cache/a-training-smoke" / datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    output.mkdir(parents=True, exist_ok=False)
    cloned = output / "data-copy"
    for name in ("images", "labels", "ocr"):
        shutil.copytree(original / name, cloned / name)
    data_yaml = output / "data.yaml"
    data_yaml.write_text(yaml.safe_dump({"path": cloned.as_posix(), "train": "images/train", "val": "images/val",
                                       "names": {0: "text_line"}}, allow_unicode=True), encoding="utf-8")
    for key in ("sync", "wandb", "comet", "mlflow", "clearml", "neptune", "raytune", "tensorboard"):
        if key in settings:
            settings.update({key: False})
    torch.set_num_threads(4)
    device = "0" if torch.cuda.is_available() else "cpu"
    initial_hashes = {name: sha256_file(ROOT / config[name]["pretrained"]) for name in ("detector", "ocr")}
    detector = YOLO(str(ROOT / config["detector"]["pretrained"]), task="detect")
    print("SCOPE: compatibility only; one epoch, copied 24/6 data, no formal R0/protocol/test evaluation.", flush=True)
    detector.train(data=str(data_yaml), epochs=1, imgsz=320, batch=4, device=device,
                   workers=0, amp=False, patience=0, resume=False, seed=config["seed"],
                   deterministic=True, optimizer="AdamW", lr0=config["detector"]["lr0"],
                   project=str(output), name="yolo-compat", plots=False, exist_ok=False)
    with (output / "yolo-compat/results.csv").open(encoding="utf-8-sig") as stream:
        detector_rows = list(csv.DictReader(stream))
    losses = {key: float(value) for key, value in detector_rows[-1].items() if "loss" in key}
    if not losses or not all(math.isfinite(value) for value in losses.values()):
        raise RuntimeError("YOLO training did not produce finite losses.")
    ocr_root = ROOT / config["ocr"]["source_dir"]
    options = yaml.safe_load((ocr_root / config["ocr"]["source_config"]).read_text(encoding="utf-8"))
    dictionary = ocr_root / options["Global"]["character_dict_path"]
    options["Global"].update({"use_gpu": False, "distributed": False, "seed": config["seed"],
        "epoch_num": 1, "pretrained_model": native_path(ROOT / config["ocr"]["pretrained"]),
        "checkpoints": None, "character_dict_path": native_path(dictionary), "max_text_length": 100,
        "save_model_dir": native_path(output / "ocr-compat"), "save_epoch_step": 1,
        "print_batch_step": 5, "eval_batch_step": [0, 1000000], "use_visualdl": False})
    options["Optimizer"]["lr"].update({"learning_rate": config["ocr"]["learning_rate"], "warmup_epoch": 0})
    for head in options["Architecture"]["Head"]["head_list"]:
        if "NRTRHead" in head:
            head["NRTRHead"]["max_text_length"] = 100
    for split, section in (("train", "Train"), ("val", "Eval")):
        dataset = options[section]["dataset"]
        dataset.update({"name": "SimpleDataSet", "data_dir": native_path(cloned),
                        "label_file_list": [native_path(cloned / "ocr" / (split + ".txt"))], "ratio_list": [1.0]})
        dataset.pop("ext_op_transform_idx", None)
        transforms = [{"DecodeImage": {"img_mode": "BGR", "channel_first": False}}]
        if split == "train":
            transforms.append({"RecAug": None})
        transforms.extend([{"MultiLabelEncode": {"gtc_encode": "NRTRLabelEncode"}},
            {"RecResizeImg": {"image_shape": [3, 48, 320]}},
            {"KeepKeys": {"keep_keys": ["image", "label_ctc", "label_gtc", "length", "valid_ratio"]}}])
        dataset["transforms"] = transforms
        options[section].pop("sampler", None)
        options[section]["loader"].update({"batch_size_per_card": 16, "num_workers": 0,
                                            "drop_last": False, "shuffle": split == "train"})
    ocr_yaml = output / "ocr-compat.yaml"
    ocr_yaml.write_text(yaml.safe_dump(options, allow_unicode=True, sort_keys=False), encoding="utf-8")
    environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4")
    _run_logged([sys.executable, "tools/train.py", "-c", native_path(ocr_yaml)], native_path(ocr_root),
                output / "ocr-compat.log", environment)
    text_log = (output / "ocr-compat.log").read_text(encoding="utf-8")
    ocr_losses = [float(value) for value in re.findall(r"\bloss:\s*([^,\s]+)", text_log)]
    if not ocr_losses or not all(math.isfinite(value) for value in ocr_losses):
        raise RuntimeError("OCR training did not produce finite losses.")
    checkpoints = list((output / "ocr-compat").glob("*.pdparams"))
    if not checkpoints:
        raise RuntimeError("OCR training did not save a checkpoint.")
    for name, expected in initial_hashes.items():
        if sha256_file(ROOT / config[name]["pretrained"]) != expected:
            raise RuntimeError("Shared initial weights changed during compatibility check.")
    result = {"purpose": "REAL_COLD_START_TRAINING_COMPATIBILITY_ONLY", "status": "passed",
        "finished_at": utc_now(), "legacy_dataset": "b_cold_start_v000", "archive_sha256": accepted_read["archive"]["sha256"],
        "formal_r0_completed": False, "ds_r0_validated": False, "epochs_per_model": 1,
        "yolo_device": device, "ocr_device": "cpu", "yolo_smoke_image_size": 320,
        "training_images": 24, "validation_images": 6, "ocr_training_lines": 438,
        "finite_yolo_losses": True, "finite_ocr_losses": True, "ocr_checkpoint_count": len(checkpoints),
        "shared_initial_weights_unchanged": True, "outputs": str(output),
        "limitation": "Engineering check only. Different from formal 40/30 epochs and 960 detector size. Not a deployable/accepted R0 or a strategy result."}
    write_json(output / "compatibility.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
