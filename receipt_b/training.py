"""Prepare both formats, then restart BOTH networks from shared initial weights."""

import math
import os
import platform
import subprocess
import sys
from pathlib import Path

import yaml
from PIL import Image

from .dataset import split_fingerprint
from .io import git_state, local_file, read_json, sha256_file, utc_now, write_json
from .protocol import verify_training_snapshot
from .windows_paths import native_path


def crop_box(image, box):
    return image.crop((max(0, math.floor(box[0])), max(0, math.floor(box[1])),
                       min(image.width, math.ceil(box[2])), min(image.height, math.ceil(box[3]))))


def prepare_run(snapshot_path, lock, branch, round_number, selections, output, root,
                detector_device=None, ocr_device=None):
    root, output, snapshot_path = Path(root).resolve(), Path(output).resolve(), Path(snapshot_path).resolve()
    metadata, rows = verify_training_snapshot(snapshot_path, lock, branch, round_number, selections)
    config = lock["config"]
    runtime = config["training_runtime"]
    detector_device = runtime["detector_device"] if detector_device is None else detector_device
    ocr_device = runtime["ocr_device"] if ocr_device is None else ocr_device
    if (detector_device, ocr_device) != (runtime["detector_device"], runtime["ocr_device"]):
        raise ValueError("Training devices differ from the frozen runtime; agree before freezing, not between branches.")
    current_code = git_state(root)
    if current_code["code_dirty"] or current_code["code_commit"] != lock["code_commit"]:
        raise ValueError("Training code must match the clean commit frozen in the protocol.")
    for name in ("detector", "ocr"):
        if sha256_file(root / config[name]["pretrained"]) != lock["initial_weights"][name]:
            raise ValueError("Shared initial weights changed: " + name)
    ocr_root = root / config["ocr"]["source_dir"]
    source_commit = subprocess.check_output(["git", "-C", str(ocr_root), "rev-parse", "HEAD"], text=True).strip()
    if source_commit != config["ocr"]["source_commit"]:
        raise ValueError("PaddleOCR source checkout differs from the frozen commit.")
    source_dirty = subprocess.check_output(["git", "-C", str(ocr_root), "status", "--porcelain"], text=True).strip()
    if source_dirty:
        raise ValueError("PaddleOCR source has local modifications.")
    base_ocr = yaml.safe_load((ocr_root / config["ocr"]["source_config"]).read_text(encoding="utf-8"))
    dictionary_path = ocr_root / base_ocr["Global"]["character_dict_path"]
    dictionary = set("".join(dictionary_path.read_text(encoding="utf-8-sig").splitlines()) + " ")
    # Validate text BEFORE writing any prepared output or starting either network.
    annotations = {}
    for row in rows:
        if row["usage"] not in {"train", "val"}:
            continue
        annotation = read_json(local_file(snapshot_path.parent, row["annotation_path"]))
        for line in annotation["lines"]:
            if not line["legible"]:
                continue
            if len(line["text"]) > config["ocr"]["max_text_length"]:
                raise ValueError("OCR line exceeds frozen max_text_length: " + row["sample_id"])
            if set(line["text"]) - dictionary:
                raise ValueError("OCR dictionary cannot encode all characters: " + row["sample_id"])
            if line["text"] != line["text"].strip():
                raise ValueError("PaddleOCR strips outer whitespace; ask A to normalize/review truth before freezing.")
        annotations[row["sample_id"]] = annotation
    output.mkdir(parents=True, exist_ok=False)
    prepared = output / "prepared"
    crop_lists = {"train": [], "val": []}
    for row in rows:
        split, sample_id = row["usage"], row["sample_id"]
        if split not in crop_lists:
            continue
        image_output = prepared / "images" / split / (sample_id + ".png")
        label_output = prepared / "labels" / split / (sample_id + ".txt")
        image_output.parent.mkdir(parents=True, exist_ok=True)
        label_output.parent.mkdir(parents=True, exist_ok=True)
        labels = []
        with Image.open(local_file(snapshot_path.parent, row["image_path"])) as opened:
            image = opened.convert("RGB")
            image.save(image_output)
            for number, line in enumerate(annotations[sample_id]["lines"]):
                x1, y1, x2, y2 = line["bbox"]
                labels.append("0 {:.9f} {:.9f} {:.9f} {:.9f}".format(
                    (x1 + x2) / 2 / image.width, (y1 + y2) / 2 / image.height,
                    (x2 - x1) / image.width, (y2 - y1) / image.height))
                if line["legible"]:
                    relative_crop = "ocr/{}/{}_{}.png".format(split, sample_id, number)
                    crop_path = prepared / relative_crop
                    crop_path.parent.mkdir(parents=True, exist_ok=True)
                    crop_box(image, line["bbox"]).save(crop_path)
                    crop_lists[split].append(relative_crop + "\t" + line["text"])
        label_output.write_text("\n".join(labels) + "\n", encoding="utf-8")
    for split, values in crop_lists.items():
        if not values:
            raise ValueError("No legible OCR crops in " + split)
        (prepared / ("ocr_" + split + ".txt")).write_text("\n".join(values) + "\n", encoding="utf-8")
    detector_data = {"path": prepared.as_posix(), "train": "images/train", "val": "images/val", "names": {0: "text_line"}}
    (prepared / "data.yaml").write_text(yaml.safe_dump(detector_data, allow_unicode=True), encoding="utf-8")
    ocr_options = config["ocr"]
    global_options = base_ocr["Global"]
    global_options.update({"use_gpu": ocr_device.startswith("gpu"), "distributed": False,
        "seed": config["seed"], "epoch_num": ocr_options["epochs"],
        "pretrained_model": native_path(root / ocr_options["pretrained"]), "checkpoints": None,
        "save_model_dir": native_path(output / "ocr"), "save_epoch_step": 1000,
        "eval_batch_step": [0, max(1, math.ceil(len(crop_lists["train"]) / ocr_options["batch"]))],
        "character_dict_path": native_path(dictionary_path), "max_text_length": ocr_options["max_text_length"],
        "use_visualdl": False, "save_inference_dir": native_path(output / "ocr_inference")})
    base_ocr["Optimizer"]["lr"].update({"learning_rate": ocr_options["learning_rate"], "warmup_epoch": 3})
    for head in base_ocr["Architecture"]["Head"]["head_list"]:
        if "NRTRHead" in head:
            head["NRTRHead"]["max_text_length"] = ocr_options["max_text_length"]
    for split, section in (("train", "Train"), ("val", "Eval")):
        dataset = base_ocr[section]["dataset"]
        dataset.update({"name": "SimpleDataSet", "data_dir": native_path(prepared),
                        "label_file_list": [native_path(prepared / ("ocr_" + split + ".txt"))], "ratio_list": [1.0]})
        dataset.pop("ext_op_transform_idx", None)
        transforms = [{"DecodeImage": {"img_mode": "BGR", "channel_first": False}}]
        if split == "train":
            transforms.append({"RecAug": None})
        transforms.extend([{"MultiLabelEncode": {"gtc_encode": "NRTRLabelEncode"}},
                           {"RecResizeImg": {"image_shape": ocr_options["image_shape"]}},
                           {"KeepKeys": {"keep_keys": ["image", "label_ctc", "label_gtc", "length", "valid_ratio"]}}])
        dataset["transforms"] = transforms
        base_ocr[section].pop("sampler", None)
        base_ocr[section]["loader"].update({"batch_size_per_card": ocr_options["batch"],
            "num_workers": ocr_options["workers"], "drop_last": False, "shuffle": split == "train"})
    (output / "ocr_train.yaml").write_text(yaml.safe_dump(base_ocr, allow_unicode=True, sort_keys=False), encoding="utf-8")
    frozen_dependencies = subprocess.check_output([sys.executable, "-m", "pip", "freeze"], encoding="utf-8")
    (output / "requirements.lock.txt").write_text(frozen_dependencies, encoding="utf-8")
    run = {"schema_version": "receipt-run-v1", "model_version": "R0" if branch == "R0" else branch + str(round_number),
           "branch": branch, "round": round_number, "created_at": utc_now(), "status": "prepared",
           "dataset_version": metadata["dataset_version"], "source_revision": metadata["source_revision"],
           "snapshot_sha256": sha256_file(snapshot_path),
           "manifest_sha256": sha256_file(local_file(snapshot_path.parent, metadata["samples_file"])),
           "train_image_count": sum(r["usage"] == "train" for r in rows),
           "train_crop_count": len(crop_lists["train"]), "validation_crop_count": len(crop_lists["val"]),
           "validation_sha256": split_fingerprint(rows, "val"), "locked_test_sha256": lock["locked_test_sha256"],
           "training_config_sha256": lock["training_config_sha256"], "protocol_sha256": lock["protocol_sha256"],
           "initial_weights": lock["initial_weights"], "selection_sha256": [sha256_file(p) for p in selections],
           "detector_device": detector_device, "ocr_device": ocr_device, "config": config, **current_code}
    run["python_version"] = platform.python_version()
    run["platform"] = platform.platform()
    run["requirements_lock_sha256"] = sha256_file(output / "requirements.lock.txt")
    write_json(output / "run.json", run)
    return run


def _run_logged(command, cwd, log_path, environment=None):
    with Path(log_path).open("w", encoding="utf-8") as log:
        log.write("COMMAND: " + subprocess.list2cmdline(command) + "\n")
        with subprocess.Popen(command, cwd=cwd, env=environment, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace") as process:
            for line in process.stdout:
                log.write(line)
                log.flush()
                print(line, end="", flush=True)
            if process.wait():
                raise RuntimeError("Training command failed. See " + str(log_path))


def execute_training(output, root):
    import torch
    from ultralytics import YOLO

    output, root = Path(output).resolve(), Path(root).resolve()
    run = read_json(output / "run.json")
    if run["status"] != "prepared":
        raise ValueError("Only a fresh prepared run can be trained; no resume/branch warm-start.")
    config = run["config"]
    cpu_threads = config["training_runtime"].get("cpu_threads", 4)
    torch.set_num_threads(cpu_threads)
    run["status"] = "training"
    run["training_stage"] = "detector"
    run["stage_started_at"] = utc_now()
    write_json(output / "run.json", run, overwrite=True)
    try:
        # A new model is created from the SAME base checkpoint for every round.
        detector = YOLO(str(root / config["detector"]["pretrained"]), task="detect")
        options = {k: v for k, v in config["detector"].items() if k != "pretrained"}
        detector.train(data=str(output / "prepared" / "data.yaml"), device=run["detector_device"],
                       project=str(output), name="detector", exist_ok=False, seed=config["seed"],
                       plots=True, **options)
        run["training_stage"] = "ocr"
        run["stage_started_at"] = utc_now()
        write_json(output / "run.json", run, overwrite=True)
        ocr_root = root / config["ocr"]["source_dir"]
        process_environment = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
                                   OMP_NUM_THREADS=str(cpu_threads), MKL_NUM_THREADS=str(cpu_threads))
        if run["ocr_device"].startswith("gpu"):
            process_environment["CUDA_VISIBLE_DEVICES"] = run["ocr_device"].split(":")[-1] if ":" in run["ocr_device"] else "0"
        _run_logged([sys.executable, "tools/train.py", "-c", str(output / "ocr_train.yaml")],
                    native_path(ocr_root), output / "ocr_train.log", process_environment)
        best_ocr = output / "ocr" / "best_accuracy.pdparams"
        best_detector = output / "detector" / "weights" / "best.pt"
        if not best_ocr.is_file() or not best_detector.is_file():
            raise RuntimeError("Both fine-tuned checkpoints are required; no pretrained fallback.")
        run["training_stage"] = "ocr_export"
        run["stage_started_at"] = utc_now()
        write_json(output / "run.json", run, overwrite=True)
        _run_logged([sys.executable, "tools/export_model.py", "-c", str(output / "ocr_train.yaml"), "-o",
                     "Global.pretrained_model=" + native_path(best_ocr),
                     "Global.save_inference_dir=" + native_path(output / "ocr_inference")],
                    native_path(ocr_root), output / "ocr_export.log", process_environment)
        run["status"] = "trained"
        run["training_stage"] = "completed"
        run["trained_at"] = utc_now()
        run["yolo_weight_sha256"] = sha256_file(best_detector)
        run["ocr_weight_sha256"] = sha256_file(best_ocr)
    except Exception as error:
        run["status"] = "failed"
        run["failed_stage"] = run.get("training_stage")
        run["error_type"] = type(error).__name__
        run["error"] = str(error)
        raise
    finally:
        write_json(output / "run.json", run, overwrite=True)
    return run
