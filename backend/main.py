import asyncio
import json
import logging
import os
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
)
from fastapi import (
    Path as PathParam,
)
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select, text

from . import notify, pull, scenarios
from .cases import Change
from .db import Session, hosted
from .events import Input, config, normalize
from .live import CFG as LIVE
from .live import Live
from .reports import pdf, report
from .schema_v1 import Audit, User
from .scoring import c, r
from .security import (
    Login,
    audit,
    bootstrap,
    current,
    demo,
    hasher,
    issue,
    login,
    require,
    showcase,
    verify,
)
from .sensor import router as sensor_router
from .sensor import schedule as sensor_schedule
from .sensor import token as sensor_token
from .simulator import lab, noise
from .state import find, lock, now, public, state


@asynccontextmanager
async def lifespan(app):
    try:
        bootstrap()
        state.load()
    except Exception as exc:
        logging.error("startup_failed error=%s", type(exc).__name__)
        raise RuntimeError("Application startup failed") from None
    pull.start(state)
    logging.getLogger("uvicorn.error").info("startup_complete")
    yield
    pull.stop()


app = FastAPI(title="Kaalchakra", lifespan=lifespan)
api = APIRouter(prefix="/v1")
origins = [
    value.strip() for value in os.getenv("ORIGINS", "").split(",") if value.strip()
]
if not origins and not hosted:
    origins = [
        f"http://{host}:{port}"
        for host in ("localhost", "127.0.0.1")
        for port in (3000, 5173, 8000)
    ]
for key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    if hosted and os.getenv(key):
        origins.append(f"https://{os.environ[key]}")
if hosted and os.getenv("RENDER_EXTERNAL_URL", "").startswith("https://"):
    origins.append(os.environ["RENDER_EXTERNAL_URL"].rstrip("/"))
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.exception_handler(HTTPException)
async def problem(request, exc):
    return JSONResponse(
        {
            "type": "about:blank",
            "title": exc.detail,
            "status": exc.status_code,
            "instance": request.url.path,
        },
        exc.status_code,
        media_type="application/problem+json",
    )


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return await problem(
        request, HTTPException(422, "Invalid input: " + str(exc.errors()[0]["loc"]))
    )


@api.get("/healthz")
def health():
    return {
        "status": "ok",
        "demo": demo,
        "showcase": showcase,
        "local_demo": demo and not hosted and not os.getenv("ADMIN_PASSWORD"),
    }


@api.get("/preview")
def preview():
    # Only expose known synthetic fixtures, never submitted event fields.
    fixtures = {e["event_id"]: e for e in lab()}
    with lock:
        observed = (
            {v["event_id"] for v in state.records if v["event_id"] in fixtures}
            if demo
            else set(fixtures)
        )
    return [
        e["target_id"]
        for k, e in fixtures.items()
        if k in observed and not e["attributes"].get("decoy")
    ]


@api.get("/readyz")
def ready():
    try:
        with Session() as db:
            db.execute(text("SELECT 1"))
    except Exception as exc:
        logging.error("database_check_failed error=%s", type(exc).__name__)
        raise HTTPException(503, "Database unavailable") from None
    return health()


api.post("/login")(login)


@api.post("/refresh")
def refresh(request: Request, response: Response):
    return issue(response, verify(request.cookies.get("refresh"), "refresh"))


@api.get("/me")
def me(u=Depends(current)):
    return dict(name=u.id, role=u.role, demo=demo, showcase=showcase)


@api.post("/logout")
def logout(response: Response, u=Depends(current)):
    with Session.begin() as db:
        db.merge(u).epoch += 1
    for k in ("refresh", "access"):
        response.delete_cookie(k, path="/v1")
    audit(u.id, "logout", "session")
    return {}


@api.post("/users")
def users(body: Login, role: Literal["Viewer", "Analyst", "Admin"], u=require("Admin")):
    if body.username == u.id:
        raise HTTPException(409, "Use another admin for this change")
    with Session.begin() as db:
        old = db.get(User, body.username)
        db.merge(
            User(
                id=body.username,
                password=hasher.hash(body.password),
                role=role,
                epoch=old.epoch + 1 if old else 0,
            )
        )
    audit(u.id, "user update", body.username)
    return {"role": role}


@api.get("/config")
def settings(u=Depends(current)):
    return dict(correlation=c, risk=r, features=config("feature_flags"))


@api.post("/config")
def update(
    link: int = Query(ge=0, le=100),
    incident: int = Query(ge=0, le=100),
    u=require("Admin"),
):
    with lock:
        c.update(link=link, incident=incident)
        audit(u.id, "thresholds", f"{link}/{incident}")
        state.rebuild()
        state.publish("incident_update", {"reset": True})
    return settings()


def page(items, offset, limit):
    return items[max(0, offset) : max(0, offset) + min(500, max(1, limit))]


@api.get("/audit")
def logs(offset: int = 0, limit: int = 100, u=require("Admin")):
    with Session() as db:
        return db.scalars(
            select(Audit)
            .order_by(Audit.id.desc())
            .offset(max(offset, 0))
            .limit(max(1, min(limit, 500)))
        ).all()


@api.get("/workspace")
def workspace(u=Depends(current)):
    with lock:
        return Response(json.dumps(state.view()), media_type="application/json")


@api.get("/metrics")
def metrics(u=Depends(current)):
    return state.view()["metrics"]


@api.post("/evidence/access")
def evidence_access(
    action: Literal["csv", "copy", "json", "snapshot"],
    resource: str = Query(max_length=128),
    u=require("Analyst"),
):
    audit(u.id, action, resource)
    return {"recorded": True}


@api.post("/events")
def ingest(body: Input | list[Input], u=require("Analyst")):
    if showcase:
        # Only synthetic sources feed a public showcase: no uploads that
        # could carry real personal data.
        raise HTTPException(403, "Uploads are off in the public showcase")
    items = body if isinstance(body, list) else [body]
    if len(items) > 2000:
        raise HTTPException(413, "Batch limit 2000")
    count = state.ingest([normalize(v) for v in items])
    audit(u.id, "ingest", str(count))
    return {"accepted": count}


@api.get("/events")
def events(
    offset: int = 0,
    limit: int = 100,
    q: str = "",
    since: str = "",
    source: str = "",
    u=Depends(current),
):
    return page(
        [
            public(v)
            for v in reversed(state.records)
            if v["timestamp"] >= since
            and (not source or source == v["source"])
            and q.lower() in str(public(v)).lower()
        ],
        offset,
        limit,
    )


@api.get("/events/{id}")
def event(id: str, u=Depends(current)):
    for v in state.records:
        if v["event_id"] == id:
            audit(u.id, "evidence", id)
            return v | public(v) if u.role != "Viewer" else public(v)
    raise HTTPException(404, "Unknown event")


@api.get("/graph")
def graph(u=Depends(current)):
    return state.graph


@api.get("/graph/asof")
def snapshot(ts: datetime, known_at: datetime | None = None, u=Depends(current)):
    if not ts.tzinfo or (known_at and not known_at.tzinfo):
        raise HTTPException(422, "Timezone required")
    return state.store.snapshot(
        [
            v
            for v in state.records
            if datetime.fromisoformat(v["timestamp"]) <= ts
            and (not known_at or datetime.fromisoformat(v["ingest_time"]) <= known_at)
        ]
    )


@api.get("/nodes/{id}")
def node(id: str, u=Depends(current)):
    return find(state.graph["nodes"], id)


@api.get("/nodes/{id}/neighbors")
def neighbors(id: str, u=Depends(current)):
    node(id)
    return [v for v in state.graph["edges"] if id in (v["source"], v["target"])]


@api.get("/edges/{id}/evidence")
def evidence(id: str, u=Depends(current)):
    v = find(state.graph["edges"], id)
    return dict(edge=v, events=[event(i, u) for i in v["evidence_ids"]])


@api.get("/incidents")
def incidents(offset: int = 0, limit: int = 100, u=Depends(current)):
    return page(state.graph["incidents"], offset, limit)


@api.get("/incidents/{id}")
def incident(id: str, u=Depends(current)):
    return state.incident(id)


@api.post("/incidents/{id}/case")
def case(id: str, body: Change, u=require("Analyst")):
    inc, changed = state.update_case(id, body, u.id)
    for field in changed:
        audit(u.id, "case " + field, id)
    return inc["case"]


@api.get("/webhooks")
def webhooks(u=require("Admin")):
    return notify.status()


@api.post("/webhooks/test")
def webhook_test(u=require("Admin")):
    if not notify.url:
        raise HTTPException(409, "No webhook configured: set WEBHOOK_URL")
    audit(u.id, "webhook test", notify.masked())
    return {"queued": notify.send("webhook.test")}


@api.get("/sources")
def source_status(u=require("Analyst")):
    return dict(
        sources=pull.status(),
        sensor=dict(
            enabled=bool(sensor_token),
            upcoming=sensor_schedule(datetime.now(UTC)) if sensor_token else [],
        ),
    )


@api.get("/predictions")
def predictions(offset: int = 0, limit: int = 100, u=Depends(current)):
    return page(state.graph["predictions"], offset, limit)


@api.get("/incidents/{id}/predictions")
def predicted(id: str, u=Depends(current)):
    return [v for v in state.graph["predictions"] if v["incident"] == id]


@api.get("/incidents/{id}/versions")
def versions(id: str, u=Depends(current)):
    from .schema_v1 import Incident

    with Session() as db:
        return [
            v
            for v in db.scalars(select(Incident.info).where(Incident.run == state.run))
            if v["id"] == id
        ]


@api.get("/incidents/{id}/narrative")
def story(id: str, u=Depends(current)):
    return report(state.graph, state.records, state.incident(id))["narrative"]


@api.get("/reports/{id}/export")
def export(
    id: str,
    format: Literal["pdf", "json", "manifest", "timeline"] = "json",
    u=require("Analyst"),
):
    data = report(state.graph, state.records, state.incident(id))
    audit(u.id, "export " + format, id)
    binary = format == "pdf"
    return Response(
        pdf(data)
        if binary
        else json.dumps(
            data.get("events" if format == "timeline" else format, data), indent=2
        ),
        media_type="application/pdf" if binary else "application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{id}-{format}.{"pdf" if binary else "json"}"'
        },
    )


async def simulate(run, mode, events):
    for e in events:
        await asyncio.sleep({"live": 4, "stress": 0.4, "replay": 0.18}[mode])
        while run == state.run and state.status == "Paused":
            await asyncio.sleep(0.1)
        if run != state.run:
            return
        state.ingest([e])
    if run == state.run:
        state.status = "Complete"
        state.publish("incident_update", {"status": state.status})


tasks: set = set()


@api.get("/simulator/scenarios")
def scenario_list(u=require("Analyst")):
    return [scenarios.public(v) for v in scenarios.catalogue().values()]


@api.post("/simulator/scenarios/{name}/run")
async def start(
    name: str = PathParam(pattern=r"^[A-Za-z0-9-]{1,64}$"),
    mode: Literal["live", "stress", "replay"] = "replay",
    seed: int = Query(7, ge=0, le=1_000_000),
    u=require("Analyst"),
):
    if not demo:
        raise HTTPException(403, "Demo only")
    if name != "benign" and name not in scenarios.catalogue():
        raise HTTPException(404, "Unknown scenario")
    try:
        events = [] if name == "benign" else scenarios.events(name, seed)
    except ValueError as e:
        raise HTTPException(409, str(e))
    state.replace(list(noise(seed)))
    state.status = "Running" if events else "Complete"
    if events:
        task = asyncio.create_task(simulate(state.run, mode, events))
        tasks.add(task)
        task.add_done_callback(tasks.discard)
    audit(u.id, "simulate", f"{name} seed={seed}")
    return {
        "status": state.status,
        "scenario": name,
        "seed": seed,
        "events": len(events),
    }


runners: dict = {}


@api.post("/simulator/live")
async def live_start(
    seed: int = Query(7, ge=0, le=1_000_000),
    warp: int | None = None,
    u=require("Analyst"),
):
    if not demo:
        raise HTTPException(403, "Demo only")
    try:
        runner = Live(seed, warp)
    except ValueError as e:
        raise HTTPException(422, str(e))
    state.replace(
        [], info={"live": True, "retain_hours": LIVE["retain_hours"], "seed": seed}
    )
    state.status = "Running"
    state.clock, state.live = runner.info()["clock"], runner.info()
    state.publish("incident_update", {"status": state.status})
    runners["current"] = runner
    task = asyncio.create_task(runner.run(state, state.run))
    tasks.add(task)
    task.add_done_callback(tasks.discard)
    audit(u.id, "simulate", f"continuous seed={seed} warp={runner.warp}")
    return {
        "status": state.status,
        "seed": seed,
        "warp": runner.warp,
        "clock": state.clock,
    }


@api.post("/simulator/live/warp")
async def live_warp(value: int, u=require("Analyst")):
    runner = runners.get("current")
    if not demo:
        raise HTTPException(403, "Demo only")
    if runner is None or state.live is None:
        raise HTTPException(409, "No continuous run")
    if value not in LIVE["warps"]:
        raise HTTPException(422, f"warp must be one of {LIVE['warps']}")
    runner.warp = value
    state.live = runner.info()
    audit(u.id, "warp", str(value))
    return {"warp": value}


@api.post("/simulator/{action}")
async def control(action: Literal["pause", "resume", "reset"], u=require("Analyst")):
    if not demo:
        raise HTTPException(403, "Demo only")
    if action == "reset":
        state.replace(list(noise()))
    elif state.status != ("Running" if action == "pause" else "Paused"):
        raise HTTPException(409, "Invalid state")
    state.status = {"pause": "Paused", "resume": "Running", "reset": "Idle"}[action]
    state.publish("incident_update", {"status": state.status})
    audit(u.id, action, "simulation")
    return {"status": state.status}


@api.websocket("/stream")
async def stream(ws: WebSocket, since_seq: int = 0):
    if ws.headers.get("origin") and ws.headers["origin"] not in origins:
        return await ws.close()
    try:
        verify(ws.cookies.get("access"))
    except HTTPException:
        return await ws.close(4401)
    await ws.accept()
    last = time.monotonic()
    try:
        while True:
            heartbeat = time.monotonic() - last >= 15
            if heartbeat:
                verify(ws.cookies.get("access"))
            for msg in state.since(since_seq):
                await ws.send_json(msg)
                since_seq = msg["seq"]
            if heartbeat:
                await ws.send_json(
                    dict(seq=since_seq, ts=now(), type="heartbeat", payload={})
                )
                last = time.monotonic()
            try:
                if (await asyncio.wait_for(ws.receive(), 0.3))[
                    "type"
                ] == "websocket.disconnect":
                    break
            except TimeoutError:
                pass
    except HTTPException:
        await ws.close(4401)


app.include_router(api)
# Synthetic sensor gateway: off unless SENSOR_TOKEN is set.
if sensor_token:
    app.include_router(sensor_router)
root = Path("frontend/dist").resolve()


@app.get("/{path:path}")
def spa(path: str):
    f = (root / path).resolve()
    if path.startswith("v1/"):
        raise HTTPException(404, "No endpoint")
    return FileResponse(
        f if f.is_relative_to(root) and f.is_file() else root / "index.html"
    )
