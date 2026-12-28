from collections import deque
from datetime import UTC, datetime, timedelta
from threading import RLock
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from . import cases, notify
from .db import Session
from .events import digest
from .graph import GraphStore, NetworkStore
from .schema_v1 import Base, Case, Event, Incident, Run, User
from .security import demo
from .simulator import lab, noise

lock = RLock()


def now():
    return datetime.now(UTC).isoformat()


class Workspace:
    store: GraphStore = NetworkStore()
    run = ""
    status = "Idle"
    seq = 0
    # Continuous mode: simulated clock (ISO), live runner info, minutes of
    # silence after which an incident closes.
    clock: str | None = None
    live: dict | None = None
    close_after = 120

    def __init__(self) -> None:
        self.stream: deque = deque(maxlen=256)
        self.records: list[dict] = []
        self.graph: dict = {}

    def publish(self, kind, payload):
        with lock:
            self.seq += 1
            self.stream.append(dict(seq=self.seq, ts=now(), type=kind, payload=payload))

    def since(self, cursor: int) -> list[dict]:
        with lock:
            if cursor > self.seq or cursor < self.seq - len(self.stream):
                return [
                    dict(
                        seq=self.seq,
                        ts=now(),
                        type="incident_update",
                        payload={"reset": True},
                    )
                ]
            return [msg for msg in self.stream if msg["seq"] > cursor]

    def load(self):
        with Session() as db:
            run = db.scalar(select(Run).order_by(Run.id.desc()))
            if run and run.info["demo"] == demo:
                self.run = run.id
                query = select(Event.info).where(Event.run == self.run)
                if run.info.get("retain_hours"):
                    last = db.scalar(
                        select(Event.timestamp)
                        .where(Event.run == self.run)
                        .order_by(Event.timestamp.desc())
                    )
                    if last:
                        keep = last - timedelta(hours=run.info["retain_hours"])
                        query = query.where(Event.timestamp >= keep)
                self.records = list(db.scalars(query.order_by(Event.timestamp)))
        if self.run:
            self.rebuild()
            self.status = "Restored"
            return
        self.replace([*noise(), *lab()] if demo else [])

    def attach(self, db, g, run):
        """Give every incident in g its case, opening cases for new incidents.

        Returns the webhook alerts now due, to send once db commits.
        """
        rows = {
            row.info["key"]: row
            for row in db.scalars(select(Case).where(Case.run == run))
        }
        alerts = []
        for inc in g["incidents"]:
            row = next((rows[e] for e in inc["events"] if e in rows), None)
            if row is None:
                key = inc["events"][0]
                row = Case(id=run + key, run=run, info=cases.blank(key, inc["created"]))
                db.add(row)
                rows[key] = row
            info = dict(row.info)
            kind = notify.due(inc, info)
            if kind:
                info["notified"] = inc["band"]
                alerts.append((kind, inc))
            if info != row.info:
                row.info = info
            inc["case"] = cases.view(info)
        return alerts

    def rebuild(self):
        """Recompute the graph from the held records, keeping cases."""
        with lock, Session.begin() as db:
            g = self.store.snapshot(self.records)
            alerts = self.attach(db, g, self.run) if self.run else []
            self.graph = g
        for kind, inc in alerts:
            notify.send(kind, inc)

    def update_case(self, id, change, by):
        with lock, Session.begin() as db:
            inc = self.incident(id)
            row = db.get(Case, self.run + inc["case"]["key"])
            users = set(db.scalars(select(User.id)))
            info, changed = cases.apply(dict(row.info), change, by, users)
            if changed:
                row.info = info
                inc["case"] = cases.view(info)
        if changed:
            self.publish("incident_update", dict(items=[inc], removed=[], reset=False))
            if "state" in changed and notify.RANK.index(
                inc["band"]
            ) >= notify.RANK.index(notify.band):
                notify.send("incident.case_updated", inc, by)
        return inc, changed

    def replace(self, events, info=None):
        with lock:
            self.clock = self.live = None
            self.ingest(events, True, info=info)

    def close(self, g):
        """Mark incidents Closed after close_after minutes of simulated silence."""
        if not self.clock:
            return False
        limit = (
            datetime.fromisoformat(self.clock) - timedelta(minutes=self.close_after)
        ).isoformat()
        changed = False
        for inc in g["incidents"]:
            status = "Closed" if inc["created"] < limit else "Active"
            changed |= inc["status"] != status
            inc["status"] = status
        return changed

    def advance(self, clock, events, keep_after=None, live=None, run=None):
        """Continuous mode tick: move the clock, ingest due events, close quiet incidents.

        run names the continuous run that produced the tick. A tick that arrives
        after another run has replaced it is dropped, so it can never prune or
        add to the new run.
        """
        with lock:
            if run is not None and run != self.run:
                return 0
            if live is not None:
                self.live = live
            self.clock = clock
            count = 0
            if events or (
                keep_after
                and self.records
                and self.records[0]["timestamp"] < keep_after
            ):
                count = self.ingest(events, keep_after=keep_after)
            incidents = [dict(i) for i in self.graph.get("incidents", [])]
            if self.close({"incidents": incidents}):
                self.graph = self.graph | {"incidents": incidents}
                self.publish(
                    "incident_update", dict(items=incidents, removed=[], reset=False)
                )
            return count

    def ingest(self, events, reset=False, info=None, keep_after=None, expire=None):
        """Add events and rebuild.

        keep_after drops every held event older than that time; expire
        (dataset, cutoff) drops only events from that dataset older than the
        cutoff, which is how pulled feeds age out.
        """
        with lock, Session.begin() as db:
            run = now() + str(uuid4()) if reset else self.run
            if reset:
                db.add(Run(id=run, info={"demo": demo} | (info or {})))
                db.flush()
            existing = [] if reset else self.records
            if keep_after or expire:

                def stale(v):
                    if keep_after and v["timestamp"] < keep_after:
                        return True
                    return bool(
                        expire
                        and v["attributes"].get("dataset") == expire[0]
                        and v["timestamp"] < expire[1]
                    )

                # Keep an incident whole until its last event goes stale, so
                # closed incidents do not shrink.
                by_id = {v["event_id"]: v for v in existing}
                held = {
                    e
                    for i in self.graph.get("incidents", [])
                    if not all(stale(by_id[x]) for x in i["events"] if x in by_id)
                    for e in i["events"]
                }
                existing = [
                    v for v in existing if not stale(v) or v["event_id"] in held
                ]
            seen = {v["event_id"]: v for v in existing}
            fresh = []
            for v in events:
                key = v["event_id"]
                if key in seen:
                    continue
                v = v | {"ingest_time": now()}
                seen[key] = v
                fresh.append(v)
                db.add(
                    Event(
                        id=run + key,
                        run=run,
                        timestamp=datetime.fromisoformat(v["timestamp"]),
                        ingest_time=datetime.fromisoformat(v["ingest_time"]),
                        info=v,
                    )
                )
            if not fresh and not reset and len(existing) == len(self.records):
                return 0
            records = sorted(seen.values(), key=lambda v: v["timestamp"])
            g = self.store.snapshot(records)
            self.close(g)
            for inc in g["incidents"]:
                version = run + inc["id"] + inc["version"]
                if not db.get(Incident, version):
                    db.add(Incident(id=version, run=run, info=inc))
                    db.flush()
                    for table in ("edges", "predictions"):
                        rows = [
                            dict(id=version + v["id"], incident=version, info=v)
                            for v in g[table]
                            if v["incident"] == inc["id"]
                            and (table == "predictions" or v["type"] != "PREDICTED")
                        ]
                        if rows:
                            db.execute(Base.metadata.tables[table].insert(), rows)
            db.flush()
            alerts = self.attach(db, g, run)
            db.commit()
            old = self.graph
            self.records, self.graph, self.run = records, g, run
            for key, kind in [
                ("nodes", "node_upsert"),
                ("edges", "edge_upsert"),
                ("predictions", "prediction_update"),
                ("incidents", "incident_update"),
            ]:
                before = {v["id"]: v for v in old.get(key, [])}
                delta = [v for v in g[key] if before.get(v["id"]) != v]
                if delta or reset or key == "incidents":
                    self.publish(
                        kind,
                        dict(
                            items=delta,
                            removed=list(before.keys() - {v["id"] for v in g[key]}),
                            reset=reset,
                        ),
                    )
        for kind, inc in alerts:
            notify.send(kind, inc)
        return len(fresh)

    def incident(self, id):
        return find(self.graph["incidents"], id)

    def view(self):
        g = self.graph
        incidents = g["incidents"]
        background = deque(
            (e for e in self.records if e["attributes"].get("background")), maxlen=12
        )
        return dict(
            **g,
            events=[
                public(e) for e in self.records if not e["attributes"].get("background")
            ]
            + [public(e) for e in background],
            status=self.status,
            seq=self.seq,
            run=self.run,
            live=self.live,
            clock=self.clock,
            metrics={
                "Total events": len(self.records),
                "Active incidents": sum(i["status"] == "Active" for i in incidents),
                "Open cases": sum(
                    i.get("case", {}).get("state") != "Resolved" for i in incidents
                ),
                "Critical threats": sum(i["band"] == "Critical" for i in incidents),
                "Avg. confidence": round(
                    sum(i["confidence"] for i in incidents) / max(1, len(incidents)), 1
                ),
                "Predicted hops": len(g["predictions"]),
                "System health": "Online" if self.run else "Starting",
                "Ingest / min": sum(
                    (
                        datetime.now(UTC) - datetime.fromisoformat(e["ingest_time"])
                    ).total_seconds()
                    < 60
                    for e in self.records
                ),
            },
        )


def public(e):
    return {k: v for k, v in e.items() if k != "raw_evidence"} | {
        "hash": digest(e["raw_evidence"])
    }


def find(rows, id):
    for v in rows:
        if v["id"] == id:
            return v
    raise HTTPException(404, "Record not found")


state = Workspace()
