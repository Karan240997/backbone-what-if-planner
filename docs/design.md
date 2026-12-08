# Backbone What-If Planner | Design note

**Decision.** Given service demand, routing constraints, and the failures a backbone must withstand, identify links that need capacity and the month to order it.

```mermaid
flowchart LR
    A["Versioned topology and demand"] --> B["Routing and failure engine"]
    B --> C["Capacity sizing"]
    C --> D["Run results and provenance"]
    D --> E["React workspace"]
    E -->|"Branch edits and run requests"| A
```

**Model.** Each circuit is represented by two directed links with separate loads and capacities. A shared-risk link group identifies several links affected by the same physical event. Reverse Dijkstra determines distances to a destination on the surviving graph. Traffic is distributed over eligible next hops in decreasing distance order. Unreachable traffic remains visible in the pair results. Each fixed topology and failure can reuse sparse route fractions across changes in volume.

**Sizing.** For each link and month, calculate load divided by its case-specific utilization limit, then take the maximum required capacity. Use the first month over the installed capacity to compute the order-by date and the maximum requirement over the horizon to round the increment to the link's upgrade step. A stranded pair needs reachability work. An upgrade on a surviving link can help when traffic has a route and headroom is the issue.

**Workflow.** The browser edits a scenario branch and submits a run to FastAPI. The browser queues work and reconnects to persisted job state on reload. PostgreSQL stores topology versions, frozen run inputs, job leases, progress and results. A separate worker claims queued jobs and publishes results transactionally. The local launch uses SQLite and an embedded worker. Matching input fingerprints support reproducible comparisons. The benchmark runner evaluates independent failures in separate processes.

**Evidence.** A hand-checked five-node route distinguishes hop-by-hop splitting from uniform end-to-end paths. The tests cover directionality, link group failures, unreachable traffic, conservation, and small exhaustive references. [The benchmark](../bench/results.json) records observed timing for defined workloads. The [Abilene replay](public-replay.md) tests archival routes using measured OD demand. The [TCP experiment](standards-and-evidence.md) compares a separate local measurement with modeled payload volume. Telemetry and incident labels in the demo are synthetic.

**Assumptions.** Uniform ECMP fractions model aggregate traffic. The model focuses on steady-state forwarding and uses synthetic service demand and configurable growth curves. The 70% normal and 90% failure planning limits, upgrade steps, and purchase lead times are configurable assumptions. A real deployment would calibrate on a simultaneous traffic matrix, counters, and flow samples, and validate fault and policy definitions against engineering records.
