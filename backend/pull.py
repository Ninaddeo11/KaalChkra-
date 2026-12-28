"""Pull events from configured HTTP sources on a schedule.

Sources are listed in config/sources.yaml. Each one names the environment
variable holding its URL (so the API can never point the server at another
host), a mapping recipe from mappings/, a poll interval and how long its
events stay in the workspace. A source whose URL variable is empty is off.

Each poll downloads the body (at most MAX_BYTES), maps every row with the
same recipes as scripts/feed.py, normalises the valid ones and ingests them.
Events already held are skipped by ID, so a source can safely return an
overlapping window every time. Rows that fail mapping are counted, not
stored. Polling pauses while continuous simulation mode runs, because that
mode prunes the workspace against its own simulated clock.
"""

import io
import logging
import os
import threading
import time
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx

from .db import hosted
from .events import config, normalize
from .feed import load_mapping, mapped
from .security import demo

MAX_BYTES = 10 * 1024 * 1024
log = logging.getLogger("kaalchakra.pull")
client = httpx.Client(timeout=10, follow_redirects=False)


def masked(url):
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname}{':' + str(parts.port) if parts.port else ''}/…"


class Source:
    def __init__(self, spec):
        self.name = spec["name"]
        self.url = os.getenv(spec["url_env"], "").strip()
        self.token = next(
            (os.getenv(k, "") for k in spec.get("token_env", []) if os.getenv(k)), ""
        )
        self.spec = load_mapping(spec["mapping"])
        self.interval = max(5, int(spec.get("interval_seconds", 60)))
        self.retain = timedelta(hours=spec.get("retain_hours", 12))
        self.status: dict = dict(
            name=self.name,
            target=masked(self.url) if self.url else "",
            mapping=self.spec["name"],
            interval_seconds=self.interval,
            retain_hours=self.retain.total_seconds() / 3600,
            state="off" if not self.url else "waiting",
            polls=0,
            last=None,
            accepted=0,
            total_accepted=0,
            rejected=0,
            error="",
        )
        if self.url:
            parts = urlsplit(self.url)
            if parts.scheme not in {"http", "https"} or not parts.hostname:
                raise RuntimeError(f"{spec['url_env']} must be an http(s) URL")
            loopback = parts.hostname in {"127.0.0.1", "localhost", "::1"}
            if parts.scheme == "http" and not loopback and (hosted or not demo):
                raise RuntimeError(f"Use an https {spec['url_env']} outside demo mode")

    def fetch(self):
        headers = {"User-Agent": "Kaalchakra-Pull/1", "Accept": "*/*"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        with client.stream("GET", self.url, headers=headers) as res:
            res.raise_for_status()
            body = b""
            for chunk in res.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ValueError(f"feed body over {MAX_BYTES} bytes")
        return body.decode("utf8")

    def poll(self, state):
        """One fetch and ingest. Returns the number of new events."""
        self.status.update(polls=self.status["polls"] + 1, last=_now())
        if state.live is not None:
            self.status.update(state="paused: continuous mode", accepted=0)
            return 0
        try:
            text = self.fetch()
            cutoff = (datetime.now(UTC) - self.retain).isoformat()
            good, bad = [], 0
            for _, item, problem in mapped(io.StringIO(text), self.spec):
                if item is None:
                    bad += problem.startswith("rejected")
                    continue
                item.attributes.dataset = self.name
                e = normalize(item)
                if e["timestamp"] >= cutoff:  # already past retention: skip
                    good.append(e)
            count = state.ingest(good, expire=(self.name, cutoff))
        except Exception as exc:  # report and keep polling
            self.status.update(state="error", error=type(exc).__name__, accepted=0)
            log.warning("pull_failed source=%s error=%s", self.name, type(exc).__name__)
            return 0
        self.status.update(
            state="ok",
            error="",
            accepted=count,
            total_accepted=self.status["total_accepted"] + count,
            rejected=bad,
        )
        return count


def _now():
    return datetime.now(UTC).isoformat()


sources = [Source(s) for s in config("sources")["sources"]]
_stop = threading.Event()
_thread: threading.Thread | None = None


def _run(state):
    due = {s.name: 0.0 for s in sources if s.url}
    while not _stop.is_set():
        for s in sources:
            if s.url and time.monotonic() >= due[s.name]:
                s.poll(state)
                due[s.name] = time.monotonic() + s.interval
        _stop.wait(1)


def start(state):
    global _thread
    if not any(s.url for s in sources) or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_run, args=(state,), name="pull", daemon=True)
    _thread.start()


def stop():
    _stop.set()
    if _thread:
        _thread.join(timeout=15)


def status():
    return [dict(s.status) for s in sources]
