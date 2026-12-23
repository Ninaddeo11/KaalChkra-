from collections import deque
from datetime import UTC, datetime
from threading import RLock
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import select

from .db import Session
from .events import digest
from .graph import GraphStore, NetworkStore
from .schema_v1 import Base, Event, Incident, Run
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
                self.records = list(
                    db.scalars(
                        select(Event.info)
                        .where(Event.run == self.run)
                        .order_by(Event.timestamp)
                    )
                )
                self.graph = self.store.snapshot(self.records)
                self.status = "Restored"
                return
        self.replace([*noise(), *lab()] if demo else [])

    def replace(self, events):
        with lock:
            self.ingest(events, True)

    def ingest(self, events, reset=False):
        with lock, Session.begin() as db:
            run = now() + str(uuid4()) if reset else self.run
            if reset:
                db.add(Run(id=run, info={"demo": demo}))
                db.flush()
            existing = [] if reset else self.records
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
            if not fresh and not reset:
                return 0
            records = sorted(seen.values(), key=lambda v: v["timestamp"])
            g = self.store.snapshot(records)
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
            metrics={
                "Total events": len(self.records),
                "Active incidents": len(incidents),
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
