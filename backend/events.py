import hashlib
import hmac
import json
import os
import re
from datetime import UTC, datetime
from typing import Literal

import yaml
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .world import build


def config(name):
    with open("config/" + name + ".yaml", encoding="utf8") as f:
        return yaml.safe_load(f)


top = build(config("topology"), config("world"))


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def alias(value):
    return (
        "REF-"
        + hmac.new(
            (os.getenv("JWT_SECRET") or "synthetic").encode(), value.encode(), "sha256"
        ).hexdigest()[:12]
        if value
        else ""
    )


class Attributes(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    user_id: str = ""
    credential_id: str = ""
    associated_device: str = ""
    mac: str = ""
    ip: str = ""
    lease_seconds: int = Field(default=3600, ge=0)
    vlan: int | None = None
    switch: str = ""
    fingerprint: str = ""
    department: str = ""
    role: str = ""
    asn: str = ""
    zone: str = ""
    z: dict[str, float] = {}
    criticality: int = Field(default=1, ge=1, le=5)
    outbound_mb: float = 0
    compromised: bool = False
    unusual: bool = False
    randomized: bool = False


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str | None = None
    timestamp: AwareDatetime
    ingest_time: AwareDatetime | None = None
    source: Literal["physical", "network", "identity"]
    entity_type: Literal[
        "user",
        "credential",
        "access_point",
        "device",
        "network_asset",
        "external_endpoint",
    ]
    entity_id: str = Field(min_length=1, max_length=100)
    action: Literal[
        "badge_tap",
        "door_open",
        "door_denied",
        "dhcp_lease",
        "vlan_join",
        "flow",
        "login",
        "login_failed",
    ]
    target_id: str = Field(min_length=1, max_length=100)
    location: str = ""
    severity: int = Field(default=1, ge=0, le=5)
    raw_evidence: dict = {}
    attributes: Attributes = Attributes()
    schema_version: Literal["1.0"] = "1.0"

    @model_validator(mode="after")
    def check(self):
        if self.attributes.mac and not re.fullmatch(
            "[0-9a-fA-F]{12}", re.sub("[:-]", "", self.attributes.mac)
        ):
            raise ValueError("Invalid MAC")
        return self


def normalize(e):
    d = e.model_dump(mode="json")
    d["original_timestamp"] = d["timestamp"]
    d["source_event_id"] = e.event_id
    d["timestamp"] = e.timestamp.astimezone(UTC).isoformat()
    a = d["attributes"]
    cred = e.entity_id if e.entity_type == "credential" else a["credential_id"]
    device = e.entity_id if e.entity_type == "device" else a["associated_device"]
    owner = top["devices"].get(device, {})
    user = (
        e.entity_id
        if e.entity_type == "user"
        else a["user_id"]
        or top["credentials"].get(cred, {}).get("user", "")
        or owner.get("user", "")
    )
    base = top["baseline"].get(user, {})
    door = top["doors"].get(e.target_id, {})
    mac = re.sub("[:-]", "", a["mac"] or owner.get("mac", "")).upper()
    a.update(
        mac=":".join(mac[i : i + 2] for i in range(0, len(mac), 2)),
        user_id=alias(user),
        credential_id=alias(cred),
        device=device,
        zone=door.get("zone", a["zone"]),
        allowed=top["credentials"].get(cred, {}).get("doors", []),
        criticality=max(
            a["criticality"],
            door.get("sensitivity", 1),
            top["assets"].get(e.target_id, 1),
        ),
    )
    a["unusual"] = a["unusual"] or bool(
        base
        and (
            (door and e.target_id not in base["doors"])
            or (a["vlan"] and a["vlan"] != base["vlan"])
            or a["outbound_mb"] > base["outbound_mb"]
        )
    )
    if e.entity_type in ("credential", "user"):
        d["entity_id"] = alias(e.entity_id)
    d["event_id"] = (
        "EV-"
        + digest(
            [
                d["timestamp"],
                e.source,
                d["entity_id"],
                e.action,
                e.target_id,
                a,
                e.raw_evidence,
            ]
        )[:18]
    )
    d["ingest_time"] = datetime.now(UTC).isoformat()
    return d
