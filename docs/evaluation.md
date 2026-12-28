# Scale and detection evaluation

Generated 2026-12-24 by `python -m backend.evaluate all` on Python 3.13.15, 32 logical CPUs. Times are wall-clock on that machine and vary between machines.

## Scale

| Users | Events/day | Generate s | Rebuild s | Peak MB | Nodes | Edges | Graph JSON MB | Live tick s | Background incidents |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 50 | 662 | 0.035 | 0.019 | 2.0 | 216 | 1180 | 0.45 | 0.033 | 0 |
| 200 | 2693 | 0.175 | 0.113 | 7.9 | 652 | 4801 | 1.8 | 0.122 | 0 |
| 1000 | 13167 | 0.796 | 1.066 | 38.9 | 2957 | 23437 | 8.74 | 1.171 | 0 |

## Detection, 200 users, 20 seeds

Incidents formed by background alone: 0.

| Scenario | Kind | Runs | Detected | Missed | False alarms | Lowest band | Median risk | Expected outcome met | Background events in incident | Median time to detect s | Max time to detect s | Events until detection |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| APPROVED-BACKUP | control | 20 | - | - | 0 | - | - | 20 | 0 | - | - | - |
| BENIGN-LATE-WORKER | control | 20 | - | - | 0 | - | - | 20 | 0 | - | - | - |
| BRUTE-FORCE-LOGIN | attack | 20 | 20 | 0 | - | Critical | 82.7 | 20 | 0 | 21 | 21 | 2 of 8 |
| INSIDER-EXFILTRATION | attack | 20 | 20 | 0 | - | High | 65.8 | 20 | 0 | 60 | 60 | 2 of 6 |
| LAB-7-CLONED-BADGE | attack | 20 | 20 | 0 | - | Critical | 80.8 | 20 | 0 | 18930 | 18930 | 4 of 6 |
| LATERAL-MOVEMENT | attack | 20 | 20 | 0 | - | High | 79.3 | 20 | 0 | 140 | 140 | 2 of 5 |
| ROGUE-DEVICE | attack | 20 | 20 | 0 | - | High | 79.0 | 20 | 0 | 60 | 60 | 2 of 4 |
| TAILGATING | attack | 20 | 20 | 0 | - | Critical | 80.3 | 20 | 0 | 210 | 210 | 3 of 4 |

## Detection, 1000 users, 5 seeds

Incidents formed by background alone: 0.

| Scenario | Kind | Runs | Detected | Missed | False alarms | Lowest band | Median risk | Expected outcome met | Background events in incident | Median time to detect s | Max time to detect s | Events until detection |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| APPROVED-BACKUP | control | 5 | - | - | 0 | - | - | 5 | 0 | - | - | - |
| BENIGN-LATE-WORKER | control | 5 | - | - | 0 | - | - | 5 | 0 | - | - | - |
| BRUTE-FORCE-LOGIN | attack | 5 | 5 | 0 | - | Critical | 86.3 | 5 | 0 | 21 | 21 | 2 of 8 |
| INSIDER-EXFILTRATION | attack | 5 | 5 | 0 | - | High | 65.8 | 5 | 0 | 60 | 60 | 2 of 6 |
| LAB-7-CLONED-BADGE | attack | 5 | 5 | 0 | - | Critical | 80.8 | 5 | 0 | 18930 | 18930 | 4 of 6 |
| LATERAL-MOVEMENT | attack | 5 | 5 | 0 | - | Critical | 81.1 | 5 | 0 | 140 | 140 | 2 of 5 |
| ROGUE-DEVICE | attack | 5 | 5 | 0 | - | High | 77.2 | 5 | 0 | 60 | 60 | 2 of 4 |
| TAILGATING | attack | 5 | 5 | 0 | - | Critical | 80.3 | 5 | 0 | 210 | 210 | 3 of 4 |

## Reading the tables

- *Rebuild s* is the best of three full graph rebuilds over one simulated day.
  The live workspace rebuilds on every ingest, so this bounds the tick time.
- *Live tick s* is one ingest through the workspace into scratch SQLite.
- *Time to detect* runs from a scenario's first event to the event whose
  arrival first produces an incident. LAB-7 starts with an evening badge read
  that is captured hours before the night-time intrusion, so its time includes
  that gap; *Events until detection* shows the incident forms once the
  intrusion itself starts (worst run across seeds).
- Controls are benign look-alikes; a control incident counts as a false alarm.
- *Expected outcome met* counts runs that meet everything a scenario expects:
  incident or none, minimum band, predictions, rejected decoys and techniques.

