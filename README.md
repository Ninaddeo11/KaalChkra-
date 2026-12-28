# KAALCHAKRA · कालचक्र

Temporal threat graph engine correlating physical access, device, and network events into explainable incidents with next-hop prediction and timeline replay.

**समय साक्षी है। सत्य प्रकट होगा।** Time bears witness. The truth shall be revealed.

## Start the local demonstration

Install Docker Desktop with Linux containers and Compose v2. From this repository run

```sh
docker compose up -d --build
docker compose logs -f app
```

Open [Kaalchakra](http://127.0.0.1:8000) after application startup completes. Select **Enter command centre**. On a fresh default demo database the user is **admin** and the password is **local-demo**. This public demo credential is for synthetic local investigation only. Both services bind to loopback. The first build downloads dependencies. Built images include the UI, fonts, fixtures and offline explanation engine.

Compose starts PostgreSQL 17 with a named volume, runs Alembic upgrades and starts a single FastAPI worker. The first launch seeds a finished investigation. Restarts restore the latest run. `docker compose down` stops the services while retaining the volume.

## Two-minute walkthrough

1. Open Overview and check the demo label, incident count, risk and stream status.
2. Select Simulator, choose LAB-7-CLONED-BADGE and live, then Run scenario. Other scenarios from the library run the same way; change the seed or select random victim to replay a template against a different person and time. Choose continuous to run an endless simulated day and night with scenarios injected each night; the time warp (1×, 10×, 60×, 300×) can change while it runs. Pause and resume to inspect the stream. Replay accelerates the same six inputs. Stress schedules events at a tenth of the live delay. Reset archives the run and starts a benign workspace.
3. Open Threat graph. Full shows the background. Recent includes both decoys. Incident isolates INC-0001. Select a cyan correlation edge, expand an event ID, then inspect the raw record and hash. The table is an alternative to the canvas.
4. Open Incidents → LAB-7 CLONED BADGE. Review the technique tags (PHY-01 cloned credential, T1200 Hardware Additions, T1048.002 encrypted exfiltration), each linked to its evidence, then work the case: assign, add a note, resolve with a verdict. Review the confidence dimensions, rejected decoys, version and investigator citations. Timeline replays the foreground sequence, compressing idle gaps. Use 1×, 5×, 20×, step buttons or the scrubber.
5. Expand Predictions for D-9, NAS-RESEARCH-01 and possible repeated contact with 203.0.113.45. Reports downloads PDF, JSON, timeline and SHA-256 manifest files. Admins can review access in Audit.

## Replay external data

`scripts/feed.py` streams CSV or JSON lines into `POST /v1/events` through a mapping in `mappings/`. Run it from the repository root against a running instance. The password comes from KAAL_PASSWORD or a prompt.

```sh
python scripts/feed.py samples/cert_logon.csv --mapping cert_logon --dry-run
python scripts/feed.py samples/cert_http.csv --mapping cert_http --shift-to 2026-01-06T15:00:00Z
```

Mappings cover the CERT Insider Threat r4.2 logon, device and http files, LANL 2015 auth and flows, and native Kaalchakra JSON lines. The files in `samples/` are synthetic rows in those layouts. Rows are validated before upload; `--rejects` writes skipped and rejected rows with reasons. Other options are `--batch` (up to 2,000), `--rate` (events per second), `--limit`, `--shift-to` (move the first event to a time while keeping gaps) and `--as-background` (keep large imports out of the Recent views). Replays are idempotent. Every ingest rebuilds the graph, so keep imports to tens of thousands of events. Use only data you are permitted to process; user and credential IDs are pseudonymised on ingest but other fields are stored as given.

## Scale and evaluation

```sh
python -m backend.evaluate bench --users 50 200 1000
python -m backend.evaluate all --out docs/evaluation.md
```

The default world has 200 users (about 2,700 events a simulated day, 0.1-second rebuilds) and is the recommended demo size. WORLD_USERS=1000 works at about 1.2 seconds per rebuild; use the Incident scope rather than the full graph there. [docs/evaluation.md](docs/evaluation.md) holds the latest timings and detection results across seeds.

## Public showcase on Render

[render.yaml](render.yaml) deploys a public, synthetic-only showcase: one Docker web service and a PostgreSQL database on Render's free plan. In the Render dashboard choose New → Blueprint, pick this repository, and enter ADMIN_PASSWORD and JUDGE_PASSWORD (12+ characters each) when prompted. Render generates JWT_SECRET and SENSOR_TOKEN. The service URL appears on the dashboard (https://kaalchakra.onrender.com or similar).

- Judges sign in as `judge` (Analyst): they can run scenarios, work cases and export reports. Keep the admin login to yourself.
- SHOWCASE=true is the only way a hosted instance runs demo data. It needs strong secrets and switches off POST /v1/events, so nobody can upload real personal data. The workspace starts with LAB-7 and seeded background.
- The built-in synthetic sensor gateway serves the generated campus on real UTC time, with one library scenario every 45 minutes, and the feed poller pulls it every 30 seconds over loopback, exactly as it would pull a real gateway. Settings → Live feeds shows the poll status and the scenario slots.
- Free plan limits: the service sleeps after 15 idle minutes and takes about a minute to wake (the feed backfills the last six hours on waking), and the free database expires after 30 days. Upgrade either in Render to keep it longer.

## Pull events from a URL

[config/sources.yaml](config/sources.yaml) lists HTTP sources. Each names the environment variable that holds its URL, a mapping recipe from [mappings/](mappings/), a poll interval and a retention window. Set FEED_URL (and FEED_TOKEN for a bearer token) to pull the default source, which expects native JSON lines; add a source with a CSV or JSONL recipe for other formats. Overlapping windows are fine: events already held are skipped. URLs come only from the environment and must be https outside demo mode, except loopback. Polling pauses during continuous simulation mode.

## Vercel Services

Import the repository root as one Vercel project. Keep the project root at `.`. [vercel.json](vercel.json) sends `/v1/*` to FastAPI and other paths to Vite. The frontend's own rewrites cover React routes and leave Vite modules and static assets intact. FastAPI starts at `backend.main:app` from the repository root to load shared YAML. Browser requests, reports, authentication cookies and the socket share the same origin. There are no service bindings. PostgreSQL and the optional investigator are external. Interactive API docs remain local.

For each hosted environment, supply a separate managed PostgreSQL DATABASE_URL, a strong ADMIN_PASSWORD (12+ characters), JWT_SECRET (32+ characters) and DEMO=false. Keep Vercel system environment variables enabled. Use ORIGINS for additional comma-separated HTTPS origins such as custom domains. Keep secrets out of VITE_* variables. Run `python -m pip install -r requirements.txt` and `python -m alembic upgrade head` with the target database URL in a trusted release environment before serving requests. Never point preview builds at the production database.

For local verification start the database and migrate it as below, then run `npx vercel@69.4.0 dev --local` from the repository root on port 3000. In another terminal run `node tests/vercel-smoke.mjs` after installing Playwright Chromium. Use an isolated seeded demo database. For another port set VERCEL_TEST_PORT for the smoke test and add its full origin to ORIGINS for the dev process.

**Deployment limits** Application state, simulator tasks, sequence recovery and caches are process-local. Hosted instances can diverge and a simulation can stop after the initiating request. For reliable multi-instance operation move simulation execution and event fan-out to durable infrastructure and synchronise graph revisions across instances. See [security notes](docs/security.md).

## Local development

Use Python 3.12 or 3.13, Node 24, npm and Docker. Start only the database when running the servers separately. The default database URL matches Compose. On Windows activate with `.venv\Scripts\Activate.ps1`.

```sh
docker compose up -d db
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements-dev.txt
python -m alembic upgrade head
python -m uvicorn backend.main:app --reload
```

In another terminal run `npm ci` then `npm run dev`. The [Vite UI](http://localhost:5173) proxies API and socket traffic to port 8000. Run `npm run build` to serve the compiled frontend from FastAPI. The root npm package owns frontend dependencies.

## Configuration and security

See [.env.example](.env.example). Local defaults require no environment file. If you use a custom PostgreSQL password, update the local DATABASE_URL too. Use URL-safe secrets. Compose builds the database URL from POSTGRES_PASSWORD. Credentials are set on first database creation. ADMIN_PASSWORD bootstraps the admin account on first launch. Changing the variable does not rotate stored passwords.

DEMO defaults to true. Never expose this instance to the public internet or ingest personal data. Use a separate fresh database, HTTPS, DEMO=false, a strong ADMIN_PASSWORD of at least 12 characters, JWT_SECRET of at least 32 characters and a restricted ORIGINS list for non-demo testing. Without JWT_SECRET demo tokens expire on restart. Changing the signing key changes identity aliases. [Security notes](docs/security.md) describe remaining deployment work.

WEBHOOK_URL optionally sends signed incident alerts to Slack, Teams or an automation tool; see [Webhooks](docs/api-reference.md#webhooks). Analysts work each incident as a case (owner, state, verdict, notes) from its incident page.

INVESTIGATOR_URL optionally points to a trusted JSON evidence ranking service. No model credentials or recording are bundled. For audio place a licensed file under frontend/public/audio/shloka and set VITE_SHLOKA_URL to its public path at build time. Playback requires a click.

## Validation

```sh
npm ci
npm run lint
npm test
npm run build
docker compose exec app alembic check
docker compose exec app ruff check backend
docker compose exec app sh -c 'mypy backend/*.py'
docker compose exec app python -m pytest backend/tests -q
npx playwright install chromium
npm run e2e
```

Run browser tests against a disposable local demo on 8000. They start a new scenario. Set CHROME_CHANNEL=chrome to use installed Chrome. Backend tests use an isolated temporary SQLite database. Compose startup and browser tests exercise PostgreSQL.

## Architecture and reference

- [System design, data contract, correlation, risk and prediction](docs/architecture.md)
- [Scale and detection evaluation](docs/evaluation.md)
- [API and integrations](docs/api-reference.md) · [OpenAPI explorer](http://127.0.0.1:8000/docs)
- [Security and deployment](docs/security.md) · [Progress and limitations](docs/implementation-progress.md)

## Troubleshooting

If port 8000 is busy, stop the separate development API before starting Compose. Check `docker compose ps`, `docker compose logs app db` and [/v1/readyz](http://127.0.0.1:8000/v1/readyz). For a missing incident, run LAB-7 and wait for Complete. If a socket reconnects repeatedly, verify the browser origin and cookie settings. Sign in again after restarting with ephemeral demo keys. Windows application control may block native Python dependencies. Use the Compose build in that case.
