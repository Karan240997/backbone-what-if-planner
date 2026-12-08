# Model card | Backbone What-If Planner

| Assumption | Interpretation and check |
| --- | --- |
| Demand | The planning demo uses a reproducible synthetic traffic snapshot in Gbps across five services. Service growth is compounded monthly using the rates in `scenarios/demo.yaml`. |
| Timing | Aggregate only aligned time bins before taking a peak. The near-term analytics backtest uses rolling training prefixes. Long-term expected growth uses explicit service assumptions. The forecast explorer also fits monthly busy-hour P95 histories and reports rolling-origin error. |
| Routing | Positive routing costs determine the route. Equal-cost outgoing adjacencies receive equal aggregate traffic fractions. Correctness tests compare to hand calculations and an independent small-graph reference. |
| Failure | A physical circuit or SRLG can disable multiple directed edges. A site failure disables incident edges and makes flows to and from that site unreachable. |
| Latency | Weighted propagation distance approximates path stretch. Actual service latency also depends on queueing and processing delays. |
| Planning limits | Normal 70%, failure 90%. Threshold crossings represent planning risk. A routed demand may exceed a link's physical capacity. Stranded traffic has no available route. |
| Procurement | Upgrade steps and lead times are editable assumptions. The plan computes the first breach month and a horizon-wide increment. The date can already be in the past, which signals a lead-time exposure in the scenario. |
| Calibration | The calibration fixture injects a biased split and measures improvement on separate synthetic counters. The archived Abilene replay verifies route reconstruction. The TCP replay supplies separately counted payload bytes from a local topology. Operator calibration requires aligned production observations. |
| Detection | Precision, recall, and time to detect are measured on labeled synthetic incidents. Transfer to a live network depends on counter quality, seasonal load, and maintenance patterns. |

[Experiment provenance, limitations and reproducible numbers](standards-and-evidence.md)

The included engine models deterministic steady-state routing for defined failures and traffic. A live use case needs independent approval of the input assumptions and reconciliation against observed network behavior.
