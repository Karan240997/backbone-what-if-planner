# Route-aware operations replay

The operations replay uses the same 12-site topology and routing engine as the planning workspace. Its link counters and application probes are reproducible synthetic observations. A distinct seeded latency series follows each configured service and OD probe, while the engine places each interval's traffic demand onto directed links. The two measurements are aligned at five-minute timestamps.

## From signal to incident

- A link is hot after three consecutive samples above 80% utilization. Overlapping detections on links in the same primary shared-risk link group are rolled into one incident. If a link has no SRLG the source site is its grouping key.
- Scheduled maintenance masks observations from paging during the matching resource and time window. The display keeps the affected link IDs and suppression reason.
- A route-matched service with a simultaneous p95 increase above 30% raises incident severity to high. The join checks the routing engine's link fractions and overlapping sample times. Latency changes elsewhere do not raise this incident's severity. Temporal correlation and route membership narrow down the investigation. They do not establish a root cause.
- The report identifies the largest excess above the demo's 70% normal policy across any implicated direction. Reporting a maximum avoids counting traffic multiple times as it traverses links.
- A missing counter is represented by an unavailable path-utilization sample. After more than 15 minutes without a poll the interface is flagged stale.

## What the fixture shows

| Signal | Result |
| --- | --- |
| PAC-2 incident | Both San Jose–Seoul directions group under one high-severity incident with 99.3% peak utilization. Correlated streaming p95 rises 54.3% San Jose → Seoul and 42.7% Seoul → San Jose. |
| Comparison probe | Tokyo → Singapore p95 also rises 44.0%, but its route does not cross the PAC-2 incident links. |
| Maintenance | Planned EU-WEST work suppresses both hot Dublin–London directions. |
| Hypothetical failure exposure | During the Pacific traffic surge, a simulated PAC-2 loss would move enough load to Seattle → Tokyo to reach 136% utilization. The model keeps all traffic reachable, although surviving capacity would be overloaded. |
| Conditional capacity runway | Under a separate steady-demand forecast of 35% annual growth, the first Seattle → Tokyo breach is May 2027 with a May 2026 order-by date. The 90-day runway alert is inactive for the replay date. |
| Stale telemetry | Tokyo → Singapore's counter is 20 minutes old at the final sample. |

Access the replay through the telemetry view or `GET /api/evidence/operations`. The synthetic observations support a repeatable walkthrough. The forecast and simulated failure describe conditional exposure independently of the observed replay signals.
