import copy

import pytest

from receipt_b.io import digest, write_jsonl
from receipt_b.selection import freeze_selection


def feedback(protocol, ids, count=20):
    images = {row["sample_id"]: row["image_sha256"] for row in protocol["pool"]}
    return [{"feedback_id": "f-" + str(n), "prediction_id": "p-" + str(n),
             "idempotency_key": "k-" + str(n), "sample_id": sample_id,
             "model_version": "R0", "error_type": "wrong_text", "created_at": "2026-12-23T10:00:00Z",
             "image_sha256": images[sample_id], "protocol_sha256": protocol["protocol_sha256"]}
            for n, sample_id in enumerate(ids[:count])]


def test_random_reproducible_and_no_within_branch_repeats(protocol, tmp_path):
    first_path = tmp_path / "rd1.json"
    first = freeze_selection(protocol, "RD", 1, [], first_path)
    repeated = freeze_selection(protocol, "RD", 1, [], tmp_path / "repeat.json")
    second = freeze_selection(protocol, "RD", 2, [first_path], tmp_path / "rd2.json")
    third = freeze_selection(protocol, "RD", 3, [first_path, tmp_path / "rd2.json"], tmp_path / "rd3.json")
    assert first["selected_ids"] == repeated["selected_ids"]
    assert all(len(item["selected_ids"]) == 20 for item in (first, second, third))
    assert len(set(first["selected_ids"] + second["selected_ids"] + third["selected_ids"])) == 60


def test_history_cannot_skip_a_round(protocol, tmp_path):
    with pytest.raises(ValueError, match="every prior selection"):
        freeze_selection(protocol, "RD", 2, [], tmp_path / "invalid.json")


def test_branches_may_overlap_but_cannot_share_selection_history(protocol, tmp_path):
    rd_path = tmp_path / "SYNTHETIC_rd1.json"
    rd = freeze_selection(protocol, "RD", 1, [], rd_path)
    events_path = tmp_path / "SYNTHETIC_feedback.jsonl"
    write_jsonl(events_path, feedback(protocol, rd["selected_ids"]))
    fb_path = tmp_path / "SYNTHETIC_fb1.json"
    fb = freeze_selection(protocol, "FB", 1, [], fb_path, events=events_path)
    assert set(fb["selected_ids"]) == set(rd["selected_ids"])
    with pytest.raises(ValueError, match="another branch"):
        freeze_selection(protocol, "RD", 2, [fb_path], tmp_path / "invalid.json")


def test_feedback_must_be_real_and_sufficient(protocol, tmp_path):
    with pytest.raises(ValueError, match="real, traceable"):
        freeze_selection(protocol, "FB", 1, [], tmp_path / "invalid.json")
    events = feedback(protocol, [row["sample_id"] for row in protocol["pool"]], count=1) * 25
    write_jsonl(tmp_path / "events.jsonl", events)
    with pytest.raises(ValueError, match="Fewer than 20"):
        freeze_selection(protocol, "FB", 1, [], tmp_path / "invalid.json", events=tmp_path / "events.jsonl")


def test_feedback_priority_and_idempotency(protocol, tmp_path):
    ids = [row["sample_id"] for row in protocol["pool"]]
    events = feedback(protocol, ids, count=21)
    events[-1]["error_type"] = "total_amount"
    events += [copy.deepcopy(events[0])] * 10
    write_jsonl(tmp_path / "events.jsonl", events)
    selection = freeze_selection(protocol, "FB", 1, [], tmp_path / "fb1.json", events=tmp_path / "events.jsonl")
    assert selection["selected_ids"][0] == ids[20]
    assert selection["reasons"][ids[0]]["independent_event_count"] == 1


def test_stale_feedback_is_rejected(protocol, tmp_path):
    events = feedback(protocol, [row["sample_id"] for row in protocol["pool"]])
    events[0]["model_version"] = "FB1"
    write_jsonl(tmp_path / "events.jsonl", events)
    with pytest.raises(ValueError, match="stale"):
        freeze_selection(protocol, "FB", 1, [], tmp_path / "invalid.json", events=tmp_path / "events.jsonl")


def test_uncertainty_requires_every_remaining_candidate(protocol, tmp_path):
    protocol = copy.deepcopy(protocol)
    protocol["config"]["strategy_branch"] = "UC"
    protocol["protocol_sha256"] = digest({k: v for k, v in protocol.items() if k != "protocol_sha256"})
    predictions = [{"sample_id": row["sample_id"], "model_version": "R0", "lines": [],
                    "image_sha256": row["image_sha256"], "protocol_sha256": protocol["protocol_sha256"]}
                   for row in protocol["pool"]]
    write_jsonl(tmp_path / "all.jsonl", predictions)
    result = freeze_selection(protocol, "UC", 1, [], tmp_path / "uc1.json", predictions=tmp_path / "all.jsonl")
    assert len(result["selected_ids"]) == 20
    assert result["reasons"][result["selected_ids"][0]]["strategy"] == "model_uncertainty"
    write_jsonl(tmp_path / "partial.jsonl", predictions[:20])
    with pytest.raises(ValueError, match="every remaining candidate"):
        freeze_selection(protocol, "UC", 1, [], tmp_path / "invalid.json", predictions=tmp_path / "partial.jsonl")
