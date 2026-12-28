import hashlib
import hmac
import json

import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend import notify
from backend.cases import Change, apply, blank
from backend.db import Base, engine
from backend.main import app
from backend.simulator import lab, noise
from backend.state import Workspace

USERS = {"admin", "ana"}


def test_workflow_rules():
    case = blank("EV-1", "2026-01-07T02:21:31+00:00")
    case, changed = apply(
        case, Change(state="Acknowledged", owner="ana"), "admin", USERS
    )
    assert (case["state"], case["owner"], case["revision"]) == (
        "Acknowledged",
        "ana",
        1,
    )
    assert set(changed) == {"state", "owner"}
    assert [h["field"] for h in case["history"]] == ["owner", "state"]
    for bad, status in [
        (Change(state="Resolved"), 422),  # no verdict
        (Change(verdict="benign"), 422),  # verdict before resolving
        (Change(owner="mallory"), 422),  # unknown user
        (Change(state="New", revision=0), 409),  # stale revision
    ]:
        with pytest.raises(HTTPException) as err:
            apply(case, bad, "admin", USERS)
        assert err.value.status_code == status
    case, _ = apply(
        case,
        Change(state="Resolved", verdict="true_positive", revision=1),
        "ana",
        USERS,
    )
    assert (case["state"], case["verdict"]) == ("Resolved", "true_positive")
    case, _ = apply(case, Change(state="Investigating"), "ana", USERS)
    assert case["verdict"] is None, "reopening clears the verdict"
    case, changed = apply(case, Change(note="  Checked CCTV  "), "ana", USERS)
    assert changed == ["note"] and case["notes"][-1]["text"] == "Checked CCTV"
    assert apply(case, Change(), "ana", USERS)[1] == []


def test_case_api():
    Base.metadata.create_all(engine)
    with TestClient(app) as client:

        def login(name):
            res = client.post(
                "/v1/login", json={"username": name, "password": "local-demo"}
            )
            assert res.status_code == 200

        login("admin")
        (inc,) = client.get("/v1/incidents").json()
        assert inc["case"]["state"] == "New" and "notified" not in inc["case"]
        url = f"/v1/incidents/{inc['id']}/case"
        case = client.post(url, json={"state": "Acknowledged", "owner": "admin"}).json()
        assert (case["state"], case["owner"], case["revision"]) == (
            "Acknowledged",
            "admin",
            1,
        )
        assert client.post(url, json={"state": "Resolved"}).status_code == 422
        assert client.post(url, json={"state": "New", "revision": 0}).status_code == 409
        assert client.post("/v1/incidents/INC-9999/case", json={}).status_code == 404
        client.post(
            url, json={"note": "Badge C-4471 used at D-7 while holder off site"}
        )
        # The case survives a full graph rebuild.
        cfg = client.get("/v1/config").json()["correlation"]
        client.post(f"/v1/config?link={cfg['link']}&incident={cfg['incident']}")
        (inc,) = client.get("/v1/incidents").json()
        assert inc["case"]["state"] == "Acknowledged" and len(inc["case"]["notes"]) == 1
        actions = {v["action"] for v in client.get("/v1/audit").json()}
        assert {"case state", "case owner", "case note"} <= actions
        assert client.get("/v1/webhooks").json()["enabled"] is False
        assert client.post("/v1/webhooks/test").status_code == 409
        client.post(
            "/v1/users?role=Viewer",
            json={"username": "viewer2", "password": "local-demo"},
        )
        login("viewer2")
        assert client.post(url, json={"state": "Investigating"}).status_code == 403
        assert client.get("/v1/webhooks").status_code == 403


@pytest.fixture
def hook(monkeypatch):
    seen: list[httpx.Request] = []
    replies: list[int] = []

    def handle(request):
        seen.append(request)
        return httpx.Response(replies.pop(0) if replies else 200)

    monkeypatch.setattr(notify, "url", "http://receiver.test/hook")
    monkeypatch.setattr(notify, "secret", "s3cret")
    monkeypatch.setattr(notify, "backoff", [0, 0, 0])
    monkeypatch.setattr(
        notify, "client", httpx.Client(transport=httpx.MockTransport(handle))
    )
    notify.deliveries.clear()
    return seen, replies


def test_webhook_alerts_once(hook):
    seen, _ = hook
    Base.metadata.create_all(engine)
    w = Workspace()
    w.replace([*noise(), *lab()])
    notify.flush()
    (req,) = seen
    body = json.loads(req.content)
    assert req.headers["X-Kaalchakra-Event"] == body["type"] == "incident.created"
    ts = req.headers["X-Kaalchakra-Timestamp"]
    mac = hmac.new(b"s3cret", f"{ts}.{req.content.decode()}".encode(), hashlib.sha256)
    assert req.headers["X-Kaalchakra-Signature"] == "sha256=" + mac.hexdigest()
    assert body["incident"]["attack"] == ["PHY-01", "T1200", "T1048.002"]
    assert body["text"].endswith("PHY-01, T1200, T1048.002")
    assert body["incident"]["band"] == "Critical" and body["text"].startswith(
        "[Critical]"
    )
    assert "U-1029" not in req.content.decode(), (
        "no entity identifiers leave the server"
    )
    # Re-ingesting and rebuilding do not alert again.
    w.ingest(lab())
    w.rebuild()
    notify.flush()
    assert len(seen) == 1
    # An analyst state change does.
    inc = w.graph["incidents"][0]
    w.update_case(inc["id"], Change(state="Investigating"), "admin")
    notify.flush()
    assert json.loads(seen[-1].content)["type"] == "incident.case_updated"


def test_webhook_retries(hook):
    seen, replies = hook
    replies[:] = [503, 429, 200]
    notify.send("webhook.test")
    notify.flush()
    assert len(seen) == 3
    assert notify.deliveries[0] | {"at": "", "id": ""} == dict(
        id="",
        type="webhook.test",
        incident="",
        at="",
        result="200",
        attempts=3,
        ok=True,
    )
    replies[:] = [400]
    notify.send("webhook.test")
    notify.flush()
    assert notify.deliveries[0]["attempts"] == 1, "client errors are not retried"
    assert notify.status()["target"] == "http://receiver.test/…"


def test_escalation():
    inc = dict(band="High")
    assert notify.due(inc, dict(notified=None)) is None  # webhooks off
    notify.url = "http://receiver.test/hook"
    try:
        assert notify.due(inc, dict(notified=None)) == "incident.created"
        assert notify.due(inc, dict(notified="High")) is None
        assert (
            notify.due(dict(band="Critical"), dict(notified="High"))
            == "incident.escalated"
        )
        assert notify.due(dict(band="Medium"), dict(notified=None)) is None
    finally:
        notify.url = ""
