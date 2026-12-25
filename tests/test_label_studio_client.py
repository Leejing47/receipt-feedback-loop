from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from service.label_studio import LabelStudioClient


class FakeLabelStudioServer:
    """Simulates Label Studio 1.22 public REST endpoints used by the client."""

    def __init__(self) -> None:
        self.mode = "ok"
        self.tasks: list[dict] = []
        self.import_requests: list[dict] = []
        self.predictions: list[dict] = []
        self.next_id = 500
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:  # keep test output quiet
                return

            def _send(self, status: int, body) -> None:
                raw = json.dumps(body).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self) -> None:
                parsed = urlparse(self.path)
                assert self.headers.get("Authorization") == "Token test-token"
                if parsed.path == "/api/projects/4/tasks":
                    query = parse_qs(parsed.query)
                    page = int(query.get("page", ["1"])[0])
                    size = int(query.get("page_size", ["100"])[0])
                    start = (page - 1) * size
                    self._send(200, outer.tasks[start:start + size])
                    return
                self._send(404, {"detail": "not found"})

            def do_POST(self) -> None:
                parsed = urlparse(self.path)
                assert self.headers.get("Authorization") == "Token test-token"
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if parsed.path == "/api/projects/4/import":
                    query = parse_qs(parsed.query)
                    outer.import_requests.append({"query": query, "body": body})
                    task = {"id": outer.next_id, "data": body[0].get("data", {})}
                    outer.next_id += 1
                    mode = outer.mode
                    if mode == "lost_response":
                        # Task is created but the response is lost before reaching the client.
                        outer.tasks.append(task)
                        self.close_connection = True
                        return
                    if mode == "zero":
                        self._send(200, {"task_count": 0, "task_ids": []})
                        return
                    outer.tasks.append(task)
                    if mode == "ok":
                        self._send(200, {"task_count": 1, "task_ids": [task["id"]]})
                    elif mode == "no_ids":
                        self._send(200, {"task_count": 1})
                    elif mode == "empty_ids":
                        self._send(200, {"task_count": 1, "task_ids": []})
                    elif mode == "multi_ids":
                        self._send(200, {"task_count": 2, "task_ids": [task["id"], task["id"] + 1]})
                    elif mode == "legacy_list":
                        self._send(200, [{"id": task["id"], "data": task["data"]}])
                    else:
                        self._send(500, {"detail": "unknown mode"})
                    return
                if parsed.path == "/api/predictions":
                    outer.predictions.append(body)
                    self._send(201, {"id": len(outer.predictions), "task": body["task"]})
                    return
                self._send(404, {"detail": "not found"})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"

    def client(self) -> LabelStudioClient:
        return LabelStudioClient(base_url=self.base_url, token="test-token", project_id="4", timeout=5.0)

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture()
def fake_ls():
    server = FakeLabelStudioServer()
    try:
        yield server
    finally:
        server.close()


def _payload(feedback_id: str = "fb-1") -> dict:
    return {"data": {"feedback_id": feedback_id, "prediction_id": "pred-1",
                     "sample_id": "cord_train_0009", "error_type": "wrong_text",
                     "corrected_text": "25000", "image": "http://example.invalid/uploads/a.png"}}


def test_import_requests_return_task_ids_and_attaches_prediction(fake_ls: FakeLabelStudioServer) -> None:
    client = fake_ls.client()
    task_id = client.create_task(_payload())
    assert task_id == "500"
    request = fake_ls.import_requests[0]
    assert request["query"].get("return_task_ids") == ["true"]
    assert request["body"][0]["data"]["feedback_id"] == "fb-1"

    created = client.create_prediction(task_id, {"result": [{"type": "rectangle"}], "score": 0.5})
    assert created["task"] == 500
    assert fake_ls.predictions[0]["task"] == 500


def test_existing_task_is_reused_instead_of_creating_duplicate(fake_ls: FakeLabelStudioServer) -> None:
    fake_ls.tasks.append({"id": 700, "data": {"feedback_id": "fb-existing"}})
    client = fake_ls.client()
    assert client.create_task(_payload("fb-existing")) == "700"
    assert fake_ls.import_requests == []


def test_missing_task_ids_are_reconciled_by_feedback_id(fake_ls: FakeLabelStudioServer) -> None:
    fake_ls.mode = "no_ids"
    client = fake_ls.client()
    task_id = client.create_task(_payload("fb-no-ids"))
    assert task_id == "500"
    assert len(fake_ls.import_requests) == 1
    assert len(fake_ls.tasks) == 1

    fake_ls.mode = "empty_ids"
    second = client.create_task(_payload("fb-empty-ids"))
    assert second == "501"
    assert len(fake_ls.tasks) == 2


def test_lost_response_does_not_duplicate_on_retry(fake_ls: FakeLabelStudioServer) -> None:
    fake_ls.mode = "lost_response"
    client = fake_ls.client()
    task_id = client.create_task(_payload("fb-lost"))
    assert task_id == "500"
    assert len(fake_ls.import_requests) == 1
    assert len(fake_ls.tasks) == 1

    # The caller retries (e.g. after a 503): the existing task is found before importing again.
    again = client.create_task(_payload("fb-lost"))
    assert again == "500"
    assert len(fake_ls.import_requests) == 1
    assert len(fake_ls.tasks) == 1


def test_zero_or_multiple_imported_tasks_raise(fake_ls: FakeLabelStudioServer) -> None:
    client = fake_ls.client()
    fake_ls.mode = "zero"
    with pytest.raises(RuntimeError, match="task_count=0"):
        client.create_task(_payload("fb-zero"))
    fake_ls.mode = "multi_ids"
    with pytest.raises(RuntimeError, match="task_count=2"):
        client.create_task(_payload("fb-multi"))


def test_legacy_list_response_still_supported(fake_ls: FakeLabelStudioServer) -> None:
    fake_ls.mode = "legacy_list"
    assert fake_ls.client().create_task(_payload("fb-legacy")) == "500"