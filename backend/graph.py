from collections import defaultdict, deque
from datetime import datetime, timedelta
from typing import Protocol

import networkx as nx

from .attack import tags
from .events import digest
from .predict import predictions
from .scoring import c, ceiling, risk, score

# Skip pairs whose best possible score is below the link threshold.
PRUNE = True


class GraphStore(Protocol):
    def snapshot(self, records: list[dict]) -> dict: ...


def time(e):
    return datetime.fromisoformat(e["timestamp"])


def edge(src, dst, kind, events, rule="OBS", **kwargs):
    ids = [e["event_id"] for e in events]
    v = dict(
        id="E-" + digest([src, dst, kind, ids, rule])[:14],
        source=src,
        target=dst,
        type=kind,
        evidence_ids=ids,
        timestamp=events[-1]["timestamp"],
        confidence=100,
        dimension_scores={},
        rule_id=rule,
        rule_version=c["version"],
        reason=events[-1]["action"],
        incident="",
    )
    return v | kwargs


def correlate(records: list[dict]):
    index: dict[tuple, deque] = defaultdict(lambda: deque(maxlen=c["cap"]))
    leases: dict[str, tuple] = {}
    clusters = nx.DiGraph()
    rejected: list[dict] = []
    stamps = [time(e) for e in records]
    for j, e in enumerate(records):
        a = e["attributes"]
        now = stamps[j]
        if a["ip"]:
            if e["action"] == "dhcp_lease":
                leases[a["ip"]] = (
                    now + timedelta(seconds=a["lease_seconds"]),
                    e["entity_id"],
                    a["mac"],
                )
            elif a["ip"] in leases and not a["device"]:
                expiry, device, mac = leases[a["ip"]]
                if now < expiry:
                    e["entity_id"] = a["device"] = device
                    e["entity_type"] = "device"
                    a["mac"] = mac
        keys = [
            (k, a[k])
            for k in (
                "user_id",
                "credential_id",
                "mac",
                "ip",
                "device",
                "zone",
                "vlan",
                "fingerprint",
                "department",
            )
            if a[k]
        ]
        keys.append(("target", e["target_id"]))
        candidates = sorted({i for k in keys for i in index[k]}, reverse=True)[
            : c["cap"]
        ]
        for i in candidates:
            prev = records[i]
            dt = (now - stamps[i]).total_seconds()
            if dt > c["window"]:
                break
            decoy = a.get("decoy") or prev["attributes"].get("decoy")
            if PRUNE and not decoy and ceiling(prev, e) < c["link"]:
                continue
            s = score(prev, e, dt)
            if s["gate"] and s["confidence"] >= c["link"]:
                clusters.add_edge(i, j, **s)
                break
            if decoy:
                rejected.append(dict(events=[prev["event_id"], e["event_id"]], **s))
        for k in keys:
            index[k].append(j)
    return clusters, rejected


class NetworkStore:
    def snapshot(self, records: list[dict]) -> dict:
        records = sorted(
            [e | {"attributes": e["attributes"].copy()} for e in records],
            key=lambda e: (time(e), e["event_id"]),
        )
        graph = nx.MultiDiGraph()
        clusters, rejected = correlate(records)
        incidents: list[dict] = []

        def node(id, kind, e, inc="", risk=0, predicted=False):
            if id not in graph:
                graph.add_node(
                    id,
                    id=id,
                    type=kind,
                    label=id,
                    risk=0,
                    created=e["timestamp"],
                    updated=e["timestamp"],
                    events=[],
                    incidents=[],
                    predicted=predicted,
                )
            n = graph.nodes[id]
            n["risk"] = max(n["risk"], risk)
            n["updated"] = max(n["updated"], e["timestamp"])
            if inc and inc not in n["incidents"]:
                n["incidents"].append(inc)
            if e["event_id"] not in n["events"]:
                n["events"].append(e["event_id"])

        def add(v):
            graph.add_edge(v["source"], v["target"], key=v["id"], **v)

        for e in records:
            src, dst = e["entity_id"], e["target_id"]
            kind, rel = {
                "physical": (
                    "access_point",
                    "OPENED" if e["action"] == "door_open" else "USED",
                ),
                "identity": ("network_asset", "USED"),
                "network": ("external_endpoint", "COMMUNICATED_WITH")
                if e["action"] == "flow"
                else ("network_asset", "CONNECTED_TO"),
            }[e["source"]]
            node(src, e["entity_type"], e)
            node(dst, kind, e)
            add(edge(src, dst, rel, [e]))
            uid = e["attributes"]["user_id"]
            if uid and uid != src:
                node(uid, "user", e)
                add(
                    edge(
                        uid,
                        src,
                        "ASSOCIATED_WITH" if e["entity_type"] == "device" else "USED",
                        [e],
                    )
                )
        for group in sorted(nx.weakly_connected_components(clusters), key=min):
            events = [records[i] for i in sorted(group)]
            links = [
                edge(
                    records[i]["target_id"],
                    records[j]["entity_id"],
                    "FOLLOWED_BY",
                    [records[i], records[j]],
                    "CORR",
                    **v,
                )
                for i, j, v in clusters.subgraph(group).edges(data=True)
            ]
            parts = risk(
                events, links, (time(events[-1]) - time(events[0])).total_seconds()
            )
            if parts["confidence"] < c["incident"]:
                for link in links:
                    add(link)
                continue
            inc = f"INC-{len(incidents) + 1:04}"
            ids = [e["event_id"] for e in events]
            created = (time(events[-1]) + timedelta(seconds=1)).isoformat()
            title = (
                "LAB-7 CLONED BADGE"
                if any(e["attributes"].get("impossible_presence") for e in events)
                else "Correlated activity"
            )
            incidents.append(
                dict(
                    id=inc,
                    title=title,
                    events=ids,
                    created=created,
                    updated=max(e["ingest_time"] for e in events),
                    status="Active",
                    version=digest([ids, links, parts])[:12],
                    attack=tags(events),
                    **parts,
                )
            )
            for link in links:
                add(link | dict(incident=inc))
            node(inc, "incident", events[-1], inc, parts["risk"])
            add(edge(events[-1]["target_id"], inc, "PART_OF", events, incident=inc))
            for i in sorted(group):
                e = records[i]
                src = e["entity_id"]
                for rid, target, kind, value, why in predictions(e, records[:i]):
                    node(target, kind, e, inc, 0, True)
                    add(
                        edge(
                            src,
                            target,
                            "PREDICTED",
                            [e],
                            rid,
                            incident=inc,
                            confidence=value,
                            reason=why,
                        )
                    )
            for _, _, v in graph.edges(data=True):
                if v["evidence_ids"][0] in ids and v["type"] != "PREDICTED":
                    v["incident"] = inc
                    for k in ("source", "target"):
                        n = graph.nodes[v[k]]
                        if inc not in n["incidents"]:
                            n["incidents"].append(inc)
                        n["risk"] = max(n["risk"], parts["risk"])
        edges = [v for _, _, v in graph.edges(data=True)]
        return dict(
            nodes=list(dict(graph.nodes(data=True)).values()),
            edges=edges,
            incidents=incidents,
            predictions=[v for v in edges if v["type"] == "PREDICTED"],
            rejected=rejected,
        )
