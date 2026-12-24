"""Continuous live mode: a simulated clock that never stops.

The runner advances a simulated clock by real elapsed time times the warp
factor, generates background activity one day ahead, schedules a few library
scenarios per simulated day at the time of day each was designed for, and
ingests every due event once per tick. The workspace keeps only the last
retain_hours of simulated time in memory and closes incidents that stay quiet
for close_after_minutes, so a run can go on indefinitely.

Scenarios keep their own time of day because templates such as the late
worker control are calibrated for hours when the victim's routine is idle.
"""

import asyncio
import heapq
import random
from datetime import UTC, date, datetime, timedelta
from time import monotonic

from .events import config
from .scenarios import catalogue
from .scenarios import events as scenario_events
from .simulator import BG, noise

DEFAULTS = dict(
    warp=60,
    warps=[1, 10, 60, 300],
    start_time="07:45",
    tick_seconds=2,
    scenarios_per_day=2,
    control_share=0.25,
    retain_hours=12,
    close_after_minutes=120,
)
CFG = DEFAULTS | config("world").get("live", {})
LOG = 20


def stamp(t):
    return t.replace(microsecond=0).isoformat()


class Live:
    def __init__(self, seed=7, warp=None):
        self.seed = seed
        self.warp = warp or CFG["warp"]
        if self.warp not in CFG["warps"]:
            raise ValueError(f"warp must be one of {CFG['warps']}")
        h, m = map(int, CFG["start_time"].split(":"))
        self.first = date.fromisoformat(BG["start"])
        self.clock = datetime(
            self.first.year, self.first.month, self.first.day, h, m, tzinfo=UTC
        )
        self.rand = random.Random(f"live:{seed}")
        self.pending: list = []
        self.count = 0
        self.days = 0
        self.injected: list[dict] = []

    def push(self, events):
        for e in events:
            heapq.heappush(self.pending, (e["timestamp"], self.count, e))
            self.count += 1

    def plan(self, d):
        """Background for day d plus scenarios moved onto day d."""
        day = self.first + timedelta(days=d)
        self.push(noise(self.seed * 10_000 + d, days=1, start=day.isoformat()))
        specs = list(catalogue().values())
        attacks = [s for s in specs if s["kind"] == "attack"]
        controls = [s for s in specs if s["kind"] == "control"]
        chosen: set = set()
        for _ in range(CFG["scenarios_per_day"]):
            pool = (
                controls
                if controls and self.rand.random() < CFG["control_share"]
                else attacks
            )
            pool = [s for s in pool if s["name"] not in chosen] or pool
            spec = self.rand.choice(pool)
            chosen.add(spec["name"])
            seed = self.rand.randrange(1_000_000)
            events = scenario_events(spec["name"], seed, days=d)
            if not events or events[0]["timestamp"] < stamp(self.clock):
                continue
            self.push(events)
            self.injected.append(
                dict(
                    name=spec["name"],
                    title=spec["title"],
                    kind=spec["kind"],
                    seed=seed,
                    at=events[0]["timestamp"],
                    events=len(events),
                )
            )
            self.injected = self.injected[-LOG:]

    def step(self, seconds):
        """Advance by real seconds; return the clock and the events now due."""
        self.clock += timedelta(seconds=seconds * self.warp)
        # Keep one whole day planned ahead of the clock.
        while self.first + timedelta(days=self.days - 1) <= self.clock.date():
            self.plan(self.days)
            self.days += 1
        key = stamp(self.clock)
        due = []
        while self.pending and self.pending[0][0] <= key:
            due.append(heapq.heappop(self.pending)[2])
        return key, due

    def keep_after(self):
        return stamp(self.clock - timedelta(hours=CFG["retain_hours"]))

    def info(self):
        upcoming = [i for i in self.injected if i["at"] > stamp(self.clock)]
        return dict(
            warp=self.warp,
            warps=CFG["warps"],
            seed=self.seed,
            clock=stamp(self.clock),
            retain_hours=CFG["retain_hours"],
            close_after_minutes=CFG["close_after_minutes"],
            injected=[i for i in self.injected if i not in upcoming],
            upcoming=len(upcoming),
        )

    async def run(self, state, run):
        state.close_after = CFG["close_after_minutes"]
        last = monotonic()
        while run == state.run:
            await asyncio.sleep(CFG["tick_seconds"])
            now = monotonic()
            if run != state.run:
                return
            if state.status == "Paused":
                last = now
                continue
            clock, due = self.step(now - last)
            last = now
            await asyncio.to_thread(
                state.advance, clock, due, self.keep_after(), self.info(), run
            )
