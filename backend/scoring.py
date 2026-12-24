from math import exp

from .events import config, top

c = config("correlation")
r = config("risk")


def temporal(dt):
    return exp(-3 * abs(dt) / c["window"]) if abs(dt) <= c["window"] else 0


def anomaly(a):
    return min(1, max(map(abs, a["z"].values()), default=0) / c["z_limit"])


def shared(left, right):
    """Identity and device dimensions of a pair, and whether it mixes physical and network."""
    a, b = left["attributes"], right["attributes"]

    def same(k):
        return bool(a[k] and a[k] == b[k])

    i, d = c["identity"], c["device"]
    mixed = {left["source"], right["source"]} == {"physical", "network"}
    identity = (
        i[0]
        if same("credential_id") or (same("user_id") and not mixed)
        else i[1]
        if same("user_id")
        else i[2]
        if same("department") and same("role")
        else 0
    )
    device = (
        d[0]
        if same("mac")
        else d[1]
        if same("fingerprint")
        else d[2]
        if a["randomized"]
        and b["randomized"]
        and len(a["mac"]) >= 8
        and a["mac"][:8] == b["mac"][:8]
        else 0
    )
    return identity, device, mixed


def ceiling(left, right):
    """Highest confidence the pair could reach: perfect timing and anomaly, best prior.

    A pair whose ceiling is below the link threshold can never link, so the
    correlator skips scoring it. This is exact, not an approximation.
    """
    identity, device, _ = shared(left, right)
    w = c["weights"]
    best = (
        w["temporal"]
        + w["behavioural"]
        + w["identity"] * identity
        + w["device"] * device
    )
    return min(100, 100 * max(1, c["prior"]) * best)


def score(left, right, dt):
    a, b = left["attributes"], right["attributes"]
    identity, device, mixed = shared(left, right)
    dims = dict(
        temporal=temporal(dt),
        identity=identity,
        device=device,
        behavioural=max(anomaly(a), anomaly(b)),
    )
    door = top["doors"].get(left["target_id"], {})
    prior = (
        c["prior"]
        if mixed
        and b["vlan"]
        and b["vlan"] == door.get("vlan")
        and b["switch"] == door.get("switch")
        else 1
    )
    confidence = min(
        100, 100 * prior * sum(v * c["weights"][k] for k, v in dims.items())
    )
    gate = sum(v > c["gate"] for v in dims.values()) >= c["minimum_dimensions"]
    return dict(
        confidence=confidence,
        dimension_scores=dims,
        prior=prior,
        gate=gate,
        reason="Hard gate failed"
        if not gate
        else "Below link threshold"
        if confidence < c["link"]
        else "Shared signals: "
        + ", ".join(k for k, v in dims.items() if v > c["gate"]),
    )


def risk(events, links, span):
    scores = [e["confidence"] for e in links]
    w = r["criticality_weight"]
    parts = dict(
        confidence=max(
            0,
            sum(scores) / len(scores)
            - r["penalty"] * sum(s < r["weak"] for s in scores),
        ),
        severity=w * 20 * max(e["attributes"]["criticality"] for e in events)
        + (1 - w) * 100 * max(r["actions"].get(e["action"], 0) for e in events),
        novelty=100 * max(anomaly(e["attributes"]) for e in events),
        tightness=100 * exp(-span / (2 * c["window"])),
    )
    total = sum(r["weights"][k] * v for k, v in parts.items())
    band = next(
        k
        for k, v in r["bands"].items()
        if total >= v and (k != "Critical" or parts["confidence"] >= r["critical_gate"])
    )
    return dict(**parts, risk=total, band=band)
