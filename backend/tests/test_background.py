import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from backend.events import top
from backend.graph import NetworkStore, correlate
from backend.simulator import noise


def ordered(events):
    return sorted(
        [e | {"attributes": e["attributes"].copy()} for e in events],
        key=lambda e: (e["timestamp"], e["event_id"]),
    )


def test_deterministic():
    a, b = list(noise(7)), list(noise(7))
    assert [e["event_id"] for e in a] == [e["event_id"] for e in b]
    assert json.dumps([e["event_id"] for e in a]) != json.dumps(
        [e["event_id"] for e in noise(8)]
    )


def test_routine_shape():
    events = list(noise())
    assert all(e["attributes"]["background"] for e in events)
    assert {e["source"] for e in events} == {"physical", "network", "identity"}
    assert len({e["event_id"] for e in events}) == len(events)
    actions = Counter(e["action"] for e in events)
    assert actions["badge_tap"] >= 2 * 0.9 * len(top["users"])
    assert actions["dhcp_lease"] and actions["vlan_join"] and actions["flow"]
    benign = {e["attributes"].get("benign") for e in events} - {None}
    assert {"Working late", "Mistyped password", "Scheduled offsite backup"} <= benign
    lab7 = {"D-7", "D-9", "VLAN-30", "203.0.113.45"}
    assert not lab7 & {e["target_id"] for e in events}
    resolved = [
        e for e in events if e["entity_type"] in ("credential", "user", "device")
    ]
    visitors = [
        e for e in resolved if e["attributes"].get("benign") == "Registered visitor"
    ]
    assert all(e["attributes"]["user_id"] for e in resolved if e not in visitors)


def test_device_events_spaced():
    times = defaultdict(list)
    for e in noise():
        if e["source"] == "network" and e["entity_type"] == "device":
            times[e["entity_id"]].append(datetime.fromisoformat(e["timestamp"]))
    for t in times.values():
        assert all(b - a >= timedelta(minutes=6) for a, b in zip(t, t[1:]))


def test_weekend_is_quiet():
    weekday = len(list(noise(3, days=1, start="2026-01-09")))
    weekend = len(list(noise(3, days=1, start="2026-01-10")))
    assert weekend < weekday / 3


@given(st.integers(0, 10_000))
@settings(max_examples=6, deadline=None)
def test_background_never_correlates(seed):
    clusters, _ = correlate(ordered(noise(seed, days=2)))
    assert clusters.number_of_edges() == 0


def test_week_has_no_incident():
    graph = NetworkStore().snapshot(list(noise(11, days=7)))
    assert graph["incidents"] == []


def test_legacy_without_world(monkeypatch):
    monkeypatch.setitem(top, "users", {})
    events = list(noise())
    assert len(events) == 2000
    assert {e["source"] for e in events} == {"identity"}
