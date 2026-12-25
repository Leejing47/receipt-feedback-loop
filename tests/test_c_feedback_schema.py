"""B accepts C's extra metadata but requires actual independent feedback events."""

import copy

import pytest

from receipt_b.io import write_jsonl
from receipt_b.selection import freeze_selection


def c_events(protocol, count):
    return [{"feedback_id": f"C-f-{index}", "prediction_id": f"C-p-{index}",
             "idempotency_key": f"C-k-{index}", "sample_id": row["sample_id"],
             "model_version": "R0", "image_sha256": row["image_sha256"],
             "protocol_sha256": protocol["protocol_sha256"], "deployment_id": "C-deployment",
             "error_type": "wrong_text", "corrected_text": "synthetic correction",
             "created_at": "2026-12-25T00:00:00+00:00", "correct": False,
             "report_count": 1, "duplicate_count": 0, "review_status": "pending", "label_studio_task_id": None}
            for index, row in enumerate(protocol["pool"][:count])]


def test_c_extra_fields_are_accepted_without_counting_retry_metadata(protocol, tmp_path):
    events = c_events(protocol, 20)
    events[0].update({"report_count": 100, "duplicate_count": 200})
    path = tmp_path / "events.jsonl"
    write_jsonl(path, events)
    selected = freeze_selection(protocol, "FB", 1, [], tmp_path / "selection.json", events=path)
    assert len(selected["selected_ids"]) == 20
    assert selected["reasons"][events[0]["sample_id"]]["independent_event_count"] == 1


def test_integration_feedback_without_a_protocol_is_rejected(protocol, tmp_path):
    events = c_events(protocol, 20)
    events[0]["protocol_sha256"] = None
    path = tmp_path / "integration.jsonl"
    write_jsonl(path, events)
    with pytest.raises(ValueError, match="protocol_sha256"):
        freeze_selection(protocol, "FB", 1, [], tmp_path / "selection.json", events=path)


def test_raw_independent_reports_affect_selection_but_aggregate_counts_do_not(protocol, tmp_path):
    events = c_events(protocol, 21)
    last = events[-1]["sample_id"]
    events[-1]["report_count"] = 2
    aggregate = tmp_path / "aggregate.jsonl"
    write_jsonl(aggregate, events)
    queue_selection = freeze_selection(protocol, "FB", 1, [], tmp_path / "queue_selection.json", events=aggregate)
    assert last not in queue_selection["selected_ids"]
    second_report = copy.deepcopy(events[-1])
    second_report.update({"feedback_id": "independent-second-report", "idempotency_key": "different-request-key"})
    raw = tmp_path / "raw.jsonl"
    write_jsonl(raw, events + [second_report, copy.deepcopy(second_report)])
    raw_selection = freeze_selection(protocol, "FB", 1, [], tmp_path / "raw_selection.json", events=raw)
    assert raw_selection["selected_ids"][0] == last
    assert raw_selection["reasons"][last]["independent_event_count"] == 2
