"""Local, bounded timings shared by the API and worker. Never store request bodies."""
import json
import logging
import sqlite3
import time
from contextlib import closing
from contextvars import ContextVar

from .config import settings


class Timing:
    def __init__(self, stage):
        self.stage = stage
        self.last = time.perf_counter()
        self.parts = {}
        self.owner = None
        self.provider = None

    def switch(self, stage):
        now = time.perf_counter()
        elapsed = (now - self.last) * 1000
        self.parts[self.stage] = self.parts.get(self.stage, 0) + elapsed
        self.last, self.stage = now, stage

    def finish(self, operation, failed):
        self.switch(None)
        sample = dict(operation=operation, failed=failed, provider=self.provider,
                      at=int(time.time() * 1000),
                      parts={k: round(v, 2) for k, v in self.parts.items()})
        samples(self.owner, sample)


current = ContextVar("timing", default=None)


def stage(name):
    timing = current.get()
    if timing:
        timing.switch(name)


def samples(owner, sample=None):
    try:
        settings.data_dir.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(settings.data_dir / "performance.db", timeout=.05)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS samples (id INTEGER PRIMARY KEY, owner TEXT, payload TEXT)")
            db.execute("CREATE INDEX IF NOT EXISTS by_owner ON samples(owner,id)")
            if sample is None:
                return [json.loads(row[0]) for row in db.execute(
                    "SELECT payload FROM samples WHERE owner=? ORDER BY id DESC LIMIT 200", (owner,))]
            db.execute("INSERT INTO samples(owner,payload) VALUES (?,?)", (owner, json.dumps(sample)))
            db.execute("""DELETE FROM samples WHERE owner=? AND id <=
                (SELECT id FROM samples WHERE owner=? ORDER BY id DESC LIMIT 1 OFFSET 200)""", (owner, owner))
    except (sqlite3.Error, OSError, ValueError):
        logging.getLogger(__name__).warning("Local performance history unavailable")
        return None
