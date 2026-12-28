"""Benchmarks and detection evaluation for the synthetic campus.

    python -m backend.evaluate bench --users 50 200 1000
    python -m backend.evaluate detect --users 200 --seeds 20
    python -m backend.evaluate all --out docs/evaluation.md

bench measures, per world size: background events per simulated day, time to
generate them, a full graph rebuild (best of three), peak traced memory of a
rebuild, graph size, workspace JSON size and one continuous-mode tick through
the real workspace (database write, rebuild, stream deltas) on a scratch
SQLite database.

detect runs every library scenario over background activity for many seeds
and reports, per scenario: detections or misses (attacks), false alarms
(controls), the highest band reached, expected-outcome checks, incidents
formed by background alone, and time to detect: simulated seconds from the
first scenario event until an incident holding scenario events first exists
as events arrive one by one.
"""

import argparse
import copy
import json
import os
import statistics
import sys
import time
import tracemalloc
from datetime import datetime
from tempfile import TemporaryDirectory

from .events import config, top
from .graph import NetworkStore
from .scenarios import BANDS, catalogue, check, events
from .simulator import noise
from .world import resize, settings

BASE = config("topology")
WORLD = settings(config("world"))


def restore(saved):
    """Put the shared topology back exactly as it was before a resize."""
    top.clear()
    top.update(saved)


def best_of(fn, n=3):
    times = []
    for _ in range(n):
        t = time.perf_counter()
        out = fn()
        times.append(time.perf_counter() - t)
    return min(times), out


def tick(records):
    """One continuous-mode tick through the real workspace on scratch SQLite."""
    folder = TemporaryDirectory()
    url = f"sqlite:///{folder.name}/bench.db"
    # Never touch a configured database: bind the workspace to scratch SQLite.
    os.environ.setdefault("DATABASE_URL", url)
    from sqlalchemy import create_engine

    from . import db, notify, state

    engine = create_engine(url)
    db.Base.metadata.create_all(engine)
    old = db.Session.kw.get("bind")
    db.Session.configure(bind=engine)
    # Benchmark incidents are not real alerts: keep any configured webhook quiet.
    hook, notify.url = notify.url, ""
    try:
        w = state.Workspace()
        w.replace(records[:-10])
        took, _ = best_of(lambda: w.ingest(records[-10:]), 1)
        return took
    finally:
        notify.url = hook
        db.Session.configure(bind=old)
        engine.dispose()
        folder.cleanup()


def bench(sizes, seed=7):
    saved = copy.deepcopy(top)
    rows = []
    for users in sizes:
        resize(top, BASE, WORLD, users)
        gen, bg = best_of(lambda: list(noise(seed)), 1)
        rebuild, graph = best_of(lambda: NetworkStore().snapshot(bg))
        tracemalloc.start()
        NetworkStore().snapshot(bg)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        payload = len(json.dumps(graph))
        rows.append(
            dict(
                users=users,
                events=len(bg),
                generate_s=round(gen, 3),
                rebuild_s=round(rebuild, 3),
                peak_mb=round(peak / 1e6, 1),
                nodes=len(graph["nodes"]),
                edges=len(graph["edges"]),
                graph_json_mb=round(payload / 1e6, 2),
                tick_s=round(tick(bg), 3),
                background_incidents=len(graph["incidents"]),
            )
        )
        print(rows[-1], file=sys.stderr)
    restore(saved)
    return rows


def first_detection(bg, ev, ids):
    """Simulated seconds from the first scenario event to the first incident."""
    start = datetime.fromisoformat(ev[0]["timestamp"])
    for k in range(1, len(ev) + 1):
        graph = NetworkStore().snapshot([*bg, *ev[:k]])
        if any(set(i["events"]) & ids for i in graph["incidents"]):
            seconds = datetime.fromisoformat(ev[k - 1]["timestamp"]) - start
            return seconds.total_seconds(), k
    return None


def detect(users, seeds):
    saved = copy.deepcopy(top)
    resize(top, BASE, WORLD, users)
    specs = catalogue()
    results = {name: [] for name in specs}
    background_incidents = 0
    for seed in seeds:
        bg = list(noise(seed))
        background_incidents += len(NetworkStore().snapshot(bg)["incidents"])
        for name, spec in specs.items():
            ev = events(name, seed)
            ids = {e["event_id"] for e in ev}
            graph = NetworkStore().snapshot([*bg, *ev])
            mine = [i for i in graph["incidents"] if set(i["events"]) & ids]
            leaked = sum(len(set(i["events"]) - ids) for i in mine)
            results[name].append(
                dict(
                    seed=seed,
                    incident=bool(mine),
                    band=max((i["band"] for i in mine), key=BANDS.index, default=None),
                    risk=max((i["risk"] for i in mine), default=None),
                    expected_ok=not check(name, graph, ids),
                    leaked=leaked,
                    first=first_detection(bg, ev, ids)
                    if mine and spec["kind"] == "attack"
                    else None,
                    total=len(ev),
                )
            )
        print(f"users {users} seed {seed} done", file=sys.stderr)
    restore(saved)
    summary = []
    for name, runs in results.items():
        kind = specs[name]["kind"]
        hits = sum(r["incident"] for r in runs)
        firsts = [r["first"] for r in runs if r["first"] is not None]
        ttds = [t for t, _ in firsts]
        bands = [r["band"] for r in runs if r["band"]]
        summary.append(
            dict(
                scenario=name,
                kind=kind,
                runs=len(runs),
                detected=hits if kind == "attack" else None,
                missed=len(runs) - hits if kind == "attack" else None,
                false_alarms=hits if kind == "control" else None,
                lowest_band=min(bands, key=BANDS.index) if bands else None,
                median_risk=round(
                    statistics.median(r["risk"] for r in runs if r["risk"]), 1
                )
                if hits
                else None,
                expected_ok=sum(r["expected_ok"] for r in runs),
                background_in_incident=sum(r["leaked"] for r in runs),
                median_ttd_s=round(statistics.median(ttds)) if ttds else None,
                max_ttd_s=round(max(ttds)) if ttds else None,
                events_to_detect=f"{max(k for _, k in firsts)} of {runs[0]['total']}"
                if firsts
                else None,
            )
        )
    return dict(
        users=users,
        seeds=len(seeds),
        background_incidents=background_incidents,
        scenarios=summary,
    )


NOTES = """## Reading the tables

- *Rebuild s* is the best of three full graph rebuilds over one simulated day.
  The live workspace rebuilds on every ingest, so this bounds the tick time.
- *Live tick s* is one ingest through the workspace into scratch SQLite.
- *Time to detect* runs from a scenario's first event to the event whose
  arrival first produces an incident. LAB-7 starts with an evening badge read
  that is captured hours before the night-time intrusion, so its time includes
  that gap; *Events until detection* shows the incident forms once the
  intrusion itself starts (worst run across seeds).
- Controls are benign look-alikes; a control incident counts as a false alarm.
- *Expected outcome met* counts runs that meet everything a scenario expects:
  incident or none, minimum band, predictions, rejected decoys and techniques.
"""


def cell(v):
    return "-" if v is None else str(v)


def markdown(bench_rows, detections):
    out = ["# Scale and detection evaluation", ""]
    out.append(
        f"Generated {datetime.now().date()} by `python -m backend.evaluate all` "
        f"on Python {sys.version.split()[0]}, {os.cpu_count()} logical CPUs. "
        "Times are wall-clock on that machine and vary between machines."
    )
    out += ["", "## Scale", ""]
    head = [
        "Users",
        "Events/day",
        "Generate s",
        "Rebuild s",
        "Peak MB",
        "Nodes",
        "Edges",
        "Graph JSON MB",
        "Live tick s",
        "Background incidents",
    ]
    keys = [
        "users",
        "events",
        "generate_s",
        "rebuild_s",
        "peak_mb",
        "nodes",
        "edges",
        "graph_json_mb",
        "tick_s",
        "background_incidents",
    ]
    out += ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    out += ["| " + " | ".join(cell(r[k]) for k in keys) + " |" for r in bench_rows]
    for d in detections:
        out += ["", f"## Detection, {d['users']} users, {d['seeds']} seeds", ""]
        out.append(
            f"Incidents formed by background alone: {d['background_incidents']}."
        )
        out.append("")
        head = [
            "Scenario",
            "Kind",
            "Runs",
            "Detected",
            "Missed",
            "False alarms",
            "Lowest band",
            "Median risk",
            "Expected outcome met",
            "Background events in incident",
            "Median time to detect s",
            "Max time to detect s",
            "Events until detection",
        ]
        keys = [
            "scenario",
            "kind",
            "runs",
            "detected",
            "missed",
            "false_alarms",
            "lowest_band",
            "median_risk",
            "expected_ok",
            "background_in_incident",
            "median_ttd_s",
            "max_ttd_s",
            "events_to_detect",
        ]
        out += ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
        out += [
            "| " + " | ".join(cell(r[k]) for k in keys) + " |" for r in d["scenarios"]
        ]
    out += ["", NOTES]
    return "\n".join(out) + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("command", choices=["bench", "detect", "all"])
    p.add_argument("--users", type=int, nargs="+")
    p.add_argument("--seeds", type=int, default=20)
    p.add_argument("--detect-users", type=int, nargs="+", default=[200, 1000])
    p.add_argument("--detect-seeds-large", type=int, default=5)
    p.add_argument("--out", help="write a markdown report here")
    p.add_argument("--json", help="write raw results here")
    a = p.parse_args(argv)
    rows, detections = [], []
    if a.command in ("bench", "all"):
        rows = bench(a.users or [50, 200, 1000])
    if a.command == "detect":
        for users in a.users or [200]:
            detections.append(detect(users, list(range(1, a.seeds + 1))))
    if a.command == "all":
        for users in a.detect_users:
            n = a.seeds if users <= 200 else a.detect_seeds_large
            detections.append(detect(users, list(range(1, n + 1))))
    report = markdown(rows, detections)
    if a.out:
        with open(a.out, "w", encoding="utf8", newline="\n") as f:
            f.write(report)
    else:
        print(report)
    if a.json:
        with open(a.json, "w", encoding="utf8") as f:
            json.dump(dict(bench=rows, detect=detections), f, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
