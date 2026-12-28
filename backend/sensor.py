"""A synthetic campus sensor gateway that serves events over HTTP.

GET /sensor/events.jsonl returns, as JSON lines in the native event format,
every synthetic event of the generated campus whose time falls in the last
lookback_minutes of real UTC time. Daily routines are replayed onto today's
date, and every slot_minutes one library scenario (mostly attacks, sometimes
a benign control) is scheduled so that its last event lands a few minutes
into the slot. The feed poller (backend/pull.py) fetches this like any other
source, so the public showcase exercises the same path as a real gateway.

Everything served is synthetic. The endpoint is off unless SENSOR_TOKEN is
set, and every request must send it as a bearer token.
"""

import hmac
import os
import random
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache

from fastapi import APIRouter, HTTPException, Query, Request, Response

from .events import Input
from .scenarios import catalogue
from .scenarios import events as scenario_events
from .simulator import raw_noise

token = os.getenv("SENSOR_TOKEN", "")
slot_minutes = int(os.getenv("SENSOR_SLOT_MINUTES", "45"))
seed = int(os.getenv("SENSOR_SEED", "7"))
CONTROL_SHARE = 0.25
LAND = timedelta(minutes=20)  # where a scenario's last event falls in its slot

router = APIRouter(prefix="/sensor")


@lru_cache(maxsize=3)
def routine(day: date) -> tuple[Input, ...]:
    return tuple(raw_noise(seed * 100_000 + day.toordinal(), 1, day.isoformat()))


def shifted(e: Input, delta: timedelta) -> Input:
    ts = e.timestamp + delta
    evidence = dict(e.raw_evidence)
    if "recorded" in evidence:
        evidence["recorded"] = ts.strftime("%Y-%m-%dT%H:%M:%SZ")
    return e.model_copy(update=dict(timestamp=ts, raw_evidence=evidence))


@lru_cache(maxsize=64)
def scheduled(slot: int) -> tuple[str, tuple[Input, ...]]:
    """The scenario for one slot, moved so it ends LAND into the slot."""
    rand = random.Random(f"sensor:{seed}:{slot}")
    specs = list(catalogue().values())
    kind = "control" if rand.random() < CONTROL_SHARE else "attack"
    pool = [s for s in specs if s["kind"] == kind] or specs
    spec = rand.choice(sorted(pool, key=lambda s: s["name"]))
    events = scenario_events(spec["name"], rand.randrange(1_000_000), raw=True)
    start = datetime.fromtimestamp(slot * slot_minutes * 60, UTC)
    span = events[-1].timestamp - events[0].timestamp
    delta = start + min(span, LAND) - events[-1].timestamp
    return spec["name"], tuple(shifted(e, delta) for e in events)


def window(now: datetime, lookback: timedelta) -> list[Input]:
    since = now - lookback
    out = [
        e
        for day in sorted({since.date(), now.date()})
        for e in routine(day)
        if since < e.timestamp <= now
    ]
    # A scenario can start hours before its slot (LAB-7 begins with an
    # evening exit), so look back far enough to catch every slot that has
    # an event in the window.
    width = slot_minutes * 60
    first = int((since - timedelta(hours=6)).timestamp()) // width
    for slot in range(first, int(now.timestamp()) // width + 1):
        out.extend(e for e in scheduled(slot)[1] if since < e.timestamp <= now)
    return sorted(out, key=lambda e: (e.timestamp, e.entity_id, e.action))


def schedule(now: datetime, count=4):
    """The previous, current and next few scenario slots, for the status panel.

    done is true once the slot's last event has been served.
    """
    width = slot_minutes * 60
    slot = int(now.timestamp()) // width
    return [
        dict(
            slot=datetime.fromtimestamp(k * width, UTC).isoformat(),
            scenario=scheduled(k)[0],
            done=scheduled(k)[1][-1].timestamp <= now,
        )
        for k in range(slot - 1, slot + count)
    ]


@router.get("/events.jsonl")
def events(request: Request, lookback_minutes: int = Query(360, ge=1, le=720)):
    sent = request.headers.get("authorization", "")
    if not token or not hmac.compare_digest(sent, "Bearer " + token):
        raise HTTPException(401, "Sensor token required")
    body = "".join(
        e.model_dump_json(exclude_defaults=True) + "\n"
        for e in window(datetime.now(UTC), timedelta(minutes=lookback_minutes))
    )
    return Response(body, media_type="application/x-ndjson")
