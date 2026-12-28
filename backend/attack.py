"""Tag incidents with MITRE ATT&CK techniques and KAALCHAKRA physical tags.

Rules live in config/attack.yaml. Tags come only from an incident's own
events, and each tag names the events that support it.
"""

from collections import Counter

from .events import config

RULES = config("attack")["techniques"]


def url(tag_id):
    if not tag_id.startswith("T"):
        return ""
    return "https://attack.mitre.org/techniques/" + tag_id.replace(".", "/") + "/"


def value(attrs, path):
    for key in path.split("."):
        if not isinstance(attrs, dict):
            return None
        attrs = attrs.get(key)
    return attrs


def holds(cond, e, earlier):
    if "after" in cond:
        return any(v["action"] == cond["after"] for v in earlier)
    v = value(e["attributes"], cond["attr"])
    if "eq" in cond:
        return v == cond["eq"]
    return isinstance(v, int | float) and not isinstance(v, bool) and v >= cond["gte"]


def matches(rule, events):
    hits = [
        e
        for k, e in enumerate(events)
        if e["action"] in rule["actions"]
        and all(holds(c, e, events[:k]) for c in rule.get("all", []))
        and (not rule.get("any") or any(holds(c, e, events[:k]) for c in rule["any"]))
    ]
    if rule.get("same_target") and hits:
        target, _ = Counter(e["target_id"] for e in hits).most_common(1)[0]
        hits = [e for e in hits if e["target_id"] == target]
    if len(hits) < rule.get("min", 1):
        return []
    if len({e["target_id"] for e in hits}) < rule.get("distinct_targets", 1):
        return []
    return hits


def tags(events):
    """Tags for one incident's events, in time order of their first evidence."""
    out = []
    for rule in RULES:
        hits = matches(rule, events)
        if hits:
            out.append(
                dict(
                    id=rule["id"],
                    name=rule["name"],
                    framework=rule["framework"],
                    tactics=rule["tactics"],
                    reason=rule["reason"],
                    url=url(rule["id"]),
                    events=[e["event_id"] for e in hits],
                    first=hits[0]["timestamp"],
                )
            )
    return sorted(out, key=lambda t: (t["first"], t["id"]))
