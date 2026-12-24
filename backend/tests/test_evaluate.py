import copy
import json

import pytest

from backend import evaluate, graph
from backend.events import config, top
from backend.graph import NetworkStore
from backend.scenarios import catalogue, events
from backend.simulator import noise
from backend.world import resize

BASE = config("topology")
CFG = config("world")


@pytest.fixture
def restored():
    saved = copy.deepcopy(top)
    yield
    top.clear()
    top.update(saved)


def snapshot(records, prune):
    graph.PRUNE = prune
    try:
        return json.dumps(NetworkStore().snapshot(records), sort_keys=True, default=str)
    finally:
        graph.PRUNE = True


@pytest.mark.parametrize("seed", [3, 11])
def test_pruning_never_changes_the_graph(restored, seed):
    resize(top, BASE, CFG, users=60)
    bg = list(noise(seed))
    for name in catalogue():
        records = [*bg, *events(name, seed)]
        assert snapshot(records, True) == snapshot(records, False), name


def test_resize_updates_the_shared_topology(restored):
    before = id(top)
    resize(top, BASE, CFG, users=30)
    assert id(top) == before
    generated = [u for u in top["users"] if u.startswith("U-2")]
    assert len(generated) == 30
    for section in BASE:
        assert set(BASE[section]) <= set(top[section]), section


def test_detection_report_on_a_small_world(restored):
    saved = json.dumps(top, sort_keys=True, default=str)
    result = evaluate.detect(40, [1])
    assert json.dumps(top, sort_keys=True, default=str) == saved
    assert result["background_incidents"] == 0
    rows = {r["scenario"]: r for r in result["scenarios"]}
    for row in rows.values():
        assert row["expected_ok"] == 1, row
        assert row["background_in_incident"] == 0, row
        if row["kind"] == "attack":
            assert row["detected"] == 1 and row["median_ttd_s"] is not None
        else:
            assert row["false_alarms"] == 0
    text = evaluate.markdown([], [result])
    assert "LAB-7-CLONED-BADGE" in text and "Reading the tables" in text
