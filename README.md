# Backbone What-If Planner

**[Open the live planner](https://backbone-what-if-planner.onrender.com)** · **[Illustrated walkthrough](docs/WALKTHROUGH.md)** · [Two-minute Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) · [Run it on your computer](#run-the-application)

A capacity planning tool for a global network backbone. It answers the question network capacity teams face every quarter:

> *If one of our long-distance cables breaks, which other connection gets overloaded, how much capacity should we add to it, and by when must we order it?*

You describe the network (sites and the circuits between them), how much traffic flows between sites and how fast it grows. The planner breaks each circuit in turn, works out where the traffic goes instead, checks every connection against its safe limit month by month, and tells you what to buy and when.

![The live planner after a Seattle to Tokyo cable cut: San Jose to Seoul carries 364.2 Gbps of normal traffic plus 310.1 Gbps shifted by the cut, 674.3 Gbps in total on a 400 Gbps connection.](docs/walkthrough/12-case-snapshot.png)

*The live planner after a Seattle–Tokyo cable cut, December 2029: the surviving San Jose → Seoul connection would need to carry 674.3 Gbps on 400 Gbps of capacity.*

## Start here

| If you want to… | Open | Time |
| --- | --- | --- |
| Use the real application now, no install | **[Live planner](https://backbone-what-if-planner.onrender.com)** | 1 minute to start |
| Understand every page and flow, with screenshots | **[Illustrated walkthrough](docs/WALKTHROUGH.md)** | 10–15 minutes to read |
| See the main decision on one page | [Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) | 2 minutes |
| Run a private copy or change the code | [Run the application](#run-the-application) | 5 minutes to set up |

**About the live planner.** It runs on Render's free plan:

- **Waking up:** the server sleeps after about 15 minutes without visitors, so the first page can take up to a minute to load.
- **Shared copy:** everyone who opens the link uses the same copy.
- **Saved runs:** they are cleared when the server restarts. The starting network and all the examples are always there.

## At a glance

- **The headline result.** In the bundled Pacific study, losing the Seattle–Tokyo cable pushes the San Jose → Seoul connection to **168.6%** of its 400 Gbps capacity by December 2029. The planner recommends adding **400 Gbps**, one standard undersea step. The connection first goes over its safe limit in **July 2027**. Undersea capacity takes about 12 months to deliver, so the order was due in **July 2026**, six months *before* the study begins in January 2027.
- **What is real and what is example data.** The network, its traffic and its growth rates are a realistic but *invented* 12-site example. The routing engine is checked against real public traffic data from the Internet2 Abilene network (2004). See [Where the numbers come from](#where-the-numbers-come-from).
- **Stack.** Python 3.12, FastAPI, React and TypeScript, SQLite or PostgreSQL, Docker, GitHub Actions, deployed on Render.
- **Author.** Sai Karan Kondapalli · [GitHub profile](https://github.com/Karan240997) · [Email](mailto:saikaran.k97@gmail.com)

## What you can do with it

Each row is a decision flow. The walkthrough shows every click and screen.

| Flow | Question | What the planner finds |
| --- | --- | --- |
| [Start screen](docs/WALKTHROUGH.md#11-the-start-screen) | What needs upgrading under every single-circuit and shared-fiber failure? | 3 directions need 900 Gbps in total; two undersea orders are due July 2026 |
| [A. Cable cut](docs/WALKTHROUGH.md#flow-a-a-pacific-cable-is-cut) | What if the Seattle–Tokyo cable fails? | San Jose → Seoul reaches 168.6%; add 400 Gbps, and the order is already six months late |
| [B. Add capacity](docs/WALKTHROUGH.md#flow-b-fix-it-by-adding-capacity) | Does 800 Gbps on San Jose–Seoul fix it? | Yes: the peak falls to 84.3% |
| [C. Change routing](docs/WALKTHROUGH.md#flow-c-try-changing-routing-instead) | Can rerouting avoid the purchase? | No: 5 links overload and 600 Gbps more is needed |
| [D. Reachability](docs/WALKTHROUGH.md#flow-d-when-capacity-cannot-help-stranded-traffic) | Does more capacity fix a whole-site outage? | No: up to 722.4 Gbps has no route at all; it needs another path or site |
| [E. Launch spike](docs/WALKTHROUGH.md#flow-e-a-48-hour-launch-spike) | Can we absorb a 48-hour, 4× software-update launch? | Only with mitigation: Pacific links reach 105.3% if a cable is cut during the launch |
| [F. New request](docs/WALKTHROUGH.md#flow-f-a-new-service-asks-for-400-gbps) | Can we add 400 Gbps of Seattle → Tokyo streaming? | Not as requested: the upgrade plan grows from 900 to 2,400 Gbps |

Supporting pages cover demand forecasting, telemetry with a route-aware incident, calibration, benchmarks and the public-data check. [See them in the walkthrough](docs/WALKTHROUGH.md#part-3-supporting-analysis).

## Worked example: the Pacific cable cut in detail

Suppose the Seattle → Tokyo cable is unavailable during the expected-growth study. In December 2029, the surviving San Jose → Seoul direction carries **364.2 Gbps of normal traffic plus 310.1 Gbps shifted by the cut**. The combined **674.3 Gbps** is the traffic that would try to use a 400 Gbps connection. A modeled value above 100% signals that the connection is too small for the offered traffic.

![Monthly modeled load on San Jose to Seoul from January 2027 to December 2029. The cable-cut curve first exceeds the 360 Gbps budget in July 2027 and ends at 674.3 Gbps, below the proposed 720 Gbps budget.](docs/figures/pacific-capacity.png)

| Decision | Calculation from the simulation |
| --- | --- |
| How much capacity is required? | The failure limit is 90%. The end-of-horizon load requires **674.2922 ÷ 0.90 = 749.2 Gbps** of installed capacity. |
| What would the change accomplish? | The forward direction drives one full-duplex increment, bringing installed capacity to **800 Gbps each way**. The forward direction still carries 674.3 Gbps, so utilization falls from **168.6% to 84.3%**, leaving 45.7 Gbps below the 720 Gbps policy limit. The reverse direction carries only 241.4 Gbps under the same cut and drives no purchase. |
| When is the order due? | The first breach occurs in **July 2027**. The assumed 12-month subsea lead time gives an order date of **July 2026**, six months before the study begins. |
| What remains elsewhere? | In the full default failure sweep, two other directions still require 500 Gbps combined after the edit. The quarterly report turns these directional needs into physical circuit orders. |

The dashed lines show the 90% failure budgets. Under normal routing, the same direction first crosses its separate 70% budget of 280 Gbps in December 2028. Each point comes from the application's monthly snapshots. [The decision in three pictures](docs/design.md) · [Check both directions against the API](docs/routing-and-sizing.md#reproduce-the-pacific-cable-cut) · [Reproduce the figure](docs/development.md#regenerate-the-capacity-figure)

## How a planning run works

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

1. **Define the study.** Choose a growth case, time horizon and failure tests. [Failure tests](docs/WALKTHROUGH.md#failure-tests-and-the-driving-case)
2. **Route demand.** For each failure, the engine removes the broken links and sends each site pair's traffic over the lowest-cost surviving paths, splitting it equally where paths tie. A surviving link can be overloaded even when every destination is still reachable. [Routing example and split diagram](docs/routing-and-sizing.md)
3. **Size capacity.** For every month and every failure, the engine compares each link's load with its limit. The first month over the limit, minus the delivery lead time, sets the order date. The largest requirement across the horizon sets the upgrade size. [Sizing rules](docs/routing-and-sizing.md)
4. **Compare a change.** Edit a branch, rerun it with the same growth and failure tests, then open **Baseline diff**. The earlier run stays saved, so you can always see what changed. [Job and snapshot lifecycle](docs/architecture.md)

## Where the numbers come from

| Data | Real or example? | Used for |
| --- | --- | --- |
| The 12-site network, its circuits and starting traffic | **Example**, declared in [gen/demo.py](gen/demo.py) | Everything on the Planning pages |
| Growth rates, limits, purchase steps, lead times, failure tests | **Example assumptions**, in [scenarios/demo.yaml](scenarios/demo.yaml) | Order dates and upgrade sizes |
| Traffic history for forecasts and telemetry | **Generated** with fixed random seeds, so results repeat exactly | Forecast explorer and Telemetry |
| Internet2 Abilene, week of March 1, 2004 | **Real public data**, downloaded from the [University of Texas archive](https://www.cs.utexas.edu/~yzhang/research/AbileneTM/) | Checking the routing engine on the Public data evidence page |
| TCP experiment | **Real measurements** on one machine | Comparing predicted and measured traffic split |

Example rows and the limits of each source are in [Input files, example rows and limits](docs/data-sources.md).

## Validation and limits

- **Historical routing.** The engine matches all 132 inter-router route vectors in the published Abilene matrix. The link-load comparison uses the same historical demand on both sides. It establishes route reconstruction under the archived weights. [Replay the archive](docs/public-replay.md)
- **Independent measurements.** A TCP experiment counts bytes received on two local relay paths. Its policy-aware prediction has **5.995%** held-out median link error, above the 5% target. Actual operator calibration requires aligned demand and interface observations. [Sources, methods and limits](docs/standards-and-evidence.md)
- **Runtime.** The recorded 1,000-site benchmark sweeps 2,681 failures for 12 active origin–destination pairs at one timestamp. Reusing unaffected routes reduced that sweep from **25.817 s to 5.679 s** on an AMD EPYC 9V74 host with four workers. [Sparse workload](bench/results.json)
- **Traffic density.** With 250 sites and 2,000 active directed pairs, a separate four-worker run on an Intel Xeon Platinum 8573C swept 681 named outages in **41.466 s** with fresh plans and **11.706 s** with reuse. Both implementations produced identical per-case summaries. [Dense workload](bench/dense-250.json)
- **Repeatability.** The release record includes browser and API comparisons, independent PostgreSQL checks and recovery of a queued job across container recreation. [Verification record](docs/release-verification.md) · [Model assumptions](docs/model-card.md)
- **Out of scope.** The routing study covers steady-state internal forwarding. Internet-edge exit policy, device convergence, queueing and packet loss need other inputs and models.

## Run the application

The [live planner](https://backbone-what-if-planner.onrender.com) needs no setup. To run your own private copy, which keeps your saved work, install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run:

```bash
git clone https://github.com/Karan240997/backbone-what-if-planner.git
cd backbone-what-if-planner
uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
```

When the terminal shows `Uvicorn running on http://127.0.0.1:8000`, open [http://127.0.0.1:8000](http://127.0.0.1:8000). To run it as separate database, worker and web containers instead, use `docker compose up --build --detach --wait`.

**New to the terminal, or using Windows?** The [step-by-step install guide](docs/INSTALL.md) explains every step for macOS, Windows and Linux. It shows what the terminal should print, how to stop and restart the planner, and how to fix common errors.

## For developers

| To change or trace | Start here |
| --- | --- |
| The web interface | [web/src](web/src) (React and TypeScript). The built copy served by the app is in `web/dist` |
| HTTP API, database and background jobs | [api/main.py](api/main.py), [api/store.py](api/store.py), [api/jobs.py](api/jobs.py) |
| Routing, failures and capacity sizing | [planner/engine](planner/engine) |
| The example network and its assumptions | [gen/demo.py](gen/demo.py), [scenarios/demo.yaml](scenarios/demo.yaml) |
| Forecasting and telemetry | [planner/forecast](planner/forecast), [planner/monitor](planner/monitor) |
| Tests, benchmarks and release checks | [tests](tests), [bench](bench), [scripts](scripts) |

Common commands, run from the project folder (the full test suite and frontend build need [Node.js 24](https://nodejs.org/) as well as uv):

```bash
make install                                   # install Python and web dependencies
make test                                      # run the Python tests with coverage
make lint typecheck                            # style checks, mypy and the frontend build
uv run --locked python -m planner --help       # run the routing engine from the command line
```

The full guide, including frontend live reload and the PostgreSQL test suite, is in [Source tree and development](docs/development.md). The system design is in [Application architecture](docs/architecture.md).

## How I built this

I designed the planning workflow and defined how to validate its results. For the Pacific cable cut, I wanted the planner to answer three questions. Where does the traffic go? How much capacity does the surviving circuit need in each direction? When would the team need to order it?

I used OpenAI Codex to implement the design, iterate on the app, run the tests and revise the documentation. One of my validation criteria was that increasing capacity alone should lower utilization while leaving the routed traffic unchanged. The first public import brought in work from an existing workspace.

Three choices explain the implementation. In the routing engine, reverse Dijkstra finds the eligible next hops to a destination, and the traffic split happens at each hop. In capacity planning, the worst month determines the size while the first breach and delivery time determine the order date. In the worker, a lease token prevents a restarted worker from publishing over a newer attempt. The regression checks exercise fractional-cost ties, the Pacific cut and recovery after process recreation. [Routing](planner/engine/routing.py) · [Sizing](planner/engine/sizing.py) · [Worker](api/jobs.py) · [CI](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml)

The request form uses a small rule-based parser. It shows the interpreted endpoints, rate and month before an operator authorizes a run.
