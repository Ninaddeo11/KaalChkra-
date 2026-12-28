"""Outbound incident webhooks.

The target comes only from the environment (WEBHOOK_URL), never from the API,
so the UI cannot be used to make the server call arbitrary hosts. Deliveries
run on one background thread so ingest never waits on a slow receiver.

Each request carries:
  X-Kaalchakra-Event      incident.created, incident.escalated,
                          incident.case_updated or webhook.test
  X-Kaalchakra-Delivery   a unique id, for receiver-side de-duplication
  X-Kaalchakra-Timestamp  Unix seconds
  X-Kaalchakra-Signature  sha256=HMAC(WEBHOOK_SECRET, "<timestamp>.<body>"),
                          sent only when WEBHOOK_SECRET is set

The body has a top-level "text" line, so Slack and Teams incoming webhooks
can display it as is. It holds incident scores, technique IDs and case state
only: no event attributes, entity identifiers or raw evidence.
"""

import hashlib
import hmac
import json
import logging
import os
import queue
import threading
import time
from collections import deque
from datetime import UTC, datetime
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from .db import hosted
from .security import demo

RANK = ["Low", "Medium", "High", "Critical"]
url = os.getenv("WEBHOOK_URL", "").strip()
secret = os.getenv("WEBHOOK_SECRET", "")
band = os.getenv("WEBHOOK_BAND", "High")
link = os.getenv("PUBLIC_URL", "").rstrip("/")
backoff = [1.0, 4.0, 16.0]
deliveries: deque = deque(maxlen=50)
jobs: queue.Queue = queue.Queue()
client = httpx.Client(timeout=5, follow_redirects=False)
log = logging.getLogger("kaalchakra.webhook")
_worker: threading.Thread | None = None
_start = threading.Lock()

if band not in RANK:
    raise RuntimeError("WEBHOOK_BAND must be one of " + ", ".join(RANK))
if url:
    scheme = urlsplit(url).scheme
    if scheme not in {"http", "https"} or not urlsplit(url).hostname:
        raise RuntimeError("WEBHOOK_URL must be an http(s) URL")
    if scheme == "http" and (hosted or not demo):
        raise RuntimeError("Use an https WEBHOOK_URL outside local demo mode")


def masked():
    if not url:
        return ""
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.hostname}/…"


def due(inc, case):
    """The alert an incident needs now, if any: first crossing of the
    configured band, then each later rise in band."""
    if not url or RANK.index(inc["band"]) < RANK.index(band):
        return None
    sent = case.get("notified")
    if sent is None:
        return "incident.created"
    if RANK.index(inc["band"]) > RANK.index(sent):
        return "incident.escalated"
    return None


def payload(kind, inc=None, by=""):
    body: dict = dict(id=str(uuid4()), type=kind, sent=datetime.now(UTC).isoformat())
    if inc is None:
        body["text"] = "KAALCHAKRA webhook test: delivery is working."
        return body
    case = inc.get("case") or {}
    body["incident"] = dict(
        id=inc["id"],
        title=inc["title"],
        band=inc["band"],
        risk=round(inc["risk"], 1),
        confidence=round(inc["confidence"], 1),
        status=inc["status"],
        created=inc["created"],
        updated=inc["updated"],
        events=len(inc["events"]),
        attack=[t["id"] for t in inc.get("attack", [])],
        case=dict(
            state=case.get("state"),
            owner=case.get("owner") or None,
            verdict=case.get("verdict"),
        ),
    )
    if link:
        body["link"] = f"{link}/app/incidents/{inc['id']}"
    verb = {
        "incident.created": "new incident",
        "incident.escalated": "escalated to " + inc["band"],
        "incident.case_updated": f"case {case.get('state')} by {by}",
    }[kind]
    body["text"] = (
        f"[{inc['band']}] {inc['id']} {inc['title']}: {verb}, "
        f"risk {inc['risk']:.1f}, confidence {inc['confidence']:.1f}%"
        + (
            " · " + ", ".join(body["incident"]["attack"])
            if body["incident"]["attack"]
            else ""
        )
        + (f" {body['link']}" if link else "")
    )
    return body


def send(kind, inc=None, by=""):
    """Queue one delivery. Returns its id, or "" when webhooks are off."""
    global _worker
    if not url:
        return ""
    body = payload(kind, inc, by)
    with _start:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_run, name="webhooks", daemon=True)
            _worker.start()
    jobs.put(body)
    return body["id"]


def _run():
    while True:
        body = jobs.get()
        try:
            deliver(body)
        except Exception as exc:  # never let one bad delivery stop the worker
            log.error("webhook_failed error=%s", type(exc).__name__)
        finally:
            jobs.task_done()


def deliver(body):
    data = json.dumps(body, separators=(",", ":"))
    attempts, result, ok = 0, "", False
    for wait in [0.0, *backoff]:
        time.sleep(wait)
        attempts += 1
        ts = str(int(time.time()))
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "Kaalchakra-Webhook/1",
            "X-Kaalchakra-Event": body["type"],
            "X-Kaalchakra-Delivery": body["id"],
            "X-Kaalchakra-Timestamp": ts,
        }
        if secret:
            mac = hmac.new(secret.encode(), f"{ts}.{data}".encode(), hashlib.sha256)
            headers["X-Kaalchakra-Signature"] = "sha256=" + mac.hexdigest()
        try:
            res = client.post(url, content=data, headers=headers)
            result, ok = str(res.status_code), res.is_success
            # Retry only what may succeed later: rate limits and server errors.
            if ok or (res.status_code < 500 and res.status_code != 429):
                break
        except httpx.HTTPError as exc:
            result = type(exc).__name__
    deliveries.appendleft(
        dict(
            id=body["id"],
            type=body["type"],
            incident=(body.get("incident") or {}).get("id", ""),
            at=datetime.now(UTC).isoformat(),
            result=result,
            attempts=attempts,
            ok=ok,
        )
    )
    log.info("webhook type=%s result=%s attempts=%d", body["type"], result, attempts)


def status():
    return dict(
        enabled=bool(url),
        target=masked(),
        band=band,
        signed=bool(secret),
        pending=jobs.unfinished_tasks,
        recent=list(deliveries),
    )


def flush():
    """Wait until every queued delivery has finished (tests and shutdown)."""
    jobs.join()
