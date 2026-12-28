from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import pull, security, sensor
from backend.db import Base, Session, engine
from backend.events import normalize
from backend.schema_v1 import User
from backend.security import settings
from backend.state import Workspace

NOW = datetime(2026, 12, 28, 14, 0, tzinfo=UTC)
STRONG = dict(JWT_SECRET="x" * 32, ADMIN_PASSWORD="a-strong-password")


def test_sensor_window_is_bounded_and_repeatable():
    out = sensor.window(NOW, timedelta(minutes=60))
    assert out and all(NOW - timedelta(minutes=60) < e.timestamp <= NOW for e in out)
    assert out == sensor.window(NOW, timedelta(minutes=60))
    assert [e.timestamp for e in out] == sorted(e.timestamp for e in out)
    # Each slot carries one library scenario that ends inside the slot.
    for slot in sensor.schedule(NOW):
        start = datetime.fromisoformat(slot["slot"])
        name, events = sensor.scheduled(int(start.timestamp()) // (45 * 60))
        assert name == slot["scenario"]
        assert start <= events[-1].timestamp <= start + sensor.LAND


def test_sensor_needs_its_token(monkeypatch):
    app = FastAPI()
    app.include_router(sensor.router)
    client = TestClient(app)
    monkeypatch.setattr(sensor, "token", "")
    assert client.get("/sensor/events.jsonl").status_code == 401
    monkeypatch.setattr(sensor, "token", "t0ken")
    url = "/sensor/events.jsonl?lookback_minutes=30"
    assert client.get(url, headers={"Authorization": "Bearer nope"}).status_code == 401
    res = client.get(url, headers={"Authorization": "Bearer t0ken"})
    assert res.status_code == 200 and res.headers["content-type"].startswith(
        "application/x-ndjson"
    )


def feed(body, status=200):
    return httpx.Client(
        transport=httpx.MockTransport(lambda r: httpx.Response(status, text=body))
    )


@pytest.fixture
def source(monkeypatch):
    monkeypatch.setenv("TEST_FEED_URL", "http://127.0.0.1:9/sensor/events.jsonl")
    monkeypatch.setenv("TEST_FEED_TOKEN", "t0ken")
    return pull.Source(
        dict(
            name="test-feed",
            url_env="TEST_FEED_URL",
            token_env=["MISSING", "TEST_FEED_TOKEN"],
            mapping="native",
            interval_seconds=30,
            retain_hours=1,
        )
    )


def test_poll_ingests_once_and_ages_out(monkeypatch, source):
    Base.metadata.create_all(engine)
    w = Workspace()
    w.replace([])
    now = datetime.now(UTC)
    events = sensor.window(now, timedelta(minutes=90))
    body = "".join(e.model_dump_json(exclude_defaults=True) + "\n" for e in events)
    body += '{"timestamp": "not a time"}\n'
    seen = []

    def handle(request):
        seen.append(request.headers.get("authorization"))
        return httpx.Response(200, text=body)

    monkeypatch.setattr(
        pull, "client", httpx.Client(transport=httpx.MockTransport(handle))
    )
    first = source.poll(w)
    assert seen == ["Bearer t0ken"]
    assert source.status["state"] == "ok" and source.status["rejected"] == 1
    # retain_hours=1 keeps only the last hour of the 90-minute window.
    recent = [e for e in events if e.timestamp >= now - timedelta(hours=1)]
    assert first == len(w.records) == pytest.approx(len(recent), abs=1)
    assert all(v["attributes"]["dataset"] == "test-feed" for v in w.records)
    assert source.poll(w) == 0, "an overlapping window adds nothing"
    w.live = {"warp": 60}
    assert source.poll(w) == 0 and source.status["state"].startswith("paused")


def test_poll_reports_failures(monkeypatch, source):
    w = Workspace()
    w.replace([])
    monkeypatch.setattr(pull, "client", feed("", 503))
    assert source.poll(w) == 0
    assert source.status | {"last": None} == source.status | dict(
        state="error", error="HTTPStatusError", last=None
    )
    monkeypatch.setattr(pull, "MAX_BYTES", 10)
    monkeypatch.setattr(pull, "client", feed("x" * 100))
    source.poll(w)
    assert source.status["error"] == "ValueError"
    assert source.status["target"] == "http://127.0.0.1:9/…"


def test_source_url_rules(monkeypatch):
    spec = dict(name="s", url_env="U", mapping="native")
    monkeypatch.setenv("U", "ftp://example.test/feed")
    with pytest.raises(RuntimeError):
        pull.Source(spec)
    monkeypatch.setattr(pull, "demo", False)
    monkeypatch.setenv("U", "http://gateway.example.test/feed")
    with pytest.raises(RuntimeError, match="https"):
        pull.Source(spec)
    monkeypatch.setenv("U", "http://127.0.0.1:10000/sensor/events.jsonl")
    assert pull.Source(spec).url  # loopback stays allowed
    monkeypatch.setenv("U", "")
    assert pull.Source(spec).status["state"] == "off"


def test_showcase_settings():
    assert settings({}, hosted=False) == (True, False)
    assert settings(STRONG, hosted=True) == (False, False)
    assert settings(STRONG | dict(SHOWCASE="true"), hosted=True) == (True, True)
    for env, hosted in [
        (STRONG | dict(DEMO="true"), True),  # hosted demo without showcase
        (dict(SHOWCASE="true"), False),  # showcase without secrets
        (STRONG | dict(SHOWCASE="true", ADMIN_PASSWORD="local-demo"), True),
        (STRONG | dict(SHOWCASE="true", DEMO="false"), True),
        (STRONG | dict(JUDGE_PASSWORD="long-enough-pw"), False),  # not showcase
        (STRONG | dict(SHOWCASE="true", JUDGE_PASSWORD="short"), True),
        ({}, True),
    ]:
        with pytest.raises(RuntimeError):
            settings(env, hosted)


def test_showcase_blocks_uploads_and_rotates_judge(monkeypatch):
    from backend import main

    Base.metadata.create_all(engine)
    monkeypatch.setattr(security, "judge", "judge-password-1")
    security.bootstrap()
    with Session() as db:
        first = db.get(User, "judge")
        assert first.role == "Analyst"
        epoch = first.epoch
    monkeypatch.setattr(security, "judge", "judge-password-2")
    security.bootstrap()
    with Session() as db:
        assert db.get(User, "judge").epoch == epoch + 1
    monkeypatch.setattr(main, "showcase", True)
    with TestClient(main.app) as client:
        res = client.post(
            "/v1/login", json={"username": "judge", "password": "judge-password-2"}
        )
        assert res.json()["role"] == "Analyst"
        raw = dict(
            timestamp="2026-01-07T05:30:00Z",
            source="identity",
            entity_type="user",
            entity_id="someone",
            action="login",
            target_id="WS",
        )
        assert client.post("/v1/events", json=raw).status_code == 403
        status = client.get("/v1/sources").json()
        assert status["sources"][0]["name"] == "campus-feed"
        assert status["sources"][0]["state"] == "off"


def test_expiry_only_touches_its_own_source():
    from backend.simulator import lab, noise

    Base.metadata.create_all(engine)
    w = Workspace()
    w.replace([*noise(), *lab()])
    seeded = len(w.records)
    old = sensor.window(NOW - timedelta(hours=3), timedelta(minutes=30))
    for e in old:
        e.attributes.dataset = "feed-a"
    w.ingest([normalize(e) for e in old])
    assert len(w.records) == seeded + len(old)
    # A cutoff after every feed-a event drops them all, except events an
    # incident still holds; seeded LAB-7 data (no dataset) stays.
    w.ingest([], expire=("feed-a", NOW.isoformat()))
    held = {x for i in w.graph["incidents"] for x in i["events"]}
    left = [v for v in w.records if v["attributes"].get("dataset") == "feed-a"]
    assert all(v["event_id"] in held for v in left)
    assert len(w.records) >= seeded and w.graph["incidents"]
    assert any(i["title"] == "LAB-7 CLONED BADGE" for i in w.graph["incidents"])
