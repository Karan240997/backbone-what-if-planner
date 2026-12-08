# Backbone What-If Planner

Backbone What-If Planner models where traffic goes when a circuit, shared fiber group or site fails. For each surviving link direction it reports the load, the first month a planning limit is exceeded, how much capacity to add, and the latest month to place the order. Traffic that loses its path is reported separately.

[Operator guide](docs/using-the-planner.md) · [System architecture](docs/architecture.md) · [Routing and sizing](docs/routing-and-sizing.md) · [Source tree and development](docs/development.md) · [CI runs](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml)

## Run the application

From the repository root, start the React client, FastAPI service, PostgreSQL database and planning worker with Docker Compose. FastAPI serves the compiled client on the same port as the API.

```bash
docker compose up --build --detach --wait
```

Open [the workspace](http://127.0.0.1:8000) or [the API reference](http://127.0.0.1:8000/docs). Use `docker compose down` to stop the stack and keep the database volume. A [local SQLite setup](docs/development.md#local-development) is available for development. For an installation-free example, download [the standalone Pacific simulation](docs/Backbone_Decision_Lab.html) and open it in a browser.

![Planning workspace with the network map, failure controls and directional upgrade results](docs/screenshots/baseline.png)

## Follow a planning run

```mermaid
flowchart TD
    Inputs["Topology branch, demand and failure policy"] --> Freeze["Submit a job with a frozen input snapshot"]
    Freeze --> Route["Compute reachable paths for each failure"]
    Route -->|Reachable demand| Size["Compare monthly link loads with their limits"]
    Route -->|No eligible path| Lost["Record stranded demand by site pair"]
    Size --> Result["Save link and pair results under a run ID"]
    Lost --> Result
    Result --> Compare["Compare a branch with its baseline"]
    Result --> Report["Read order dates and quarterly additions"]
```

1. **Define the study.** Choose a growth case, time horizon and failure sets. The bundled three-region topology has 12 sites and 24 physical circuits represented as 48 directed links. Its default study evaluates normal operation and 39 individual physical-circuit or fiber-group failures. [Inputs and policy](scenarios/demo.yaml)
2. **Route demand.** For each case the engine removes affected links, applies traffic-class constraints and allocates demand to eligible next hops. A surviving direction can be overloaded even when every destination remains reachable. [Routing example and split diagram](docs/routing-and-sizing.md)
3. **Inspect the decision.** The first month over the limit sets the deadline. The largest capacity requirement across the horizon sets the upgrade size. The results show which failure, service and direction drove the recommendation. [Case snapshot and quarterly report](docs/using-the-planner.md)
4. **Change one assumption.** Edit a branch, rerun with matching growth and failure inputs, then open the comparison. Keeping the original run lets an operator inspect the previous routing and the effect of the edit. [Job and snapshot lifecycle](docs/architecture.md)

## Worked example — a Pacific cable cut

Suppose the Seattle → Tokyo cable is unavailable during the expected-growth study. In December 2029, the surviving San Jose → Seoul direction carries **364.2 Gbps of normal traffic plus 310.1 Gbps shifted by the cut**. The 674.3 Gbps total is offered demand. It exceeds the installed capacity of 400 Gbps.

![Monthly modeled load on San Jose to Seoul from January 2027 to December 2029. The cable-cut curve first exceeds the 360 Gbps budget in July 2027 and ends at 674.3 Gbps, below the proposed 720 Gbps budget.](docs/figures/pacific-capacity.png)

| Decision | Calculation from the simulation |
| --- | --- |
| How much capacity is required? | The failure limit is 90%. The end-of-horizon load requires **674.2922 ÷ 0.90 = 749.2 Gbps** of installed capacity. |
| What would the change accomplish? | One 400 Gbps subsea increment brings the direction to **800 Gbps**. The route still carries 674.3 Gbps. Utilization falls from **168.6% to 84.3%**, leaving 45.7 Gbps to the policy limit. |
| When is the order due? | The first breach occurs in **July 2027**. The assumed 12-month subsea lead time gives an order date of **July 2026**, six months before the study begins. |
| What remains elsewhere? | In the full default failure sweep, two other directions still require 500 Gbps combined after the edit. Turning directional recommendations into purchase orders requires matching them to the operator’s physical circuits. |

The dashed lines show the 90% failure budgets. Under normal routing, the same direction first crosses its separate 70% budget of 280 Gbps in December 2028. The Pacific network and demand are synthetic. Each point comes from the application's monthly snapshots. [Reproduce the figure](docs/development.md#regenerate-the-capacity-figure) · [Watch the narrated application walkthrough](docs/Backbone_Planner_Demo.mp4)

## Other decisions the app supports

| Question | Where to investigate |
| --- | --- |
| Does a 48-hour software rollout need extra capacity during a cable cut? | Compare the launch window with the same month's background traffic. The temporary spike has its own capacity and reachability results. [Operator guide](docs/using-the-planner.md) |
| Can a service add 400 Gbps from Seattle to Tokyo? | Type the request, check the proposed direction, units and start date, then evaluate the incremental impact. [Request intake](docs/request-intake.md) |
| Is a latency increase on a path that actually uses a hot cable? | Compare probe routes and timestamps with link observations, and inspect maintenance suppression. [Route-aware operations](docs/route-aware-operations.md) |
| How sensitive is the plan to its demand forecast? | Compare declared growth, fitted P50 and a simultaneous P90 stress case. [Monthly forecasting](docs/long-horizon.md) · [Weekly backtests](docs/forecast-backtest.md) |

## Validation and limits

- **Historical routing.** The engine matches all 132 inter-router route vectors in the published Abilene matrix. The link-load comparison uses the same historical demand on both sides. It establishes route reconstruction under the archived weights. [Replay the archive](docs/public-replay.md)
- **Independent measurements.** A TCP experiment counts bytes received on two local relay paths. Its policy-aware prediction has **5.995%** held-out median link error, above the 5% target. Actual operator calibration requires aligned demand and interface observations. [Sources, methods and limits](docs/standards-and-evidence.md)
- **Runtime.** The recorded 1,000-site benchmark sweeps 2,681 failures for 12 active origin–destination pairs at one timestamp. Reusing unaffected routes reduced that sweep from **25.817 s to 5.679 s** on the recorded host with four workers. [Benchmark results](bench/results.json)
- **Repeatability.** The release record includes browser and API comparisons, independent PostgreSQL checks and recovery of a queued job across container recreation. [Verification record](docs/release-verification.md) · [Model assumptions](docs/model-card.md)
