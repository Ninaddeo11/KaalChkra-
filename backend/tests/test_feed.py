import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from fastapi.testclient import TestClient

from backend.db import Base, engine
from backend.feed import convert, load_mapping, login, main, mapped, send, value
from backend.main import app
from backend.simulator import lab, noise
from backend.state import state

SAMPLES = {
    "cert_logon": ("samples/cert_logon.csv", 6, 6, 1),
    "cert_device": ("samples/cert_device.csv", 4, 4, 0),
    "cert_http": ("samples/cert_http.csv", 24, 0, 0),
    "lanl_auth": ("samples/lanl_auth.txt", 23, 17, 0),
    "lanl_flows": ("samples/lanl_flows.txt", 40, 0, 0),
    "native": ("samples/native.jsonl", 3, 0, 0),
}


def tally(name):
    path = SAMPLES[name][0]
    out = list(mapped(path, load_mapping(name)))
    return (
        [i for _, i, p in out if i],
        sum(p.startswith("skipped") for _, _, p in out if p),
        sum(p.startswith("rejected") for _, _, p in out if p),
    )


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_samples_map_cleanly(name):
    events, skipped, rejected = tally(name)
    assert (len(events), skipped, rejected) == SAMPLES[name][1:]
    for e in events:
        assert e.attributes.model_extra["dataset"] == load_mapping(name)["name"]
        assert len(e.entity_id) <= 100 and len(e.target_id) <= 100


def test_value_forms():
    row = {"a": "Connect", "url": "https://h.example.org/x?y", "b": "2500000"}
    assert value("{a}-1", row) == "Connect-1"
    assert value({"field": "a", "map": {"Connect": "flow"}}, row) == "flow"
    assert value({"field": "a", "map": {}, "default": "x"}, row) == "x"
    assert value({"field": "url", "host": True}, row) == "h.example.org"
    assert value({"field": "b", "scale": 0.000001}, row) == 2.5
    assert value({"field": "b", "type": "int"}, row) == 2500000
    assert value({"n": 1, "s": "{a}"}, row) == {"n": 1, "s": "Connect"}
    with pytest.raises(KeyError):
        value("{missing}", row)


def test_lanl_epoch_and_cert_format():
    lanl = next(
        i for _, i, _ in mapped("samples/lanl_flows.txt", load_mapping("lanl_flows"))
    )
    assert lanl.timestamp.year == 2026 and lanl.timestamp.tzinfo
    cert = next(
        i for _, i, _ in mapped("samples/cert_logon.csv", load_mapping("cert_logon"))
    )
    first = open("samples/cert_logon.csv", encoding="utf8").readlines()[1].split(",")[1]
    assert cert.timestamp == datetime.strptime(first, "%m/%d/%Y %H:%M:%S").replace(
        tzinfo=UTC
    )
    assert cert.action == "login" and cert.source == "identity"


def test_shift_limit_background_and_passthrough():
    spec = load_mapping("cert_http")
    target = datetime(2026, 1, 6, 9, 0, tzinfo=UTC)
    out = [i for _, i, _ in mapped("samples/cert_http.csv", spec, target, True, 5)]
    assert len(out) == 5 and out[0].timestamp == target
    assert all(i.attributes.background for i in out)
    original = [i for _, i, _ in mapped("samples/cert_http.csv", spec, limit=5)]
    gaps = [b.timestamp - a.timestamp for a, b in zip(out, out[1:])]
    assert gaps == [b.timestamp - a.timestamp for a, b in zip(original, original[1:])]
    native = load_mapping("native")
    row = json.loads(open("samples/native.jsonl", encoding="utf8").readlines()[1])
    kept = convert(native, row | {"hash": "abc", "original_timestamp": "x"})
    assert "hash" not in kept and "original_timestamp" not in kept
    assert kept["event_id"] == row["event_id"]


def test_dry_run_cli(capsys):
    folder = TemporaryDirectory()
    rejects = Path(folder.name) / "rejects.jsonl"
    assert (
        main(
            [
                "samples/cert_logon.csv",
                "--mapping",
                "cert_logon",
                "--dry-run",
                "--rejects",
                str(rejects),
            ]
        )
        == 0
    )
    assert "6 valid, 6 skipped, 1 rejected" in capsys.readouterr().out
    lines = [json.loads(x) for x in rejects.read_text().splitlines()]
    assert sum(x["problem"].startswith("rejected") for x in lines) == 1
    folder.cleanup()


def test_replay_into_api():
    Base.metadata.create_all(engine)
    try:
        with TestClient(app) as client:
            login(client, "admin", "local-demo")
            for name in ("cert_logon", "cert_http", "lanl_auth"):
                events, _, _ = tally(name)
                assert send(client, events, batch=7, log=lambda _: None) == (
                    len(events),
                    len(events),
                )
                # Replaying the same file is idempotent.
                assert send(client, events, log=lambda _: None) == (len(events), 0)
            graph = client.get("/v1/graph").json()
            ids = {n["id"] for n in graph["nodes"]}
            assert {"PC-1000", "intranet.example.org", "C586"} <= ids
            view = client.get("/v1/workspace").json()
            datasets = {e["attributes"].get("dataset") for e in view["events"]}
            assert {"cert-logon", "cert-http", "lanl-auth"} <= datasets
            found = client.get("/v1/events?q=PC-1000").json()
            assert found
    finally:
        state.replace([*noise(), *lab()])
        state.status = "Idle"
