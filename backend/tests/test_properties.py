from hypothesis import given
from hypothesis import strategies as st

from backend.events import Input, normalize
from backend.graph import NetworkStore
from backend.predict import ranked
from backend.scoring import risk, score
from backend.simulator import lab


@given(st.integers(0, 601), st.floats(-100, 100, allow_nan=False))
def test_limits(dt, z):
    events = list(lab())[1::2]
    events[0]["attributes"]["z"] = {"hour": z}
    link = score(events[0], events[1], dt)
    assert all(0 <= v <= 1 for v in link["dimension_scores"].values())
    assert 0 <= link["confidence"] <= 100
    assert 0 <= risk(events, [link], dt)["risk"] <= 100


@given(st.permutations(range(6)))
def test_reconstruction(order):
    events = list(lab())
    assert NetworkStore().snapshot(events) == NetworkStore().snapshot(
        [events[i] for i in order]
    )


def test_hard_gate():
    a, b = list(lab())[2:5:2]
    assert not score(a, b, 1)["gate"]
    assert not ranked("guest")


def test_dhcp_expiry():
    common = dict(
        source="network",
        attributes={"ip": "192.0.2.20", "lease_seconds": 30},
        target_id="router",
    )
    lease = normalize(
        Input(
            **common,
            timestamp="2026-01-01T00:00:00Z",
            entity_type="device",
            entity_id="LT-1",
            action="dhcp_lease",
        )
    )

    def flow(sec):
        return normalize(
            Input(
                **common,
                timestamp=f"2026-01-01T00:00:{sec}Z",
                entity_type="network_asset",
                entity_id="192.0.2.20",
                action="flow",
            )
        )

    g = NetworkStore().snapshot([lease, flow(20), flow(31)])
    assert [e["source"] for e in g["edges"] if e["type"] == "COMMUNICATED_WITH"] == [
        "LT-1",
        "192.0.2.20",
    ]
