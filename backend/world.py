"""Seeded synthetic organisation merged under the hand-written topology.

generate(cfg) builds users, credentials, devices, doors, assets, ACLs and
baselines from config/world.yaml. merge(base, world) adds generated entries
only where the hand-written topology has no entry, so fixtures such as LAB-7
keep their exact values. The same seed always yields the same world.
"""

import copy
import os
import random
import sys

import yaml

SECTIONS = ("doors", "assets", "acl", "credentials", "devices", "baseline", "users")
MAX_USERS = 5000
DAY_START = 8 * 60 + 30
NIGHT = ("20:00", "06:00")


def settings(cfg):
    """Apply WORLD_* environment overrides to the loaded config."""
    cfg = dict(cfg)
    if os.getenv("WORLD_ENABLED"):
        cfg["enabled"] = os.environ["WORLD_ENABLED"].lower() not in ("0", "false", "no")
    if os.getenv("WORLD_SEED"):
        cfg["seed"] = int(os.environ["WORLD_SEED"])
    if os.getenv("WORLD_USERS"):
        cfg["users"] = int(os.environ["WORLD_USERS"])
    return cfg


def clock(minutes):
    minutes %= 24 * 60
    return f"{minutes // 60:02}:{minutes % 60:02}"


def headcounts(departments, users):
    """Split users across departments by share, largest remainder first."""
    total = sum(d["share"] for d in departments.values())
    exact = {k: users * d["share"] / total for k, d in departments.items()}
    counts = {k: int(v) for k, v in exact.items()}
    spare = users - sum(counts.values())
    for k in sorted(exact, key=lambda k: (counts[k] - exact[k], k))[:spare]:
        counts[k] += 1
    return counts


def generate(cfg):
    users = int(cfg["users"])
    if not 0 <= users <= MAX_USERS:
        raise ValueError(f"world users must be between 0 and {MAX_USERS}")
    rand = random.Random(cfg["seed"])
    depts = cfg["departments"]
    world: dict = {k: {} for k in SECTIONS}

    common: dict[str, list[str]] = {}
    secure: dict[str, str] = {}
    for name, d in depts.items():
        code, vlan = d["code"], d["vlan"]
        switch = f"SW-{code}1"
        zone = f"{name.title()} Wing"
        common[name] = list(d.get("doors", []))
        for n in range(1, d.get("common_doors", 0) + 1):
            door = f"D-{code}-{n}"
            world["doors"][door] = dict(
                zone=zone, switch=switch, vlan=vlan, sensitivity=d["sensitivity"]
            )
            common[name].append(door)
        if "secure" in d:
            door = f"D-{code}-S"
            world["doors"][door] = dict(
                zone=d["secure"]["zone"],
                switch=switch,
                vlan=vlan,
                sensitivity=d["secure"]["sensitivity"],
                adjacent=[zone],
            )
            secure[name] = door
        assets = [f"{code}-SRV-{i:02}" for i in range(1, len(d["assets"]) + 1)]
        world["assets"].update(zip(assets, d["assets"]))
        world["acl"][name] = [f"VLAN-{vlan}"]
        world["acl"][f"VLAN-{vlan}"] = assets

    patrol = sorted({door for doors in common.values() for door in doors})
    index = 0
    for name, count in headcounts(depts, users).items():
        d = depts[name]
        low, high = d["outbound_mb"]
        for _ in range(count):
            user = f"U-{2001 + index}"
            cred = f"C-{6001 + index}"
            device = f"LT-{2001 + index}"
            mac = "02:4B:43:" + ":".join(
                f"{(index >> s) & 255:02X}" for s in (16, 8, 0)
            )
            lead = rand.random() < cfg.get("lead_share", 0)
            doors = ["Main Gate", *common[name]]
            usual = ["Main Gate", *rand.sample(common[name], min(2, len(common[name])))]
            if d.get("patrol"):
                doors = ["Main Gate", *patrol]
            if lead and name in secure:
                doors.append(secure[name])
            if d.get("shift") == "night":
                hours = list(NIGHT)
            else:
                start = DAY_START + 15 * rand.randint(-4, 4)
                hours = [clock(start), clock(start + 9 * 60 + 15 * rand.randint(-2, 2))]
            world["users"][user] = dict(
                department=name,
                role=name,
                title="lead" if lead else "staff",
                credential=cred,
                device=device,
            )
            world["credentials"][cred] = dict(user=user, doors=doors)
            world["devices"][device] = dict(user=user, mac=mac)
            world["baseline"][user] = dict(
                hours=hours,
                doors=usual,
                vlan=d["vlan"],
                outbound_mb=rand.randint(low, high),
            )
            index += 1
    return world


def merge(base, world):
    """Hand-written entries win; generated ones fill the gaps."""
    merged = copy.deepcopy(base)
    for section in SECTIONS:
        target = merged.setdefault(section, {})
        for key, value in world.get(section, {}).items():
            target.setdefault(key, copy.deepcopy(value))
    return merged


def build(base, cfg):
    cfg = settings(cfg)
    return merge(base, generate(cfg)) if cfg.get("enabled") else copy.deepcopy(base)


def resize(top, base, cfg, users=None, seed=None):
    """Rebuild the shared topology dict in place for another world size.

    Every engine module holds a reference to the same dict, so it is updated
    rather than replaced. Used by benchmarks and evaluation.
    """
    cfg = dict(cfg)
    if users is not None:
        cfg["users"] = users
    if seed is not None:
        cfg["seed"] = seed
    fresh = merge(base, generate(cfg))
    top.clear()
    top.update(fresh)
    return top


def summary(top):
    return {section: len(top.get(section, {})) for section in SECTIONS}


if __name__ == "__main__":
    from .events import config

    cfg = settings(config("world"))
    if len(sys.argv) > 1:
        cfg["seed"] = int(sys.argv[1])
    if len(sys.argv) > 2:
        cfg["users"] = int(sys.argv[2])
    yaml.safe_dump(generate(cfg), sys.stdout, sort_keys=False, width=120)
