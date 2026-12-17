# Investigation model

## Flow and ownership

React Router handles direct routes and history. TanStack Query owns server snapshots. Zustand retains navigation state. Vite builds local font assets. The graph component patches Cytoscape elements by ID and uses fCoSE for investigations and concentric layout for large graphs. The command centre uses gold for identity and paths, cyan for technical detail and dashed blue edges for predictions. Risk appears as both text and colour.

FastAPI is the single writer. SQLAlchemy stores timestamped canonical events, incident revisions and associated links in PostgreSQL. NetworkStore implements GraphStore using a NetworkX MultiDiGraph. The relational event log and YAML configuration reconstruct the workspace on restart. Simulator reset switches to a fresh run without deleting evidence. Each mutation commits before publishing. Readers use a bounded socket history plus an authoritative snapshot on reconnect. This design targets one local process.

## Data contract

Send a timezone-aware timestamp, source, entity_type, entity_id, action and target_id. Optional location, severity, attributes, raw_evidence and schema_version supplement the record. The API assigns an ingestion time. A deterministic SHA-256 prefix covers UTC event time, source, normalised identity, action, target, attributes and raw evidence. Repeating that key in the same run is idempotent. Original source time is retained alongside UTC. Raw JSON values are preserved semantically. The manifest hashes UTF-8 bytes of Python json.dumps(raw_evidence, sort_keys=True, separators=(",", ":")) with default ASCII escaping. It does not attest to the source device or original wire formatting.

Configuration supplies synthetic credential ownership, device MAC and user baselines. User and credential IDs become keyed aliases. A valid DHCP lease can resolve a device but cannot grant a user identity. Late events are inserted at their UTC position on rebuild. An as-of query can additionally cap knowledge by ingestion time. Historical reconstructions use the current configuration. Incident labels are chronological within a run and may renumber after unrelated earlier arrivals. Use run, version and evidence IDs together for provenance.

## Scoring assumptions

The separate SENTINEL-X design was unavailable. Parameters follow the pasted brief. Config files define the 600-second window, most recent 200 keyed candidates and 1.15 physical-to-network topology multiplier. The first qualifying predecessor receives a FOLLOWED_BY link. Weakly connected components form candidate incidents. Observed entity relations carry direct event references. Only correlation links enter path scoring.

The temporal term is exp(−3Δt/W) inside the window. Identity, device and maximum absolute supplied anomaly z-score divided by four complete the weighted sum with weights 0.30, 0.30, 0.25, 0.15 respectively. Two terms must strictly exceed 0.3. The minimum link score is 60 and the incident minimum is 65. Path confidence is the mean link score less five points per link below 70, floored at zero.

LAB-7 uses UTC on two synthetic dates. The fixture supplies an inventory association from C-4471's access record to LT-1029 and absolute z-scores of 3.5. This assumes the registered device MAC as an additional signal. It is not a reader measurement. Without that association, the specified door and VLAN timestamps and identity alone cannot clear the threshold. The earlier Main Gate exit is contextual and outside the window. Identity background logins supply the third source. No synthetic identity login is added to the primary attack. Both decoys share timing and anomaly signals with a candidate. They pass the dimension gate and fail the weighted threshold.

Final path confidence is 77.1704. Severity is 88 from maximum sensitivity four and a transfer action. Novelty is 87.5. Tightness is 100 × exp(−505/1200), about 65.65. Weighted 35%, 30%, 20%, 15%, the final risk is 80.7571, Critical. Calculations use unrounded values. A provisional incident can appear once two events meet the threshold. Its final event-time decision is 02:21:31. The UI shows the latest revision.

## Predictions and narratives

P-01 filters the credential allowlist by door sensitivity and zone adjacency. P-02 ranks reachable VLAN assets. P-03 considers the current endpoint, earlier contacts and shared ASN observations. P-04 traverses permitted role paths with BFS capped at three hops, ranking criticality × 0.7^hops. Rules run on incident events. Likelihoods are heuristic scores in config/rules, not calibrated probabilities. Prediction links never feed the observed graph's scoring pass.

The investigator generates timeline sentences from verified observed links. A configured service may rank supplied references. An exact permutation check rejects invented, repeated or omitted edge IDs. Arbitrary generated prose is never rendered. Offline deterministic wording remains available. Results are cached in process by version and serialized observed edges.

## Future deployment

Benchmark replay, socket traffic, persistence and rendering before scaling. For GCP, separate ingestion through Pub/Sub, use Cloud SQL, move secrets to Secret Manager and evaluate a distributed graph adapter. Add a durable sequence log before enabling multiple workers. Evaluate GPU graph analytics, NVIDIA NIM ranking and Omniverse visualisation separately against CPU and privacy baselines. Optional flags are off.
