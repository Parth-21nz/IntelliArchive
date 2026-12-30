"""Delivery state transitions without contacting a live queue."""
import time
from contextlib import contextmanager

import pytest

from app import worker


@pytest.mark.parametrize("scenario", ["malformed", "stale", "busy", "success", "retry", "archive", "lost_lease"])
def test_queue_delivery(scenario, monkeypatch):
    owner, doc, queue_id = "a" * 32, "b" * 32, 7
    calls = []
    message = dict(msg_id=queue_id, read_ct=3 if scenario == "archive" else 1,
                   message={} if scenario == "malformed" else dict(document_id=doc, owner=owner))
    current = dict(status="processing" if scenario == "busy" else "queued", lease_until=time.time()+60,
                   queue_message_id=8 if scenario == "stale" else queue_id)
    class Result:
        def __init__(self, value=None): self.value = value
        def fetchone(self): return self.value
    class DB:
        def execute(self, sql, params=()):
            calls.append((sql, params))
            if "next_document_job" in sql: return Result(message)
            if "SELECT status,lease_until" in sql: return Result(current)
            if "SELECT status,queue_message_id FROM" in sql: return Result(dict(status="processing" if scenario == "lost_lease" else "ready", queue_message_id=queue_id))
            return Result()
    @contextmanager
    def connection(**kwargs): yield DB()
    monkeypatch.setattr(worker, "connect", connection)
    processed = []
    def process(*args):
        processed.append(args)
        if scenario in {"retry", "archive"}: raise worker.IngestionFailure("temporary")
        return True
    monkeypatch.setattr(worker, "process_one", process)
    assert worker.cloud_message()
    if scenario in {"malformed", "stale", "busy"}: assert not processed
    else: assert processed == [(doc, owner, queue_id)]
    actions = [(sql, params) for sql, params in calls if "finish_document_job" in sql or "touch_document_job" in sql]
    expected = {
        "malformed": ("finish_document_job(?,true)", (7,)),
        "stale": ("finish_document_job(?,false)", (7,)),
        "busy": ("touch_document_job(?,120)", (7,)),
        "success": ("finish_document_job(?,false)", (7,)),
        "retry": ("touch_document_job(?,?)", (7,20)),
        "archive": ("finish_document_job(?,true)", (7,)),
        "lost_lease": ("touch_document_job(?,60)", (7,)),
    }[scenario]
    assert any(expected[0] in sql and params == expected[1] for sql, params in actions)
