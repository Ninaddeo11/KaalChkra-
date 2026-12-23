import os

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from backend.db import Base, engine
from backend.events import Input, normalize
from backend.graph import NetworkStore
from backend.main import app
from backend.predict import predictions
from backend.reports import validate
from backend.scoring import score, temporal
from backend.simulator import lab, noise


@given(st.integers(0, 800))
def test_time(x):
    assert 0 <= temporal(x + 1) <= temporal(x) <= 1


def test_scenario():
    events = [*noise(), *lab()]
    graph = NetworkStore().snapshot(events)
    assert graph == NetworkStore().snapshot(events[::-1])
    assert set(e["source"] for e in events) == {"network", "physical", "identity"}
    (i,) = graph["incidents"]
    assert i["confidence"] == pytest.approx(77.1704095683)
    assert i["risk"] == pytest.approx(80.75713598)
    assert i["band"] == "Critical"
    assert len(i["events"]) == 3
    assert not set(i["events"]) & {
        v["event_id"] for v in events if v["attributes"].get("decoy")
    }
    assert {v["rule_id"] for v in graph["predictions"]} == {"P-01", "P-02", "P-03"}
    assert {"D-9", "NAS-RESEARCH-01", "203.0.113.45"} <= {
        v["target"] for v in graph["predictions"]
    }
    ids = {v["event_id"] for v in events}
    assert all(
        set(e["evidence_ids"]) <= ids and 0 <= e["confidence"] <= 100
        for e in graph["edges"]
    )
    for v in events:
        v["attributes"]["unusual"] = False
    assert NetworkStore().snapshot(events)["incidents"][0]["risk"] == i["risk"]
    with pytest.raises(ValueError):
        validate(["missing"], ["valid"])


def test_input():
    raw = dict(
        timestamp="2026-01-07T05:30:00+05:30",
        source="identity",
        entity_type="user",
        entity_id="private",
        action="login_failed",
        target_id="WS",
        attributes={"role": "research", "compromised": True, "mac": "abcdef123456"},
    )
    e = normalize(Input(**raw))
    assert "private" not in str(e)
    assert e["timestamp"].endswith("00:00:00+00:00")
    assert e["attributes"]["mac"] == "AB:CD:EF:12:34:56"
    assert [p[0] for p in predictions(e, [])] == ["P-04"] * 3
    with pytest.raises(ValueError):
        Input(**(raw | {"timestamp": "yesterday"}))
    _, door, decoy, vlan, _, flow = lab()
    assert score(door, vlan, 275)["dimension_scores"]["identity"] == 0.7
    assert score(vlan, flow, 230)["dimension_scores"]["device"] == 1
    assert score(door, decoy, 55)["dimension_scores"]["behavioural"] == 0.875


def test_api():
    assert engine.url.database == os.environ["DATABASE_URL"].removeprefix("sqlite:///")
    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        assert client.get("/v1/readyz").json()["status"] == "ok"
        assert client.get("/v1/graph").status_code == 401

        def login(name):
            assert (
                client.post(
                    "/v1/login", json={"username": name, "password": "local-demo"}
                ).status_code
                == 200
            )

        login("admin")
        assert (
            client.get("/v1/graph/asof?ts=2026-01-07T02:12:00Z").json()["incidents"]
            == []
        )
        with client.websocket_connect("/v1/stream") as ws:
            assert ws.receive_json()["seq"] > 0
        with client.websocket_connect("/v1/stream?since_seq=999999") as ws:
            assert ws.receive_json()["payload"] == {"reset": True}
        for fmt in ["pdf", "json", "manifest"]:
            res = client.get("/v1/reports/INC-0001/export?format=" + fmt)
            assert res.status_code == 200
            if fmt == "pdf":
                assert res.content.startswith(b"%PDF")
        raw = dict(
            timestamp="2025-01-07T05:30:00Z",
            source="identity",
            entity_type="user",
            entity_id="private",
            action="login_failed",
            target_id="WS",
        )
        for count in [1, 0]:
            assert client.post("/v1/events", json=raw).json()["accepted"] == count
        assert client.get("/v1/audit").json()
        assert client.post(
            "/v1/users?role=Viewer",
            json={"username": "reader", "password": "local-demo"},
        ).is_success
        login("reader")
        assert client.get("/v1/audit").status_code == 403
        assert client.post("/v1/simulator/reset").status_code == 403
        assert client.get("/v1/reports/INC-0001/export").status_code == 403


def test_stream_overflow():
    from backend.state import Workspace

    workspace = Workspace()
    for _ in range(257):
        workspace.publish("incident_update", {})
    assert workspace.since(0)[0]["payload"] == {"reset": True}
    assert len(workspace.since(1)) == 256
    assert workspace.since(256)[0]["seq"] == 257
    assert workspace.since(257) == []
    assert workspace.since(300)[0]["seq"] == 257
    assert workspace.seq == 257
