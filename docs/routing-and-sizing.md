# Routing and capacity sizing

Each planning run routes a monthly demand snapshot through normal operation and the selected failures. It then sizes each surviving link direction against the utilization limit for that case. The same month can leave every pair reachable and still require a capacity upgrade. [Run orchestration](../api/planning.py#L448) · [Planning policy](../scenarios/demo.yaml#L82)

## Reproduce the Pacific cable cut

PAC-1 joins Seattle and Tokyo. Cutting it removes both directions. Traffic can cross the Pacific on the surviving San Jose–Seoul circuit, PAC-2, which starts with 400 Gbps in each direction. With the [application running locally](../README.md#run-the-application), paste this into a shell with Python 3. It asks the API for the 36-month expected-growth study with normal operation and the PAC-1 cut, then reads the first and last months from that saved run.

```bash
python3 - <<'PY'
import json
from urllib.request import urlopen

def read(path):
    with urlopen("http://127.0.0.1:8000/api/" + path, timeout=60) as response:
        return json.load(response)

cut = "trans-pacific-single"
run = read(f"baseline/run?growth_case=expected&start_month=2027-01&horizon_months=36&failure_sets={cut}")
print("Month   Condition  SJC→ICN  ICN→SJC  Stranded  (Gbps)")
for offset in (0, 35):
    for condition, label in (("normal", "Normal"), (cut, "Cut")):
        case = read(f"runs/{run['id']}/failures/{condition}?month_offset={offset}")
        links = case["links"]
        forward = links["PAC-SJC-ICN-F"]["load_gbps"]
        reverse = links["PAC-SJC-ICN-R"]["load_gbps"]
        print(f"{case['month'][:7]} {label:9} {forward:7.1f}  {reverse:7.1f}  {case['stranded_gbps']:8.1f}")
PY
```

| Month | Condition | San Jose → Seoul | Seoul → San Jose | Network-wide stranded |
| --- | --- | ---: | ---: | ---: |
| Jan 2027 | Normal | 175.0 Gbps | 64.0 Gbps | 0 Gbps |
| Jan 2027 | PAC-1 cut | 324.0 Gbps | 116.0 Gbps | 0 Gbps |
| Dec 2029 | Normal | 364.2 Gbps | 133.2 Gbps | 0 Gbps |
| Dec 2029 | PAC-1 cut | 674.3 Gbps | 241.4 Gbps | 0 Gbps |

The terminal command `uv run --locked python -m planner --failure-set trans-pacific-single` evaluates the starting snapshot, so its busiest direction carries 324 Gbps. Its `delivered_gbps` field counts offered demand with an eligible route. In December 2029 every pair still has a route, even though the forward direction sees 168.6% of line rate. The simulation does not predict packet loss or achieved throughput under congestion.

The cut first exceeds the 360 Gbps failure budget in July 2027. A 12-month subsea lead time puts the order in July 2026. Adding 400 Gbps forward gives a 720 Gbps failure budget at 90% of 800 Gbps. At the final month's 674.3 Gbps load, **45.7 Gbps** remains before the planning limit and **125.7 Gbps** before line rate. The reverse direction reaches 60.4% of its own 400 Gbps and needs no addition in this study. [Inputs and growth policy](../scenarios/demo.yaml) · [Circuits and starting demand](../gen/demo.py)

## From a topology to link loads

1. **Resolve the failure.** Capacity and cost belong to a directed link. A physical circuit groups its directions. A shared-risk link group (SRLG) can remove several circuits in a single event. A site outage removes its incident links and strands demand with that site as an endpoint. A `region_pairs` selector removes direct links between those regions. Traffic can still traverse a third region. [Link model](../planner/engine/models.py#L28) · [Failure expansion](../planner/engine/failures.py#L110)
2. **Find eligible next hops.** For each destination and set of link-kind exclusions, `RoutingPlan._shortest_paths` runs Dijkstra backwards over the surviving directed graph and records every outgoing adjacency on a shortest path. Configured decimal costs share an exact integer scale, so `0.1 + 0.2` and `0.3` tie. A hard pin selects its declared directed path and strands the pair if an adjacency is unavailable. [Reverse Dijkstra](../planner/engine/routing.py#L132) · [Cost normalization](../planner/engine/routing.py#L28) · [Policy handling](../planner/engine/routing.py#L190)
3. **Spread and sum demand.** In order of decreasing remaining cost, each node divides the traffic it has received equally across its eligible outgoing adjacencies. The resulting fraction on a link is multiplied by the pair's demand in Gbps. These contributions are added per link and service. A volume-only change reuses the computed fractions. A failure can reuse a route whose eligible edges all survive. [Traffic split](../planner/engine/routing.py#L154) · [Link-load aggregation](../planner/engine/routing.py#L215) · [Failure route reuse](../planner/engine/routing.py#L108)

### Five-node split

All three `S` to `T` paths have total cost 3. With 120 Gbps at `S`, its two outgoing adjacencies carry 60 Gbps each. `B` then splits its 60 Gbps between two adjacencies. The three complete paths carry 60, 30 and 30 Gbps. `T` receives the full 120 Gbps. [Hand-checked routing test](../tests/test_engine.py#L105)

```mermaid
flowchart TD
    S["S · 120 Gbps offered"] -->|"Cost 1 · 60 Gbps"| A["A"]
    S -->|"Cost 1 · 60 Gbps"| B["B"]
    A -->|"Cost 2 · 60 Gbps"| T["T · 120 Gbps reached"]
    B -->|"Cost 2 · 30 Gbps"| T
    B -->|"Cost 1 · 30 Gbps"| C["C"]
    C -->|"Cost 1 · 30 Gbps"| T
```

## Size a surviving direction

Consider the `S → B` direction with 100 Gbps installed. Demand rises from 80 Gbps in January 2027 to 120 Gbps in February. If `S → A` fails, all demand shifts to `S → B`. At each month and failure, required capacity is `offered load / utilization limit`. Excess is `max(0, offered load − installed capacity × utilization limit)`. The capacity plan takes the largest requirement across the horizon and records the earliest breach separately. [Link sizing](../planner/engine/sizing.py#L38)

| Month | Case | Offered on `S → B` | Limit | Required | Excess |
| --- | --- | ---: | ---: | ---: | ---: |
| January | Normal | 40 Gbps | 70% | 57.14 Gbps | 0 Gbps |
| January | `S → A` down | 80 Gbps | 90% | 88.89 Gbps | 0 Gbps |
| February | Normal | 60 Gbps | 70% | 85.71 Gbps | 0 Gbps |
| February | `S → A` down | 120 Gbps | 90% | 133.33 Gbps | 30 Gbps |

February drives both the requirement and first breach. With a 100 Gbps terrestrial increment, round the 33.33 Gbps shortfall up to 100 Gbps. The three-month lead time puts the order-by date at November 1, 2026. That date precedes the forecast and exposes a procurement gap. The upgrade brings February failure utilization to 60% at the same offered load. Each recommendation describes a direction. Combine directions into physical orders using the applicable circuit catalogue. [Monthly sizing entry point](../planner/engine/sizing.py#L116)

Run the example from the repository root with Python 3.12 or later.

```bash
python - <<'PY'
from datetime import date

from planner.engine import Demand, Failure, Link, RoutingPlan, Site, Topology, plan_capacity

edges = (("S", "A", 1), ("S", "B", 1), ("A", "T", 2),
         ("B", "T", 2), ("B", "C", 1), ("C", "T", 1))
topology = Topology(
    tuple(Site(site, site, "Example") for site in "SABCT"),
    tuple(Link((source + target).lower(), source, target, 100, cost)
          for source, target, cost in edges),
)
normal = RoutingPlan(topology)
cut = normal.with_failure(Failure("sa-cut", disabled_links=frozenset({"sa"})))
cases = []
for demand in (80, 120):
    snapshot = (Demand("S", "T", "media", demand),)
    cases.append((normal.simulate(snapshot), cut.simulate(snapshot)))

plan = next(
    row for row in plan_capacity(topology, cases, start_month=date(2027, 1, 1))
    if row.link_id == "sb"
)
print(f"Required {plan.required_gbps:.2f} Gbps, add {plan.add_gbps:g} Gbps")
print(f"Order by {plan.order_by} for breach on {plan.exhaustion_month}")
PY
```

## Check a result

- **Conservation.** For every pair, reachable plus stranded demand equals offered demand. At each node, total outgoing minus incoming link load equals the reachable demand sourced there minus the reachable demand terminating there. Summing all link loads counts multihop traffic on each hop. The validator catches a missing transit link load even when headline demand totals still agree. [Validation](../planner/engine/validation.py#L9) · [Transit corruption test](../tests/test_growth_scenarios.py#L220)
- **Reachability and overload.** A disabled link has no utilization value. A connected pair contributes its full offered load even if a surviving link is above line rate. A stranded pair needs a usable path. The model uses steady-state forwarding, uniform ECMP fractions and propagation latency estimates. Actual flow hashing and queueing can change measured utilization and application latency. [Model assumptions](model-card.md)
- **Time and comparisons.** Inspect a saved case with `failure_snapshot` to see the loads used for a specific month and failure. `compare_runs` reports current-minus-baseline changes with both link records. For a capacity-only comparison, keep demand, dates, and selected failures fixed. A launch uses dated segments matched to their own background. Its deadlines are separate from the recurring monthly plan. [Case inspection](../api/planning.py#L542) · [Run comparison](../api/planning.py#L586) · [Temporary-event sizing](../api/episodes.py#L40)
