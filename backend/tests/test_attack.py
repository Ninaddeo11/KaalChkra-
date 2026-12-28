import pytest

from backend.attack import RULES, matches, tags, url
from backend.graph import NetworkStore
from backend.reports import pdf, report
from backend.scenarios import catalogue, check, events
from backend.simulator import lab, noise


def ev(n, action, target="T", **attrs):
    return dict(
        event_id=f"EV-{n}",
        timestamp=f"2026-01-07T02:{n:02}:00+00:00",
        action=action,
        target_id=target,
        attributes=attrs,
    )


def rule(tag):
    return next(r for r in RULES if r["id"] == tag)


def test_rules_need_their_evidence():
    guesses = [ev(k, "login_failed", "SRV") for k in range(3)]
    assert len(matches(rule("T1110.001"), guesses)) == 3
    spread = [ev(k, "login_failed", f"SRV-{k}") for k in range(3)]
    assert matches(rule("T1110.001"), spread) == [], "guesses must hit one target"
    assert matches(rule("T1078"), [ev(1, "login")]) == []
    assert matches(rule("T1078"), [ev(1, "login_failed"), ev(2, "login")])
    assert matches(rule("T1078"), [ev(1, "login"), ev(2, "login_failed")]) == []
    assert matches(rule("T1021"), [ev(1, "login", "A"), ev(2, "login", "A")]) == []
    assert matches(rule("T1021"), [ev(1, "login", "A"), ev(2, "login", "B")])
    big = dict(protocol="TLS", outbound_mb=100)
    assert matches(rule("T1048.002"), [ev(1, "flow", **big)])
    assert (
        matches(rule("T1048.002"), [ev(1, "flow", protocol="TLS", outbound_mb=99)])
        == []
    )
    assert (
        matches(rule("T1048.002"), [ev(1, "flow", protocol="TLS", outbound_mb=True)])
        == []
    )
    assert (
        matches(rule("T1030"), [ev(k, "flow", "X", outbound_mb=300) for k in range(2)])
        == []
    )
    assert matches(rule("T1200"), [ev(1, "vlan_join", fingerprint="changed")])
    assert (
        matches(rule("PHY-01"), [ev(1, "door_open", impossible_presence=False)]) == []
    )


def test_links_and_order():
    assert url("T1048.002") == "https://attack.mitre.org/techniques/T1048/002/"
    assert url("PHY-01") == ""
    out = tags([ev(5, "flow", protocol="TLS", outbound_mb=500), ev(9, "door_denied")])
    assert [t["id"] for t in out] == ["T1048.002", "PHY-02"]
    assert tags([ev(1, "login")]) == []


def test_lab7_tags_and_report():
    g = NetworkStore().snapshot([*noise(), *lab()])
    (inc,) = g["incidents"]
    assert [t["id"] for t in inc["attack"]] == ["PHY-01", "T1200", "T1048.002"]
    assert all(set(t["events"]) <= set(inc["events"]) for t in inc["attack"])
    decoys = {e["event_id"] for e in lab() if e["attributes"].get("decoy")}
    assert not decoys & {e for t in inc["attack"] for e in t["events"]}
    assert pdf(report(g, [*noise(), *lab()], inc)).startswith(b"%PDF")


@pytest.mark.parametrize("seed", [3, 11])
def test_scenarios_meet_expected_techniques(seed):
    bg = list(noise(seed))
    for name, spec in catalogue().items():
        ev_ = events(name, seed)
        graph = NetworkStore().snapshot([*bg, *ev_])
        assert check(name, graph, {e["event_id"] for e in ev_}) == [], name
        if spec["kind"] == "attack":
            assert spec["expected"]["attack"], f"{name} lists no techniques"
