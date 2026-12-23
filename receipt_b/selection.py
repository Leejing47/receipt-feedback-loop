"""Freeze sample IDs before A reveals their labels. Never silently rename a strategy."""

import random
from collections import defaultdict
from datetime import datetime

from .io import finite_number, read_jsonl, sha256_file, utc_now, write_json
from .protocol import selection_history, verify_lock

ERROR_PRIORITY = {"total_amount": 3, "missing_box": 3, "wrong_box": 2, "wrong_text": 1}


def freeze_selection(lock, branch, round_number, previous, output,
                     events=None, predictions=None, model_version=None):
    verify_lock(lock)
    config = lock["config"]
    if branch not in {config["strategy_branch"], "RD"} or round_number not in range(1, 4):
        raise ValueError("Invalid strategy or round.")
    expected_model = "R0" if round_number == 1 else branch + str(round_number - 1)
    if model_version is not None and model_version != expected_model:
        raise ValueError("Selection predictions must come from the current branch's previous model.")
    used = selection_history(previous, lock, branch, round_number - 1)
    eligible = sorted({r["sample_id"] for r in lock["pool"]} - used)
    pool_images = {row["sample_id"]: row["image_sha256"] for row in lock["pool"]}
    budget = config["round_budget"]
    if len(eligible) < budget:
        raise ValueError("Candidate pool is too small for the round budget.")
    reasons, inputs = {}, {}
    if branch == "RD":
        chosen = random.Random(config["seed"] + round_number).sample(eligible, budget)
        reasons = {key: {"strategy": "random", "seed": config["seed"] + round_number} for key in chosen}
    elif branch == "FB":
        if events is None:
            raise ValueError("FB requires real, traceable user feedback; use UC if unavailable.")
        grouped, event_ids, request_keys = defaultdict(list), set(), set()
        for event in read_jsonl(events):
            for key in ("feedback_id", "prediction_id", "idempotency_key", "sample_id", "model_version", "created_at", "error_type", "image_sha256", "protocol_sha256"):
                if not isinstance(event.get(key), str) or not event[key]:
                    raise ValueError("Missing feedback field: " + key)
            if event["sample_id"] not in eligible:
                continue
            if event["model_version"] != expected_model:
                raise ValueError("Feedback refers to a stale/other-branch model.")
            if event["image_sha256"] != pool_images[event["sample_id"]] or event["protocol_sha256"] != lock["protocol_sha256"]:
                raise ValueError("Feedback image/protocol identity does not match the frozen experiment.")
            if event["error_type"] not in ERROR_PRIORITY:
                raise ValueError("Unknown feedback error type; use the frozen contract.")
            timestamp = datetime.fromisoformat(event["created_at"].replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                raise ValueError("Feedback timestamp must include a timezone.")
            if event["feedback_id"] in event_ids or event["idempotency_key"] in request_keys:
                continue
            event_ids.add(event["feedback_id"])
            request_keys.add(event["idempotency_key"])
            grouped[event["sample_id"]].append(event)
        if len(grouped) < budget:
            raise ValueError("Fewer than 20 distinct eligible feedback samples. Do not fill with invented feedback.")
        def ranking(key):
            entries = grouped[key]
            return (-max(ERROR_PRIORITY[e["error_type"]] for e in entries), -len(entries),
                    min(datetime.fromisoformat(e["created_at"].replace("Z", "+00:00")) for e in entries), key)
        chosen = sorted(grouped, key=ranking)[:budget]
        reasons = {key: {"strategy": "user_feedback", "feedback_ids": [e["feedback_id"] for e in grouped[key]],
                         "error_types": sorted({e["error_type"] for e in grouped[key]}),
                         "independent_event_count": len(grouped[key])} for key in chosen}
        inputs["feedback_sha256"] = sha256_file(events)
    else:
        if predictions is None:
            raise ValueError("UC requires complete candidate predictions.")
        scores = {}
        for prediction in read_jsonl(predictions):
            key = prediction["sample_id"]
            if key not in eligible:
                continue
            if key in scores or prediction.get("model_version") != expected_model:
                raise ValueError("Duplicate candidate prediction or wrong model version.")
            if prediction.get("image_sha256") != pool_images[key] or prediction.get("protocol_sha256") != lock["protocol_sha256"]:
                raise ValueError("Candidate prediction image/protocol identity mismatch.")
            confidence = [min(finite_number(line["det_confidence"], "det_confidence", 0, 1),
                              finite_number(line["rec_confidence"], "rec_confidence", 0, 1))
                          for line in prediction["lines"]]
            scores[key] = 1 - min(confidence) if confidence else 1.0
        if set(scores) != set(eligible):
            raise ValueError("UC must score every remaining candidate, not a selected subset.")
        chosen = sorted(eligible, key=lambda key: (-scores[key], key))[:budget]
        reasons = {key: {"strategy": "model_uncertainty", "uncertainty": scores[key]} for key in chosen}
        inputs["predictions_sha256"] = sha256_file(predictions)
    result = {"schema_version": "receipt-selection-v1", "created_at": utc_now(),
              "protocol_sha256": lock["protocol_sha256"], "branch": branch, "round": round_number,
              "model_version": expected_model, "selected_ids": chosen, "reasons": reasons,
              "previous_selection_sha256": [sha256_file(path) for path in previous], **inputs}
    write_json(output, result)
    return result
