from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.db import Base, engine
from backend.live import CFG, Live
from backend.main import app
from backend.scenarios import events
from backend.simulator import lab, noise
from backend.state import Workspace, state


@pytest.fixture(autouse=True, scope="module")
def restore_default_workspace():
    yield
    # Later tests restore the latest run on startup and expect the demo.
    state.replace([*noise(), *lab()])
    state.status = "Idle"


def drive(runner, ticks, seconds=2):
    out = []
    for _ in range(ticks):
        _, due = runner.step(seconds)
        out.extend(e["event_id"] for e in due)
    return out


def test_deterministic_and_ordered():
    a, b = Live(5, 300), Live(5, 300)
    assert drive(a, 60) == drive(b, 60)
    c = Live(5, 300)
    stamps = []
    for _ in range(60):
        _, due = c.step(2)
        stamps.extend(e["timestamp"] for e in due)
    assert stamps == sorted(stamps)
    assert drive(Live(6, 300), 60) != drive(Live(5, 300), 60)


def test_plans_ahead_and_keeps_time_of_day():
    r = Live(7, 300)
    r.step(2)
    assert r.days == 2
    assert r.pending and r.pending[-1][0] >= "2026-01-07"
    for i in r.injected:
        name, first = i["name"], i["at"]
        template = events(name, i["seed"])[0]["timestamp"]
        assert first[11:16] == template[11:16]
    for _ in range(int(86400 / 600) + 1):
        r.step(2)
    assert r.days == 3


def test_warp_validation():
    with pytest.raises(ValueError):
        Live(7, 7)
    assert Live(7).warp == CFG["warp"]


def lab7(days=0):
    return events("LAB-7-CLONED-BADGE", days=days)


def test_incidents_close_and_retention_keeps_them_whole():
    Base.metadata.create_all(engine)
    w = Workspace()
    w.close_after = 120
    w.replace([], info={"live": True, "retain_hours": 12})
    ev = lab7()
    w.advance("2026-01-07T02:22:00+00:00", ev, "2026-01-06T14:22:00+00:00")
    (inc,) = w.graph["incidents"]
    assert inc["status"] == "Active"
    assert w.view()["metrics"]["Active incidents"] == 1
    w.advance("2026-01-07T04:30:00+00:00", [], "2026-01-06T16:30:00+00:00")
    assert w.graph["incidents"][0]["status"] == "Closed"
    assert w.view()["metrics"]["Active incidents"] == 0
    assert w.stream[-1]["type"] == "incident_update"
    # 12 h later the Main Gate exit is gone but the incident stays whole.
    w.advance("2026-01-07T14:20:00+00:00", [], "2026-01-07T02:20:00+00:00")
    (kept,) = w.graph["incidents"]
    assert kept["events"] == inc["events"] and kept["band"] == inc["band"]
    assert len(w.records) == len(inc["events"])
    # Once the incident itself ages out, its events go too.
    w.advance("2026-01-07T15:00:00+00:00", [], "2026-01-07T03:00:00+00:00")
    assert w.graph["incidents"] == [] and w.records == []


def test_scenarios_move_by_whole_days():
    base, moved = lab7(), lab7(days=3)
    for a, b in zip(base, moved):
        gap = datetime.fromisoformat(b["timestamp"]) - datetime.fromisoformat(
            a["timestamp"]
        )
        assert gap == timedelta(days=3)
    assert {e["event_id"] for e in base}.isdisjoint(e["event_id"] for e in moved)


def test_live_api():
    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        assert client.post(
            "/v1/login", json={"username": "admin", "password": "local-demo"}
        ).is_success
        assert client.post("/v1/simulator/live/warp?value=10").status_code == 409
        assert client.post("/v1/simulator/live?warp=7").status_code == 422
        res = client.post("/v1/simulator/live?seed=3&warp=60").json()
        assert res["status"] == "Running" and res["warp"] == 60
        view = client.get("/v1/workspace").json()
        assert view["live"]["warp"] == 60 and view["clock"].startswith(
            "2026-01-06T07:4"
        )
        assert client.post("/v1/simulator/live/warp?value=300").json() == {"warp": 300}
        assert client.post("/v1/simulator/live/warp?value=5").status_code == 422
        assert client.post("/v1/simulator/pause").json()["status"] == "Paused"
        assert client.post("/v1/simulator/resume").json()["status"] == "Running"
        assert client.post("/v1/simulator/reset").json()["status"] == "Idle"
        assert state.live is None and state.clock is None


def test_stale_tick_is_dropped():
    Base.metadata.create_all(engine)
    w = Workspace()
    w.replace([], info={"live": True, "retain_hours": 12})
    old = w.run
    w.replace(lab7())
    count = len(w.records)
    assert (
        w.advance("2026-01-09T00:00:00+00:00", [], "2026-01-08T12:00:00+00:00", {}, old)
        == 0
    )
    assert len(w.records) == count and w.clock is None and w.live is None
