# Route-aware operations replay

The replay uses the planner's 12-site topology and engine. Every five minutes it places synthetic traffic onto directed links. Separately generated application probes have service, origin, destination and p95 latency. The engine supplies the link IDs for each probe's path, so the incident join can use both direction and time. [Replay generation](../planner/monitor/operations.py#L287) · [Path and probe samples](../planner/monitor/operations.py#L155)

```mermaid
flowchart TD
    W["Exclude scheduled maintenance windows"] --> U["Link utilization above 80% for three polls"]
    U --> G["Group overlapping hot links by SRLG or site"]
    G --> C{"Probe on a hot direction at the same time?"}
    P["Probe p95 over 30% above its baseline"] --> C
    C -->|"Yes"| H["High-severity incident"]
    C -->|"No"| L["Link warning"]
```

The grouping key is the link's primary shared-risk link group, or its source site for an ungrouped link. A merged incident can span several link windows, so the probe join checks each implicated direction's own intervals. The reported policy excess is the largest directional load above the 70% operating target. This avoids adding the same traffic again at its next hop. A stale counter stays unavailable on the path chart, with a separate flag after 15 minutes. [Grouping and incident logic](../planner/monitor/operations.py#L140)

| Replay input | Report outcome |
| --- | --- |
| San Jose ↔ Seoul hot in both directions under PAC-2 | One high-severity incident with **99.3%** peak utilization. The routed streaming probes rise **54.3%** and **42.7%** above their reference p95. |
| Tokyo → Singapore probe rises **44.0%** in the same window | Its route follows a different link, so the spike does not raise the PAC-2 incident severity. |
| Dublin ↔ London hot during EU-WEST maintenance | Both directions are retained in the suppression record. |
| Tokyo → Singapore counter stops reporting | Its final reading is **20 minutes** old at the end of the replay. |

The aligned PAC-2 evidence narrows the investigation to a time and set of links. Establishing a root cause would need additional observations such as queues or packet loss.

The API includes two conditional planning signals. If PAC-2 fails during the temporary surge, the engine routes Seattle → Tokyo to **136%** of installed capacity with all demand still reachable. Under a separate 35% annual steady-growth case, that direction crosses its failure policy limit in **May 2027** when tested with PAC-2 unavailable. Its 12-month lead time gives a **May 2026** order-by date. These results use different demand assumptions and answer different questions. [Failure and sizing calculations](../planner/monitor/operations.py#L245)

Open the telemetry view or call `GET /api/evidence/operations` to inspect the signals and timestamps.
