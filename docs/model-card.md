# Model card

Backbone What-If Planner estimates directed link load, reachability, and upgrade timing under defined routing policies and failures. Its primary planning inventory, demand history, and incident traffic are synthetic.

| Model choice | Interpretation |
| --- | --- |
| Planning demand | The default topology has five services with a reproducible starting snapshot in Gbps. Declared growth cases compound service rates monthly. Regional changes and dated launch episodes have their own input assumptions. |
| Time alignment | The traffic data pipeline adds rates within the same timestamp before selecting a busy hour. A temporary launch is evaluated on its own time window alongside the recurring monthly demand. |
| Fitted demand | The optional fitted modes use synthetic monthly busy-hour P95 history by service and origin region. Fitted P50 uses the central projection. Fitted P90 applies each series’ upper projection together as a demand stress case. Groups with insufficient input data use a documented declared-growth fallback. |
| Routing | Positive link costs determine shortest paths. Each eligible next hop receives an equal share in the aggregate model. A configured pin or a prohibited link type can change the route. |
| Failure | A physical circuit or shared-risk link group can remove multiple directions. A site failure removes incident links and leaves demand to or from the failed site stranded. |
| Load and reachability | The engine reports the offered load along each eligible path. Modeled utilization can exceed 100%. Stranded traffic has no route under the selected topology and policy. |
| Latency | A path’s latency is the sum of its configured link estimates. The result averages those sums over the modeled traffic split. Actual service latency also depends on queueing and processing. |
| Procurement | Default planning limits are 70% in normal operation and 90% in a failure case. Upgrade increments and lead times are scenario assumptions. An order-by month in the past indicates that the assumed provisioning window has already closed. |

The fitted model backtests score each service and origin region separately. [Fitted history, rolling-origin scores, and sample limitations](long-horizon.md)

## Evidence boundaries

| Experiment | What it checks |
| --- | --- |
| Engine fixtures | Link direction, eligible-next-hop fractions, correlated failures, and conservation against hand calculations and an independent small-graph reference. |
| Archived Abilene replay | Agreement with published route fractions and directed loads calculated from the same demand snapshot. The circuit cut shows a modeled reroute with the published static weights. |
| Local TCP replay | Link payload totals counted at receivers in a controlled topology. A split fitted on one replay is scored against a separate measured replay. |
| Detection and calibration views | Timing and errors against labeled synthetic telemetry incidents or intentionally biased splits. |

A production validation would compare time-aligned demand, interface counters, flow samples, and forwarding state, then confirm that fault definitions and limits reflect operational policy. [Evidence and reproduction](standards-and-evidence.md)
