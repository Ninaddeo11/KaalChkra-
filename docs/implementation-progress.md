# Implementation progress

## Phase 0 · Assessment

The original repository tracked only README.md. Python 3.13, Node 24, uv and Docker Desktop were available. Windows application control blocked a local virtual-environment executable and psycopg native DLL. Validation used Linux containers for Python, local npm and installed Chrome. The separate SENTINEL-X document and licensed audio were absent.

## Delivered work

1. Foundation — Dockerfile, Compose, .env.example, Alembic, backend/db.py, schema_v1.py, security.py, main.py and Vite routing. PostgreSQL schema verified through revision 002.
2. Event storage — backend/events.py, state.py and graph.py provide canonicalisation, identity resolution, persistent event runs and deterministic NetworkX reconstruction.
3. Intelligence — backend/scoring.py, predict.py and config YAML implement weighted links, risk, topology and four prediction rules. See architecture.md for the inventory assumption and reference calculations.
4. Investigation — frontend/src/Graph.tsx, Views.tsx, main.tsx and api.ts supply filters, evidence, prediction review, incident navigation and local replay.
5. Simulation — scenarios/lab7_cloned_badge.yaml and backend/simulator.py supply six foreground inputs and 2,000 seeded logins. FastAPI handles execution, pause, resume, reset and authenticated WebSocket recovery.
6. Explanations and exports — backend/reports.py provides constrained evidence ranking, deterministic offline narratives, PDF, JSON and evidence manifests.
7. Presentation — frontend/src/Chakra.tsx, Public.tsx, ShlokaExperience.tsx, style.css and Fontsource assets provide responsive presentation and sound preference controls.
8. Validation — backend/tests, frontend/src/Views.test.tsx, tests/e2e and .github/workflows/ci.yml added. Original README expanded into a setup and demo guide.

## Phase 9 in progress

- Graph rendering loads on demand. The simulator, incident detail, graph and timeline screens load the graph bundle. Overview does not require it.
- Workspace snapshots select the last 12 background events before hashing their evidence. Foreground events remain unchanged.
- WebSocket replay checks the cursor on each batch. A slow reader can recover via a snapshot without triggering a refresh for other clients. This remains a single-process stream.
- Local verification used an isolated SQLite database, Alembic, 9 backend tests, 4 frontend tests and 4 Chrome end-to-end tests. PostgreSQL and multi-instance recovery still need separate validation.

## Earlier local verification

- Docker Compose build and startup passed. PostgreSQL readiness, Alembic upgrade and alembic check passed. Restart restored stored events.
- pytest and Hypothesis passed 8 tests. Ruff and mypy passed. Unit and API test isolation uses SQLite.
- TypeScript and Vite production build, ESLint and 4 Vitest checks passed. Vite reports a large bundle warning.
- Playwright passed 4 browser tests in installed Chrome against Compose. Covered access control, mobile public routes, replay, live pause and resume, graph scope and search, edge selection, raw evidence, playback, predictions and PDF download. The investigation test checks console errors.
- LAB-7 produced 514 nodes, one Critical incident, 77.17 confidence, 80.76 risk and five predicted links from P-01 to P-03. Both decoys remained outside. P-04 is tested separately.

## Limits and outstanding work

- External specification parity, licensed recitation, external model service, cloud deployment and hardware performance targets remain unverified. The investigator accepts evidence ordering only. Audio shows an unavailable state by default.
- Single-process design. Graph snapshots rebuild on ingestion. The UI patches rendered elements after coalesced snapshot refreshes. No distributed stream recovery, SSE or performance certification. Stress accelerates foreground scheduling only. Playback compresses gaps and focuses on foreground events.
- The relational event log is authoritative. Entity subtype, topology, baseline, dead-letter and narrative tables are reserved for future materialisation. Current topology and baselines come from YAML. Invalid input receives validation errors. Runtime overrides and narrative cache are memory-only.
- The demo uses supplied synthetic z-scores and an inventory association. These are inputs, not an independently trained baseline. No identity reveal is available. Hardening and privacy review are required before any operational deployment.

