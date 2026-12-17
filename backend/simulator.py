import random
from datetime import UTC, datetime, timedelta

import yaml

from .events import Input, normalize


def lab():
    with open("scenarios/lab7_cloned_badge.yaml", encoding="utf8") as f:
        for ts, src, kind, who, act, target, attrs in yaml.safe_load(f):
            yield normalize(
                Input(
                    timestamp=ts,
                    source=src,
                    entity_type=kind,
                    entity_id=who,
                    action=act,
                    target_id=target,
                    attributes=attrs,
                    raw_evidence={"reader": target, "recorded": ts, "action": act},
                )
            )


def noise(seed=7):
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
