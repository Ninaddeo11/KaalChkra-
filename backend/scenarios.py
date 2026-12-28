"""Scenario library: attacks and controls as YAML templates.

Each scenarios/*.yaml file holds a name, title, kind (attack or control),
summary, optional roles, a start time, events and the expected outcome.

Events are lists: [time, source, entity_type, entity_id, action, target,
attributes]. Time is either an ISO timestamp (fixed fixtures such as LAB-7)
or seconds after the scenario start. Strings may contain placeholders such
as {victim.credential} or {external}, bound from the generated world with a
seeded random generator, so one template yields a different victim and time
for each seed. A string that is only a placeholder keeps the bound value's
type, so '{victim.vlan}' stays an integer.
"""

import random
import re
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import yaml

from .events import Input, config, normalize, top
from .world import settings

FOLDER = Path("scenarios")
BANDS = ["Low", "Medium", "High", "Critical"]
TOKEN = re.compile(r"\{(\w+)(?:\.(\w+))?\}")
WORLD = settings(config("world"))
DEPTS = WORLD["departments"]


def catalogue():
    """All scenarios by name, read fresh so new files appear without restart."""
    out = {}
    for path in sorted(FOLDER.glob("*.yaml")):
        with open(path, encoding="utf8") as f:
            spec = yaml.safe_load(f)
        if isinstance(spec, list):
            spec = dict(name=path.stem.upper(), events=spec)
        spec.setdefault("title", spec["name"])
        spec.setdefault("kind", "attack")
        spec.setdefault("summary", "")
        spec.setdefault("expected", {})
        out[spec["name"]] = spec
    return out


def public(spec):
    keys = ("name", "title", "kind", "summary", "expected")
    return {k: spec[k] for k in keys} | {"events": len(spec["events"])}


def person(user):
    u, b = top["users"][user], top["baseline"][user]
    d = DEPTS[u["department"]]
    vlan = d["vlan"]
    assets = sorted(
        top["acl"].get(f"VLAN-{vlan}", []),
        key=lambda a: (-top["assets"].get(a, 1), a),
    )
    secure = f"D-{d['code']}-S"
    return dict(
        user=user,
        credential=u["credential"],
        device=u["device"],
        mac=top["devices"][u["device"]]["mac"],
        department=u["department"],
        code=d["code"],
        vlan=vlan,
        switch=f"SW-{d['code']}1",
        door=(b["doors"][1:] or ["Main Gate"])[0],
        secure=secure
        if secure in top["doors"]
        else (b["doors"][1:] or ["Main Gate"])[0],
        asset=(assets or ["SSO-PORTAL"])[0],
        asset2=(assets[1:] or assets or ["SSO-PORTAL"])[0],
    )


def eligible(rule, chosen):
    """Generated day-shift users matching a role rule, in a stable order."""
    out = []
    for user, u in sorted(top.get("users", {}).items()):
        d = DEPTS[u["department"]]
        if d.get("shift") == "night" or user in {p["user"] for p in chosen.values()}:
            continue
        if "department" in rule and u["department"] not in rule["department"]:
            continue
        if rule.get("secure") and "secure" not in d:
            continue
        if "title" in rule and u["title"] != rule["title"]:
            continue
        if "same" in rule and u["department"] != chosen[rule["same"]]["department"]:
            continue
        if "different" in rule and u["department"] in {
            chosen[k]["department"] for k in rule["different"]
        }:
            continue
        out.append(user)
    return out


def bind(spec, seed):
    rand = random.Random(f"{spec['name']}:{seed}")
    ctx: dict = {}
    for role, rule in (spec.get("roles") or {}).items():
        pool = eligible(rule, ctx)
        if pool:
            ctx[role] = person(rand.choice(pool))
        elif "fallback" in rule:
            ctx[role] = dict(rule["fallback"])
        else:
            raise ValueError(f"{spec['name']}: no user for role {role}")
    octets = [2 | (rand.randrange(256) & 0xFE)] + [
        rand.randrange(256) for _ in range(5)
    ]
    ctx |= dict(
        seed=seed,
        rogue=f"LT-X{rand.randrange(10_000):04}",
        rogue_mac=":".join(f"{o:02X}" for o in octets),
        external=f"203.0.113.{rand.choice([n for n in range(100, 200)])}",
    )
    return ctx, rand


def fill(value, ctx):
    if isinstance(value, dict):
        return {k: fill(v, ctx) for k, v in value.items()}
    if isinstance(value, list):
        return [fill(v, ctx) for v in value]
    if not isinstance(value, str):
        return value

    def look(m):
        v = ctx[m.group(1)]
        return v[m.group(2)] if m.group(2) else v

    whole = TOKEN.fullmatch(value)
    if whole:
        return look(whole)
    return TOKEN.sub(lambda m: str(look(m)), value)


def start_time(spec, rand):
    s = spec.get("start") or {}
    day = date.fromisoformat(WORLD.get("background", {}).get("start", "2026-01-06"))
    h, m = map(int, s.get("time", "02:00").split(":"))
    base = datetime(day.year, day.month, day.day, h, m, tzinfo=UTC)
    base += timedelta(days=s.get("day", 1))
    return base + timedelta(seconds=rand.randint(0, s.get("jitter", 0)))


def events(name, seed=7, days=0, raw=False):
    """Bound, normalised events; days moves the whole scenario by whole days.

    raw=True returns the Input objects before normalisation.
    """
    spec = catalogue()[name]
    ctx, rand = bind(spec, seed)
    shift = timedelta(days=days)
    t0 = start_time(spec, rand) + shift
    out = []
    for t, src, kind, who, act, target, attrs in spec["events"]:
        if isinstance(t, (int, float)):
            ts = (t0 + timedelta(seconds=t)).strftime("%Y-%m-%dT%H:%M:%SZ")
        elif days:
            moved = datetime.fromisoformat(str(t).replace("Z", "+00:00")) + shift
            ts = moved.strftime("%Y-%m-%dT%H:%M:%SZ")
        else:
            ts = str(t)
        target = fill(target, ctx)
        out.append(
            Input(
                timestamp=ts,
                source=src,
                entity_type=kind,
                entity_id=fill(who, ctx),
                action=act,
                target_id=target,
                attributes=fill(attrs or {}, ctx),
                raw_evidence={"reader": target, "recorded": ts, "action": act},
            )
        )
    return out if raw else [normalize(e) for e in out]


def check(name, graph, ids):
    """Compare a snapshot with a scenario's expected outcome; return problems."""
    exp = catalogue()[name]["expected"]
    mine = [i for i in graph["incidents"] if set(i["events"]) & ids]
    problems = []
    if exp.get("incident") and not mine:
        problems.append("expected an incident, none formed")
    if not exp.get("incident") and mine:
        problems.append(f"expected no incident, got {[i['band'] for i in mine]}")
    if mine and "band" in exp:
        best = max(BANDS.index(i["band"]) for i in mine)
        if best < BANDS.index(exp["band"]):
            problems.append(f"band {BANDS[best]} below {exp['band']}")
    rules = {
        p["rule_id"]
        for p in graph["predictions"]
        if p["incident"] in {i["id"] for i in mine}
    }
    missing = set(exp.get("rules", [])) - rules
    if missing:
        problems.append(f"missing predictions {sorted(missing)}")
    found = {t["id"] for i in mine for t in i.get("attack", [])}
    missing = set(exp.get("attack", [])) - found
    if missing:
        problems.append(f"missing techniques {sorted(missing)}")
    if exp.get("decoys_rejected") and not any(
        set(r["events"]) & ids for r in graph["rejected"]
    ):
        problems.append("expected a rejected decoy pair")
    return problems
