"""Analyst case workflow attached to incidents.

Incidents are recomputed from events on every ingest, and their INC- numbers
can shift. A case is therefore keyed by the incident's first event when the
case was opened, and follows whichever incident still contains that event.
"""

from datetime import UTC, datetime
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

STATES = ["New", "Acknowledged", "Investigating", "Resolved"]
VERDICTS = ["true_positive", "false_positive", "benign"]
MAX_NOTES = 100


class Change(BaseModel):
    state: Literal["New", "Acknowledged", "Investigating", "Resolved"] | None = None
    owner: str | None = Field(None, pattern=r"^[\w.-]{0,48}$")
    verdict: Literal["true_positive", "false_positive", "benign"] | None = None
    note: str | None = Field(None, min_length=1, max_length=1000)
    revision: int | None = None


def now():
    return datetime.now(UTC).isoformat()


def blank(key, opened):
    return dict(
        key=key,
        state="New",
        owner="",
        verdict=None,
        notes=[],
        history=[],
        opened=opened,
        revision=0,
        notified=None,
    )


def apply(case, change: Change, by, users):
    """Return the updated case and the fields that changed.

    users is the set of known usernames, for checking owner. Raises 409 on a
    stale revision or a change that would leave the case inconsistent.
    """
    if change.revision is not None and change.revision != case["revision"]:
        raise HTTPException(409, "Case changed since you loaded it; reload and retry")
    case = case | dict(notes=list(case["notes"]), history=list(case["history"]))
    at = now()
    changed = []

    def put(field, value):
        if case[field] != value:
            case["history"].append(
                dict(at=at, by=by, field=field, old=case[field], new=value)
            )
            case[field] = value
            changed.append(field)

    if change.owner is not None:
        if change.owner and change.owner not in users:
            raise HTTPException(422, "Unknown owner")
        put("owner", change.owner)
    state = change.state or case["state"]
    if state != "Resolved":
        if change.verdict is not None:
            raise HTTPException(422, "Set a verdict only when resolving")
        put("verdict", None)  # reopening clears the old verdict
    else:
        verdict = change.verdict or case["verdict"]
        if verdict is None:
            raise HTTPException(422, "Resolving needs a verdict")
        put("verdict", verdict)
    put("state", state)
    if change.note:
        if len(case["notes"]) >= MAX_NOTES:
            raise HTTPException(409, f"A case holds at most {MAX_NOTES} notes")
        case["notes"].append(dict(at=at, by=by, text=change.note.strip()))
        changed.append("note")
    if changed:
        case["revision"] += 1
    return case, changed


def view(case):
    """The case as clients see it: the alert bookkeeping stays server-side."""
    return {k: v for k, v in case.items() if k != "notified"}
