"""Replay external CSV or JSONL files into POST /v1/events.

A mapping YAML (mappings/*.yaml) says how each source row becomes a
Kaalchakra event. Rows are mapped and validated against the event schema
locally, rejected rows are reported with a reason, and valid events are sent
in batches with optional rate limiting and a time shift.

Mapping keys:
  name, format (csv | jsonl), header (csv has a header row, default true),
  columns (csv field names when there is no header), delimiter,
  where ({field: [allowed values]}; other rows are skipped),
  timestamp ({field, format} for strptime, {field, epoch: seconds, base} for
  offsets from a base time, or {field} for ISO 8601), timezone (UTC default),
  event (source, entity_type, entity_id, action, target_id, location,
  severity, attributes), passthrough (true: rows already hold event fields).

Values inside event are literals, strings with {field} placeholders, or
{field, map, default, type, scale, host}. A map without a matching key and
without a default skips the row.

Usage:
  python scripts/feed.py samples/cert_logon.csv --mapping cert_logon
  python scripts/feed.py data.csv --mapping my.yaml --dry-run
The password is read from KAAL_PASSWORD or prompted.
"""

import argparse
import csv
import getpass
import json
import os
import re
import sys
import time
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import yaml
from pydantic import ValidationError

from .events import Input

MAPPINGS = Path("mappings")
MAX_BATCH = 2000
ID_LIMIT = 100
TOKEN = re.compile(r"\{([^{}]+)\}")
FIELDS = set(Input.model_fields)


class Skip(Exception):
    """A row the mapping deliberately leaves out."""


def load_mapping(name):
    path = Path(name)
    if not path.suffix:
        path = MAPPINGS / f"{name}.yaml"
    with open(path, encoding="utf8") as f:
        spec = yaml.safe_load(f)
    spec.setdefault("name", path.stem)
    spec.setdefault("format", "csv")
    return spec


def rows(path, spec):
    """Yield (line number, row dict) from a CSV or JSONL file.

    path may also be an open text stream, such as a downloaded feed body.
    """
    if hasattr(path, "read"):
        yield from read(path, spec)
        return
    with open(path, encoding="utf8", newline="") as f:
        yield from read(f, spec)


def read(f, spec):
    """Yield (line number, row dict) from an open text stream."""
    if spec["format"] == "jsonl":
        for n, line in enumerate(f, 1):
            if line.strip():
                yield n, json.loads(line)
        return
    delimiter = spec.get("delimiter", ",")
    if spec.get("header", True):
        reader = csv.DictReader(f, delimiter=delimiter)
        for n, row in enumerate(reader, 2):
            yield n, {k.strip(): (v or "").strip() for k, v in row.items() if k}
    else:
        columns = spec["columns"]
        for n, values in enumerate(csv.reader(f, delimiter=delimiter), 1):
            if values:
                yield n, dict(zip(columns, (v.strip() for v in values)))


def field(row, name):
    if name not in row:
        raise KeyError(f"missing field {name!r}")
    return row[name]


def value(spec, row):
    if isinstance(spec, dict) and "field" in spec:
        raw = field(row, spec["field"])
        if "map" in spec:
            if raw in spec["map"]:
                raw = spec["map"][raw]
            elif "default" in spec:
                raw = spec["default"]
            else:
                raise Skip(f"{spec['field']}={raw!r} not mapped")
        if spec.get("host"):
            raw = urlsplit(raw if "//" in raw else "//" + raw).hostname or raw
        kind = spec.get("type")
        if kind in ("int", "float") or "scale" in spec:
            raw = float(raw) * spec.get("scale", 1)
            raw = int(raw) if kind == "int" else round(raw, 6)
        return raw
    if isinstance(spec, dict):
        return {k: value(v, row) for k, v in spec.items()}
    if isinstance(spec, list):
        return [value(v, row) for v in spec]
    if isinstance(spec, str):
        return TOKEN.sub(lambda m: str(field(row, m.group(1))), spec)
    return spec


def zone(spec):
    tz = spec.get("timezone", "UTC")
    if tz == "UTC":
        return UTC
    sign = -1 if tz.startswith("-") else 1
    h, m = map(int, tz.lstrip("+-").split(":"))
    return timezone(sign * timedelta(hours=h, minutes=m))


def moment(spec, row):
    ts = spec["timestamp"]
    raw = field(row, ts["field"])
    if "epoch" in ts:
        base = datetime.fromisoformat(ts.get("base", "1970-01-01T00:00:00+00:00"))
        unit = {"seconds": 1, "milliseconds": 0.001}[ts["epoch"]]
        return base + timedelta(seconds=float(raw) * unit)
    if "format" in ts:
        t = datetime.strptime(raw, ts["format"])
    else:
        t = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=zone(spec))


def convert(spec, row):
    """One source row to Input keyword arguments; raises Skip, KeyError, ValueError."""
    if any(
        str(row.get(k, "")) not in map(str, v)
        for k, v in (spec.get("where") or {}).items()
    ):
        raise Skip("filtered by where")
    if spec.get("passthrough"):
        event = {k: v for k, v in row.items() if k in FIELDS}
    else:
        event = value(spec["event"], row)
        event["timestamp"] = moment(spec, row)
    for key in ("entity_id", "target_id"):
        if isinstance(event.get(key), str):
            event[key] = event[key][:ID_LIMIT]
    if not spec.get("passthrough"):
        event["raw_evidence"] = {"dataset": spec["name"], "row": row}
    return event


def mapped(path, spec, shift_to=None, background=False, limit=None):
    """Yield (line, Input or None, problem) for every row of the file."""
    shift = None
    count = 0
    for line, row in rows(path, spec):
        if limit is not None and count >= limit:
            return
        try:
            event = convert(spec, row)
            event.setdefault("attributes", {})
            event["attributes"]["dataset"] = spec["name"]
            if background:
                event["attributes"]["background"] = True
            item = Input(**event)
        except Skip as e:
            yield line, None, f"skipped: {e}"
            continue
        except (KeyError, ValueError, TypeError, ValidationError) as e:
            yield line, None, f"rejected: {str(e).splitlines()[0]}"
            continue
        if shift_to is not None:
            if shift is None:
                shift = shift_to - item.timestamp
            item.timestamp = item.timestamp + shift
        count += 1
        yield line, item, None


def send(client, events, batch=500, rate=0.0, log=print):
    """POST events in batches; returns (sent, accepted)."""
    batch = max(1, min(batch, MAX_BATCH))
    sent = accepted = 0
    started = time.monotonic()
    chunk: list = []

    def flush():
        nonlocal sent, accepted
        body = [e.model_dump(mode="json", exclude_unset=True) for e in chunk]
        res = client.post("/v1/events", json=body)
        if res.status_code != 200:
            raise RuntimeError(
                f"batch at {sent} failed: {res.status_code} {res.text[:200]}"
            )
        sent += len(chunk)
        accepted += res.json()["accepted"]
        chunk.clear()
        log(f"sent {sent} accepted {accepted}")
        if rate:
            ahead = sent / rate - (time.monotonic() - started)
            if ahead > 0:
                time.sleep(ahead)

    for e in events:
        chunk.append(e)
        if len(chunk) >= batch:
            flush()
    if chunk:
        flush()
    return sent, accepted


def login(client, username, password):
    res = client.post("/v1/login", json={"username": username, "password": password})
    if res.status_code != 200:
        raise RuntimeError(f"login failed: {res.status_code}")


def main(argv=None):
    p = argparse.ArgumentParser(description="Replay CSV or JSONL into Kaalchakra.")
    p.add_argument("file")
    p.add_argument("--mapping", required=True, help="name in mappings/ or a YAML path")
    p.add_argument("--url", default="http://127.0.0.1:8000")
    p.add_argument("--username", default="admin")
    p.add_argument("--batch", type=int, default=500)
    p.add_argument("--rate", type=float, default=0, help="max events per second")
    p.add_argument("--limit", type=int, help="stop after this many valid events")
    p.add_argument("--shift-to", help="move the first event to this ISO time")
    p.add_argument(
        "--as-background", action="store_true", help="hide from Recent views"
    )
    p.add_argument(
        "--rejects", help="write skipped and rejected rows to this JSONL file"
    )
    p.add_argument("--dry-run", action="store_true", help="map and validate only")
    a = p.parse_args(argv)

    spec = load_mapping(a.mapping)
    shift = (
        datetime.fromisoformat(a.shift_to.replace("Z", "+00:00"))
        if a.shift_to
        else None
    )
    problems = {"skipped": 0, "rejected": 0}
    out = open(a.rejects, "w", encoding="utf8") if a.rejects else None
    preview: list = []

    def valid():
        for line, item, problem in mapped(
            a.file, spec, shift, a.as_background, a.limit
        ):
            if problem:
                problems[problem.split(":")[0]] += 1
                if out:
                    out.write(json.dumps({"line": line, "problem": problem}) + "\n")
                continue
            if len(preview) < 3:
                preview.append(item.model_dump(mode="json", exclude_unset=True))
            yield item

    try:
        if a.dry_run:
            total = sum(1 for _ in valid())
            print(json.dumps(preview, indent=2))
            print(
                f"{total} valid, {problems['skipped']} skipped, {problems['rejected']} rejected"
            )
            return 0
        import httpx

        password = os.getenv("KAAL_PASSWORD") or getpass.getpass("Password: ")
        with httpx.Client(base_url=a.url, timeout=120) as client:
            login(client, a.username, password)
            sent, accepted = send(client, valid(), a.batch, a.rate)
        print(
            f"{sent} sent, {accepted} accepted, {sent - accepted} duplicates, "
            f"{problems['skipped']} skipped, {problems['rejected']} rejected"
        )
        return 0
    finally:
        if out:
            out.close()


if __name__ == "__main__":
    sys.exit(main())
