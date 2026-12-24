import pytest
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.db import Base, engine
from backend.graph import NetworkStore
from backend.main import app
from backend.scenarios import catalogue, check, events, fill
from backend.simulator import lab, noise

NAMES = sorted(catalogue())


def run(name, seed):
    ev = events(name, seed)
    graph = NetworkStore().snapshot([*noise(seed), *ev])
    return ev, graph


def test_catalogue():
    assert len(NAMES) >= 8
    kinds = {catalogue()[n]["kind"] for n in NAMES}
    assert kinds == {"attack", "control"}
    for name, spec in catalogue().items():
        assert spec["summary"] and "incident" in spec["expected"], name
    assert [e["event_id"] for e in events("LAB-7-CLONED-BADGE")] == [
        e["event_id"] for e in lab()
    ]


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("seed", [1, 7, 42])
def test_expected_outcome(name, seed):
    ev, graph = run(name, seed)
    ids = {e["event_id"] for e in ev}
    assert check(name, graph, ids) == []
    for inc in graph["incidents"]:
        assert set(inc["events"]) <= ids, "background leaked into an incident"


@given(st.sampled_from(NAMES), st.integers(0, 1_000_000))
@settings(max_examples=12, deadline=None)
def test_any_seed(name, seed):
    ev, graph = run(name, seed)
    assert check(name, graph, {e["event_id"] for e in ev}) == []


def test_templates_vary_by_seed():
    victims = {
        events("TAILGATING", s)[0]["attributes"]["credential_id"] for s in range(8)
    }
    assert len(victims) > 4
    times = {events("ROGUE-DEVICE", s)[0]["timestamp"] for s in range(8)}
    assert len(times) > 4
    ids = [e["event_id"] for e in events("TAILGATING", 3)]
    assert ids == [e["event_id"] for e in events("TAILGATING", 3)]


def test_fill_keeps_types():
    ctx = {"victim": {"vlan": 40, "code": "ENG"}, "external": "203.0.113.9"}
    assert fill("{victim.vlan}", ctx) == 40
    assert fill("VLAN-{victim.vlan}", ctx) == "VLAN-40"
    assert fill({"a": ["{external}"]}, ctx) == {"a": ["203.0.113.9"]}
    with pytest.raises(KeyError):
        fill("{missing.x}", ctx)


def test_scenario_api():
    Base.metadata.create_all(engine)
    with TestClient(app) as client:
        assert (
            client.post(
                "/v1/login", json={"username": "admin", "password": "local-demo"}
            ).status_code
            == 200
        )
        listed = client.get("/v1/simulator/scenarios").json()
        assert {s["name"] for s in listed} == set(NAMES)
        assert client.post("/v1/simulator/scenarios/NOPE/run").status_code == 404
        assert client.post("/v1/simulator/scenarios/a.b/run").status_code == 422
        res = client.post("/v1/simulator/scenarios/TAILGATING/run?seed=3").json()
        assert res == {
            "status": "Running",
            "scenario": "TAILGATING",
            "seed": 3,
            "events": 4,
        }
        assert client.post("/v1/simulator/reset").json()["status"] == "Idle"
