"""Synthetic event sources: the LAB-7 scenario and routine background activity.

noise() turns the generated world (backend/world.py) into daily routines:
badge in, department doors, DHCP and VLAN, logins, small outbound flows,
lunch, badge out, night patrols, plus a few harmless oddities tagged
`benign`. Every background event carries `background: true`.

Routines are shaped so that ordinary behaviour never correlates. The scorer
links two events from the same device less than about six minutes apart
(shared MAC plus shared user clear the 60 point link threshold), so each
device's network events are kept at least GAP apart. Background never touches
LAB-7 doors, VLAN-30 or its external endpoint.
"""

import random
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock

from .events import Input, config, normalize, top
from .scenarios import events

GAP = timedelta(minutes=12)
SAAS = [f"198.51.100.{i}" for i in range(10, 40)]
BACKUP = "198.51.100.200"
GUEST_VLAN = 99
DEFAULTS = dict(
    start="2026-01-06",
    days=1,
    absence=0.04,
    weekend_attendance=0.05,
    lunch=0.4,
    anomalies=6,
)
WORLD = config("world")
DEPTS = WORLD["departments"]
BG = DEFAULTS | WORLD.get("background", {})


def lab():
    return iter(events("LAB-7-CLONED-BADGE"))


def at(day, hhmm, minutes=0):
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(day, clock(h, m), UTC) + timedelta(minutes=minutes)


def event(ts, source, kind, who, action, target, **attrs):
    return Input(
        timestamp=ts,
        source=source,
        entity_type=kind,
        entity_id=who,
        action=action,
        target_id=target,
        attributes={"background": True, **attrs},
        raw_evidence={"generator": "routine", "action": action, "target": target},
    )


def spaced(times, end):
    """Push each time forward so consecutive times are at least GAP apart."""
    out: list = []
    for t in sorted(times):
        if out and t < out[-1] + GAP:
            t = out[-1] + GAP
        if t < end:
            out.append(t)
    return out


def routine(rand, day, user, flags):
    u, b = top["users"][user], top["baseline"][user]
    dept = DEPTS[u["department"]]
    cred, dev = u["credential"], u["device"]
    mac = top["devices"][dev]["mac"]
    n = int(user[2:]) - 2001
    ip = f"10.{dept['vlan']}.{n // 250}.{n % 250 + 2}"
    start = at(day, b["hours"][0], rand.randint(-20, 20))
    end = at(day, b["hours"][1], rand.randint(-20, 20))
    if end <= start:
        end += timedelta(days=1)
    if "late" in flags:
        end = at(day, "22:30", rand.randint(0, 60))
    doors = b["doors"][1:]
    assets = top["acl"].get(f"VLAN-{dept['vlan']}", [])
    out = [
        event(
            start,
            "physical",
            "credential",
            cred,
            "badge_tap",
            "Main Gate",
            direction="entry",
        )
    ]
    if doors:
        out.append(
            event(
                start + timedelta(minutes=rand.randint(2, 6)),
                "physical",
                "credential",
                cred,
                "door_open",
                doors[0],
            )
        )

    lease = start + timedelta(minutes=rand.randint(8, 12))
    span = max(60, int((end - start).total_seconds() // 60) - 45)
    flows = [
        start + timedelta(minutes=30 + rand.randrange(span))
        for _ in range(rand.randint(3, 6))
    ]
    network = spaced([lease, lease + GAP, *flows], end - timedelta(minutes=10))
    net = dict(mac=mac, vlan=dept["vlan"], switch=f"SW-{dept['code']}1")
    for i, t in enumerate(network):
        if i == 0:
            out.append(
                event(
                    t,
                    "network",
                    "device",
                    dev,
                    "dhcp_lease",
                    f"DHCP-{dept['code']}",
                    ip=ip,
                    lease_seconds=36000,
                    **net,
                )
            )
        elif i == 1:
            out.append(
                event(
                    t,
                    "network",
                    "device",
                    dev,
                    "vlan_join",
                    f"VLAN-{dept['vlan']}",
                    **net,
                )
            )
        else:
            share = b["outbound_mb"] / max(1, len(network) - 2)
            out.append(
                event(
                    t,
                    "network",
                    "device",
                    dev,
                    "flow",
                    rand.choice(SAAS),
                    mac=mac,
                    protocol="TLS",
                    asn="AS64500",
                    outbound_mb=round(share * rand.uniform(0.3, 0.9), 1),
                )
            )
    if "guest_vlan" in flags and network:
        t = network[-1] + GAP
        if t < end:
            out.append(
                event(
                    t,
                    "network",
                    "device",
                    dev,
                    "dhcp_lease",
                    "DHCP-GUEST",
                    mac=mac,
                    ip=f"172.16.{n // 250}.{n % 250 + 2}",
                    vlan=GUEST_VLAN,
                    lease_seconds=3600,
                    benign="Laptop on guest Wi-Fi",
                )
            )

    for k in range(rand.randint(2, 4)):
        t = start + timedelta(minutes=15 + rand.randrange(span))
        target = rand.choice([*assets, "SSO-PORTAL", "MAIL"])
        if "typo" in flags and k == 0:
            out.append(
                event(
                    t - timedelta(minutes=1),
                    "identity",
                    "user",
                    user,
                    "login_failed",
                    target,
                    benign="Mistyped password",
                )
            )
        out.append(event(t, "identity", "user", user, "login", target))

    if "foreign_door" in flags:
        other = sorted(
            d
            for d, v in top["doors"].items()
            if d.startswith("D-")
            and d.endswith(("-1", "-2"))
            and d not in top["credentials"][cred]["doors"]
        )
        if other:
            t = start + timedelta(minutes=rand.randrange(span))
            out.append(
                event(
                    t,
                    "physical",
                    "credential",
                    cred,
                    "door_open",
                    rand.choice(other),
                    benign="Meeting in another wing",
                )
            )
    if dept.get("patrol"):
        t = start + timedelta(minutes=30)
        patrol = [d for d in top["credentials"][cred]["doors"] if d != "Main Gate"]
        while patrol and t < end - timedelta(minutes=30):
            out.append(
                event(
                    t, "physical", "credential", cred, "door_open", rand.choice(patrol)
                )
            )
            t += timedelta(minutes=rand.randint(75, 120))
    elif rand.random() < BG["lunch"]:
        t = at(day, "12:15", rand.randint(0, 45))
        if start < t and t + timedelta(minutes=50) < end:
            back = t + timedelta(minutes=rand.randint(30, 50))
            out.append(
                event(
                    t,
                    "physical",
                    "credential",
                    cred,
                    "badge_tap",
                    "Main Gate",
                    direction="exit",
                )
            )
            out.append(
                event(
                    back,
                    "physical",
                    "credential",
                    cred,
                    "badge_tap",
                    "Main Gate",
                    direction="entry",
                )
            )
    out.append(
        event(
            end,
            "physical",
            "credential",
            cred,
            "badge_tap",
            "Main Gate",
            direction="exit",
            **({"benign": "Working late"} if "late" in flags else {}),
        )
    )
    return distinct(rand, out)


def distinct(rand, events):
    """Add seconds and keep one user's events at least 5 s apart.

    Two events of the same user at the same instant score exactly the 60 point
    link threshold (temporal 1.0 plus identity 1.0), so ties are broken.
    """
    events.sort(key=lambda e: e.timestamp)
    last = None
    for e in events:
        t = e.timestamp + timedelta(seconds=rand.randint(0, 59))
        if last and t < last + timedelta(seconds=5):
            t = last + timedelta(seconds=5)
        e.timestamp = last = t
    return events


def extras(rand, day, count):
    out = []
    for v in range(count):
        t = at(day, "09:30", rand.randint(0, 300))
        badge = f"V-{day:%m%d}-{v + 1:02}"
        out.append(
            event(
                t,
                "physical",
                "credential",
                badge,
                "badge_tap",
                "Main Gate",
                direction="entry",
                benign="Registered visitor",
            )
        )
        out.append(
            event(
                t + timedelta(minutes=rand.randint(45, 120)),
                "physical",
                "credential",
                badge,
                "badge_tap",
                "Main Gate",
                direction="exit",
                benign="Registered visitor",
            )
        )
    server = next(iter(top["acl"].get("VLAN-70", [])), "ADM-SRV-01")
    out.append(
        event(
            at(day, "01:30", rand.randint(0, 20)),
            "network",
            "network_asset",
            server,
            "flow",
            BACKUP,
            protocol="TLS",
            asn="AS64501",
            outbound_mb=round(rand.uniform(3500, 5500)),
            benign="Scheduled offsite backup",
        )
    )
    return out


def legacy(seed):
    """Original guest logins, used when the world generator is disabled."""
    rand = random.Random(seed)
    for i in range(2000):
        yield normalize(
            Input(
                timestamp=datetime(2026, 1, 6, 8, tzinfo=UTC)
                + timedelta(seconds=20 * i),
                source="identity",
                entity_type="user",
                entity_id=f"guest-{i % 400}",
                action="login",
                target_id=f"WS-{rand.randrange(100):03}",
                attributes={"background": True},
            )
        )


def noise(seed=7, days=None, start=None):
    """Routine background activity for every generated user, seeded."""
    if not top.get("users"):
        yield from legacy(seed)
        return
    for e in raw_noise(seed, days, start):
        yield normalize(e)


def raw_noise(seed=7, days=None, start=None):
    """The same activity as noise() before normalisation, as Input objects.

    The sensor gateway serves these, so the receiving side normalises and
    pseudonymises them exactly once.
    """
    users = sorted(top.get("users", {}))
    if not users:
        raise ValueError("raw_noise needs the world generator")
    cfg = BG
    rand = random.Random(seed)
    first = date.fromisoformat(start or cfg["start"])
    events = []
    for d in range(days or cfg["days"]):
        day = first + timedelta(days=d)
        weekend = day.weekday() >= 5
        present = [
            u
            for u in users
            if (
                DEPTS[top["users"][u]["department"]].get("shift") == "night"
                or rand.random()
                < (cfg["weekend_attendance"] if weekend else 1 - cfg["absence"])
            )
        ]
        kinds = ["late", "typo", "guest_vlan", "foreign_door"]
        flags: dict[str, set] = {}
        for k in range(min(cfg["anomalies"], len(present)) if not weekend else 0):
            flags.setdefault(rand.choice(present), set()).add(kinds[k % len(kinds)])
        for u in present:
            events.extend(routine(rand, day, u, flags.get(u, set())))
        events.extend(extras(rand, day, 0 if weekend else rand.randint(1, 3)))
    events.sort(key=lambda e: (e.timestamp, e.entity_id, e.action))
    return events
