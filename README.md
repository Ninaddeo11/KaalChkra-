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
2. Select Simulator, choose LAB-7-CLONED-BADGE and live, then Run scenario. Pause and resume to inspect the stream. Replay accelerates the same six inputs. Stress schedules events at a tenth of the live delay. Reset archives the run and starts a benign workspace.
3. Open Threat graph. Full shows the background. Recent includes both decoys. Incident isolates INC-0001. Select a gold correlation edge, expand an event ID, then inspect the raw record and hash. The table is an alternative to the canvas.
4. Open Incidents → LAB-7 CLONED BADGE. Review the confidence dimensions, rejected decoys, version and investigator citations. Timeline replays the foreground sequence, compressing idle gaps. Use 1×, 5×, 20×, step buttons or the scrubber.
5. Expand Predictions for D-9, NAS-RESEARCH-01 and possible repeated contact with 203.0.113.45. Reports downloads PDF, JSON, timeline and SHA-256 manifest files. Admins can review access in Audit.

## Local development

Use Python 3.12 or 3.13, Node 24, npm and Docker. Start only the database when running the servers separately. The default database URL matches Compose. On Windows activate with `.venv\Scripts\Activate.ps1`.

```sh
docker compose up -d db
python -m venv .venv
source .venv/bin/activate
python -m pip install -r backend/requirements.txt
python -m alembic upgrade head
python -m uvicorn backend.main:app --reload
```

In another terminal run `npm ci` then `npm run dev`. The [Vite UI](http://localhost:5173) proxies API and socket traffic to port 8000. Run `npm run build` to serve the compiled frontend from FastAPI. The root npm package owns frontend dependencies.

## Configuration and security

See [.env.example](.env.example). Local defaults require no environment file. If you use a custom PostgreSQL password, update the local DATABASE_URL too. Use URL-safe secrets. Compose builds the database URL from POSTGRES_PASSWORD. Credentials are set on first database creation. ADMIN_PASSWORD bootstraps the admin account on first launch. Changing the variable does not rotate stored passwords.

DEMO defaults to true. Never expose this instance to the public internet or ingest personal data. Use a separate fresh database, HTTPS, DEMO=false, a strong ADMIN_PASSWORD of at least 12 characters, JWT_SECRET of at least 32 characters and a restricted ORIGINS list for non-demo testing. Without JWT_SECRET demo tokens expire on restart. Changing the signing key changes identity aliases. [Security notes](docs/security.md) describe remaining deployment work.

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
- [API and integrations](docs/api-reference.md) · [OpenAPI explorer](http://127.0.0.1:8000/docs)
- [Security and deployment](docs/security.md) · [Progress and limitations](docs/implementation-progress.md)

## Troubleshooting

If port 8000 is busy, stop the separate development API before starting Compose. Check `docker compose ps`, `docker compose logs app db` and [/v1/readyz](http://127.0.0.1:8000/v1/readyz). For a missing incident, run LAB-7 and wait for Complete. If a socket reconnects repeatedly, verify the browser origin and cookie settings. Sign in again after restarting with ephemeral demo keys. Windows application control may block native Python dependencies. Use the Compose build in that case.
