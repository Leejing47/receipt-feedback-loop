"""Freeze budgets, validation identity and shared initial weights before training."""

from pathlib import Path

from .dataset import row_fingerprint, split_fingerprint, validate_snapshot
from .io import digest, finite_number, git_state, read_json, sha256_file, utc_now, write_json


def verify_lock(lock):
    unsigned = {k: v for k, v in lock.items() if k != "protocol_sha256"}
    if lock.get("protocol_sha256") != digest(unsigned):
        raise ValueError("Protocol content changed after freezing.")


def freeze(config_path, snapshot_path, output, project_root):
    config = read_json(config_path)
    signoff = config.get("signoff", {})
    if any(not isinstance(signoff.get(role), str) or not signoff[role].strip() for role in ("A", "B", "C")):
        raise ValueError("Fill signoff A/B/C with the actual agreed names/dates before freezing.")
    gates = config["deployment_gate"]
    for key in ("yolo_map50_min", "ocr_line_accuracy_min", "end_to_end_accuracy_min", "total_amount_accuracy_min"):
        finite_number(gates.get(key), key, 0, 1)
    finite_number(gates.get("latency_p95_ms_max"), "latency_p95_ms_max", 0.001)
    if config["strategy_branch"] not in {"FB", "UC"}:
        raise ValueError("strategy_branch must be FB (real feedback) or UC (uncertainty).")
    metadata, rows = validate_snapshot(snapshot_path)
    expected = {"train": config["initial_train_count"], "val": config["validation_count"],
                "pool": config["initial_pool_count"]}
    for split, count in expected.items():
        if sum(r["usage"] == split for r in rows) != count:
            raise ValueError("Initial split count is incorrect: " + split)
    if expected["train"] + expected["val"] > 30:
        raise ValueError("Cold start exceeds 30 receipts.")
    if config["rounds"] != 3 or config["round_budget"] != 20:
        raise ValueError("Course protocol requires three rounds of 20 images per branch.")
    if config["inference"]["match_iou"] != 0.5:
        raise ValueError("AP50 and frozen line matching require IoU=0.5.")
    root = Path(project_root).resolve()
    initial_weights = {name: sha256_file(root / config[name]["pretrained"])
                       for name in ("detector", "ocr")}
    state = git_state(root)
    if state["code_dirty"]:
        raise ValueError("Commit the agreed code/configuration before freezing the experiment.")
    lock = {"schema_version": "receipt-protocol-v1", "created_at": utc_now(),
            "config": config, "training_config_sha256": digest(config),
            "initial_weights": initial_weights, "source_revision": metadata["source_revision"],
            "label_schema_version": metadata["label_schema_version"],
            "base_dataset_version": metadata["dataset_version"],
            "locked_test_sha256": metadata["locked_test_sha256"],
            "validation_sha256": split_fingerprint(rows, "val"),
            "validation": [row_fingerprint(r) for r in rows if r["usage"] == "val"],
            "initial_train": [row_fingerprint(r) for r in rows if r["usage"] == "train"],
            "pool": [row_fingerprint(r) for r in rows if r["usage"] == "pool"], **state}
    lock["protocol_sha256"] = digest(lock)
    write_json(output, lock)
    return lock


def verify_training_snapshot(snapshot_path, lock, branch, round_number, selections):
    verify_lock(lock)
    config = lock["config"]
    if branch == "R0" and round_number != 0 or branch != "R0" and round_number not in range(1, 4):
        raise ValueError("Use R0/round 0 or FB|UC|RD/round 1..3.")
    if branch not in {"R0", "RD", config["strategy_branch"]}:
        raise ValueError("Branch does not match the frozen strategy.")
    metadata, rows = validate_snapshot(snapshot_path)
    if metadata["source_revision"] != lock["source_revision"] or metadata["locked_test_sha256"] != lock["locked_test_sha256"]:
        raise ValueError("Data source revision or test lock changed.")
    if split_fingerprint(rows, "val") != lock["validation_sha256"]:
        raise ValueError("Validation samples/images/labels changed.")
    initial = {r["sample_id"]: r for r in lock["initial_train"]}
    pool = {r["sample_id"]: r for r in lock["pool"]}
    selected = selection_history(selections, lock, branch, round_number)
    train = {r["sample_id"]: r for r in rows if r["usage"] == "train"}
    if set(train) != set(initial) | selected:
        raise ValueError("Training IDs differ from initial 24 plus the frozen branch selections.")
    if len(train) != config["initial_train_count"] + config["round_budget"] * round_number:
        raise ValueError("Training budget mismatch.")
    remaining = {r["sample_id"]: r for r in rows if r["usage"] == "pool"}
    if set(remaining) != set(pool) - selected:
        raise ValueError("Remaining candidate pool differs from the frozen initial pool minus selections.")
    for sample_id, row in remaining.items():
        if any(row.get(k) != pool[sample_id].get(k) for k in ("group_id", "image_sha256", "source", "original_split")):
            raise ValueError("Remaining candidate image identity changed: " + sample_id)
    for sample_id, row in train.items():
        old = initial.get(sample_id) or pool.get(sample_id)
        if old is None or any(row.get(k) != old.get(k) for k in
                              ("group_id", "image_sha256", "source", "original_split")):
            raise ValueError("Training image identity changed: " + sample_id)
        if sample_id in initial and row["annotation_sha256"] != old["annotation_sha256"]:
            raise ValueError("Cold-start truth changed: " + sample_id)
    return metadata, rows


def selection_history(paths, lock, branch, rounds):
    if len(paths) != rounds:
        raise ValueError("Provide every prior selection file, exactly one per round.")
    selected, previous_hashes = set(), []
    pool_ids = {r["sample_id"] for r in lock["pool"]}
    for number, path in enumerate(paths, 1):
        item = read_json(path)
        if (item.get("branch"), item.get("round"), item.get("protocol_sha256")) != (branch, number, lock["protocol_sha256"]):
            raise ValueError("Selection belongs to another branch/round/protocol.")
        if item.get("previous_selection_sha256") != previous_hashes:
            raise ValueError("Selection history was replaced or reordered.")
        ids = item.get("selected_ids", [])
        if len(ids) != lock["config"]["round_budget"] or len(set(ids)) != len(ids):
            raise ValueError("Selection must contain 20 distinct samples.")
        if not set(ids) <= pool_ids or selected.intersection(ids):
            raise ValueError("Selection repeats a sample or uses a sample outside the candidate pool.")
        selected.update(ids)
        previous_hashes.append(sha256_file(path))
    return selected
