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

## Technique tags

Each incident carries attack: a list of tags, each with id, name, framework, tactics, reason, url, events (the supporting event IDs, all from the incident itself) and first (the earliest supporting timestamp). MITRE ATT&CK Enterprise IDs link to attack.mitre.org. ATT&CK has no physical-access techniques, so physical steps get KAALCHAKRA tags with an empty url: PHY-01 (credential used while its holder is off site) and PHY-02 (entry after a denied badge). Rules live in config/attack.yaml and match event actions and attributes, never scenario names, so replayed and submitted data are tagged the same way.

| Tag | Name | Tactic | Scenarios |
| --- | --- | --- | --- |
| PHY-01 | Credential used while its holder is off site | Physical access | LAB-7 |
| PHY-02 | Entry after a denied badge (tailgating) | Physical access | Tailgating |
| T1110.001 | Brute Force: Password Guessing | Credential Access | Brute force |
| T1078 | Valid Accounts | Initial Access, Persistence, Privilege Escalation, Defense Evasion | Brute force, lateral movement, rogue device |
| T1200 | Hardware Additions | Initial Access | LAB-7, rogue device, tailgating |
| T1021 | Remote Services | Lateral Movement | Lateral movement |
| T1048.002 | Exfiltration Over Asymmetric Encrypted Non-C2 Protocol | Exfiltration | Every attack scenario |
| T1030 | Data Transfer Size Limits | Exfiltration | Insider exfiltration |

Each attack scenario lists its techniques under expected.attack, and the evaluation's "Expected outcome met" column fails a run that misses one. Tags also appear in report exports (JSON and PDF) and as incident.attack IDs in webhook payloads.

## Case workflow

Every incident carries a case: state (New, Acknowledged, Investigating or Resolved), owner, verdict, notes, history, opened and revision. Incidents are rebuilt from events, so a case is keyed by the incident's first event and follows the incident as it grows. POST incidents/{id}/case (Analyst) accepts any of state, owner, verdict, note and revision:

```json
{"state": "Resolved", "verdict": "false_positive", "note": "Approved backup window", "revision": 3}
```

Resolving needs a verdict: true_positive, false_positive or benign. Moving a resolved case to another state clears its verdict. owner must be an existing username, or an empty string to unassign. Send the revision you loaded to get 409 instead of overwriting another analyst's change. A case holds at most 100 notes of up to 1,000 characters. Each changed field is written to the audit log as "case state", "case owner", "case verdict" or "case note", and the updated incident goes out on the stream. Cases belong to a run: reset or a new scenario starts fresh ones.

## Webhooks

Set WEBHOOK_URL to POST incident alerts to a chat channel or automation tool. The target is read only from the environment. Alerts go out for incidents at WEBHOOK_BAND (default High) or above: incident.created when an incident first reaches that band, incident.escalated when its band rises, and incident.case_updated when an analyst changes its state. Rebuilds and repeated ingests do not alert twice. The JSON body holds id, type, sent, the incident's id, title, band, risk, confidence, status, times, event count, technique IDs and case state, an optional link built from PUBLIC_URL, and a one-line text field that Slack and Teams incoming webhooks display as is. It carries no event attributes, entity identifiers or raw evidence.

Headers: X-Kaalchakra-Event, X-Kaalchakra-Delivery (unique, for de-duplication), X-Kaalchakra-Timestamp and, when WEBHOOK_SECRET is set, X-Kaalchakra-Signature: sha256= followed by the hex HMAC-SHA256 of "<timestamp>.<body>". Receivers should check the signature and reject old timestamps. Delivery runs on a background thread with a five-second timeout. Server errors, 429 and network failures are retried after 1, 4 and 16 seconds; other 4xx responses are not. GET webhooks (Admin) shows the masked target, band, signing and the last 50 deliveries. POST webhooks/test (Admin) sends a webhook.test message and returns 409 when no URL is set. Delivery state is process-local and is lost on restart.

## Feeds and the sensor gateway

GET sources (Analyst) returns sources: one status per configured source (name, masked target, mapping, interval_seconds, retain_hours, state of off, waiting, ok, error or paused, polls, last, accepted in the last poll, total_accepted, rejected rows and the error class) and sensor: whether the built-in gateway is on and its scenario slots (slot start, scenario, done).

GET /sensor/events.jsonl (outside /v1) is the synthetic sensor gateway. It is mounted only when SENSOR_TOKEN is set and needs Authorization: Bearer <SENSOR_TOKEN>. It returns native JSON lines for every generated-campus event in the last lookback_minutes (default 360, at most 720) of real UTC time: daily routines replayed onto today's date plus one library scenario per 45-minute slot (SENSOR_SLOT_MINUTES), mostly attacks and sometimes a benign control, ending about 20 minutes into its slot. Over a test day of 32 slots every scenario met its expected outcome and routine activity alone formed no incident. In showcase mode POST events returns 403.

## Stream

Connect to /v1/stream?since_seq=N with the access cookie. Envelopes contain type, seq, ts and payload. Node, edge, prediction and incident updates contain batched items and removed IDs. Heartbeats occur at 15-second intervals while connected. The ring retains 256 workspace updates. Heartbeats reuse the connection's last sequence number and do not consume ring entries. If a cursor falls behind the ring or exceeds the current sequence, only that connection receives an incident_update with reset=true and the current sequence. Refresh the snapshot on reset or reconnect. The UI coalesces deltas into snapshot refreshes and patches graph elements by ID. During disconnection it polls every five seconds.

## Optional investigator

The trusted service receives an HTTP POST with task and edges. It must return a JSON object with edge_ids containing every supplied ID exactly once in priority order. Timeout is four seconds. An invalid response triggers deterministic offline text. No autonomous actions or free-form model claims are accepted.
