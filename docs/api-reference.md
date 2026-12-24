# API guide

All paths below are relative to /v1. FastAPI serves the generated contract at /openapi.json and the interactive explorer at /docs. Use same-origin HTTP-only session cookies. Login accepts a username and password JSON object. POST refresh renews a session, GET me returns the role, and POST logout invalidates the session. Health probes are GET healthz and readyz.

## Event example

POST events accepts one event or up to 2,000 records per request. This example uses documentation-only identifiers.

```json
{
  "timestamp": "2026-01-08T10:00:00+00:00",
  "source": "network",
  "entity_type": "device",
  "entity_id": "LT-EXAMPLE",
  "action": "dhcp_lease",
  "target_id": "VLAN-10",
  "attributes": {
    "mac": "02-00-00-00-00-01",
    "ip": "192.0.2.17",
    "lease_seconds": 600
  },
  "raw_evidence": {"sample": 1}
}
```

The response contains the accepted count. GET events supports q, source, since, offset and limit. GET events/{event_id} returns role-filtered evidence with its raw hash. GET edges/{id}/evidence returns the edge and related records. GET nodes/{id} and nodes/{id}/neighbors return an entity and incident links.

GET graph returns the current model. GET graph/asof?ts=2026-01-07T02:18:00Z accepts optional known_at for ingestion-time filtering. GET workspace aggregates the current graph, foreground activity and metrics for React. GET incidents, predictions and audit support offset and limit. GET incidents/{id} also supports suffixes /versions, /predictions and /narrative.

GET simulator/scenarios lists the scenario library: name, title, kind (attack or control), summary, event count and expected outcome. POST simulator/scenarios/{name}/run?mode=live&seed=7 starts a scenario over seeded background activity. Alternative modes are replay and stress. The seed (0 to 1,000,000) picks the victim and start time for template scenarios. The response contains status, scenario, seed and event count. Use benign for only seeded background activity. An unknown name returns 404. POST simulator/live?seed=7&warp=60 starts continuous mode: a simulated clock that advances by real time times the warp (1, 10, 60 or 300), daily routines for every generated user and a few library scenarios each simulated day at their usual time. POST simulator/live/warp?value=300 changes the warp of the running continuous run and returns 409 when none is running. Pause, resume and reset control it like any run. GET workspace then includes clock and live (warp, seed, clock, retention, closure window, injected scenarios and how many are still scheduled). Incidents in continuous mode report status Closed after the closure window of simulated silence. POST simulator/pause, simulator/resume and simulator/reset control the current demo run.

GET reports/{id}/export?format=json accepts json, pdf, timeline or manifest. SHA-256 manifest keys are event IDs. POST users?role=Viewer creates or updates another account. GET config reads settings and POST config?link=60&incident=65 applies runtime thresholds. GET metrics returns workspace counters.

## Stream

Connect to /v1/stream?since_seq=N with the access cookie. Envelopes contain type, seq, ts and payload. Node, edge, prediction and incident updates contain batched items and removed IDs. Heartbeats occur at 15-second intervals while connected. The ring retains 256 workspace updates. Heartbeats reuse the connection's last sequence number and do not consume ring entries. If a cursor falls behind the ring or exceeds the current sequence, only that connection receives an incident_update with reset=true and the current sequence. Refresh the snapshot on reset or reconnect. The UI coalesces deltas into snapshot refreshes and patches graph elements by ID. During disconnection it polls every five seconds.

## Optional investigator

The trusted service receives an HTTP POST with task and edges. It must return a JSON object with edge_ids containing every supplied ID exactly once in priority order. Timeout is four seconds. An invalid response triggers deterministic offline text. No autonomous actions or free-form model claims are accepted.
