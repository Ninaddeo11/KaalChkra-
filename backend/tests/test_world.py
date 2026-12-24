import json
import re

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from backend.events import Input, alias, config, normalize, top
from backend.graph import NetworkStore
from backend.simulator import lab, noise
from backend.world import build, generate, headcounts, merge

BASE = config("topology")
CFG = config("world")


def world(seed=7, users=200):
    return generate(CFG | {"seed": seed, "users": users})


def test_same_seed_same_world():
    assert json.dumps(world()) == json.dumps(world())
    assert json.dumps(world(7)) != json.dumps(world(8))


@given(st.integers(0, 10_000), st.integers(0, 600))
@settings(max_examples=25, deadline=None)
def test_world_is_consistent(seed, users):
    w = merge(BASE, world(seed, users))
    assert len(w["users"]) == users
    assert sum(headcounts(CFG["departments"], users).values()) == users
    macs = [d["mac"] for d in w["devices"].values()]
    assert len(macs) == len(set(macs))
    assert all(re.fullmatch(r"([0-9A-F]{2}:){5}[0-9A-F]{2}", m.upper()) for m in macs)
    for cred, c in w["credentials"].items():
        assert c["user"].startswith("U-")
        assert set(c["doors"]) <= set(w["doors"]), cred
    for dev in w["devices"].values():
        assert dev["user"] in w["baseline"]
    for user, b in w["baseline"].items():
        assert set(b["doors"]) <= set(w["doors"]), user
        assert all(re.fullmatch(r"\d\d:\d\d", h) for h in b["hours"])
    for user, u in w["users"].items():
        assert w["credentials"][u["credential"]]["user"] == user
        assert w["devices"][u["device"]]["user"] == user
        b = w["baseline"][user]
        assert set(b["doors"]) <= set(w["credentials"][u["credential"]]["doors"])
    for key, targets in w["acl"].items():
        assert all(t in w["acl"] or t in w["assets"] for t in targets), key


def test_hand_written_topology_wins():
    w = build(BASE, CFG)
    for section, entries in BASE.items():
        for key, value in entries.items():
            assert w[section][key] == value
    assert w["acl"]["VLAN-30"] == BASE["acl"]["VLAN-30"]
    assert w["acl"]["research"] == ["VLAN-30"]


def test_disabled(monkeypatch):
    monkeypatch.setenv("WORLD_ENABLED", "false")
    assert build(BASE, CFG) == BASE
    monkeypatch.setenv("WORLD_ENABLED", "true")
    monkeypatch.setenv("WORLD_USERS", "12")
    assert len(build(BASE, CFG)["users"]) == 12
    with pytest.raises(ValueError):
        generate(CFG | {"users": -1})


def tap(cred, door, ts="2026-01-06T09:00:00Z"):
    return normalize(
        Input(
            timestamp=ts,
            source="physical",
            entity_type="credential",
            entity_id=cred,
            action="door_open",
            target_id=door,
        )
    )


def test_generated_events_resolve():
    for user, u in list(top["users"].items())[:40]:
        b = top["baseline"][user]
        usual = tap(u["credential"], b["doors"][-1])
        assert usual["attributes"]["user_id"] == alias(user)
        assert not usual["attributes"]["unusual"]
        odd = tap(u["credential"], "D-9")
        assert odd["attributes"]["unusual"]
        assert odd["attributes"]["criticality"] == 5


def test_lab7_unchanged_by_world():
    events = [*noise(), *lab()]
    (i,) = NetworkStore().snapshot(events)["incidents"]
    assert i["risk"] == pytest.approx(80.75713598)
    assert i["band"] == "Critical"
    graph = NetworkStore().snapshot(events)
    assert {v["rule_id"] for v in graph["predictions"]} == {"P-01", "P-02", "P-03"}
    assert {"D-9", "NAS-RESEARCH-01", "203.0.113.45"} <= {
        v["target"] for v in graph["predictions"]
    }
    assert not any(
        v["target"].startswith(("D-RES", "D-ENG", "D-FIN", "RES-", "ENG-"))
        for v in graph["predictions"]
    )
