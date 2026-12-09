# Backbone What-If Planner

**[Open the live planner](https://backbone-what-if-planner.onrender.com)** · **[Illustrated walkthrough](docs/WALKTHROUGH.md)** · [Two-minute Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) · [Under the hood](#under-the-hood) · [Run it on your computer](#run-the-application)

By **Sai Karan Kondapalli** · [GitHub](https://github.com/Karan240997) · [Email](mailto:saikaran.k97@gmail.com)

A capacity planning tool for a global network backbone: it simulates cable and site failures, reroutes the traffic, and tells a planning team which link to upgrade, by how much, and when to place the order.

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

## The problem

A backbone network connects a company's sites across regions (here the US, Europe and Asia Pacific). Traffic between sites grows every month, and new capacity, especially on undersea cables, takes up to a year to deliver. A capacity planning team has to answer, every quarter and for urgent one-off requests:

1. **Where** will the network run out of room, including when a cable or a whole site fails?
2. **How much** capacity should be added to each connection?
3. **When** must each order be placed so the capacity arrives in time?

What makes it hard:

- **Routing decides where traffic goes.** When a cable fails, its traffic moves to whatever paths remain, so one failure can overload a connection on the other side of the network.
- **Failures are correlated.** Several circuits can share one fiber route and fail together; a whole site can go offline.
- **Connections need spare room.** The planning policy here keeps links at or below 70% of capacity normally and 90% during a failure.
- **Growth is uneven.** Different services and regions grow at different rates, and some demand arrives as short spikes, such as a 48-hour software launch.
- **Lead times are long.** An order placed too late cannot be fixed by the planner; it can only show how late it is.

**The headline result.** In the bundled Pacific study, losing the Seattle–Tokyo cable pushes San Jose → Seoul to **168.6%** of its 400 Gbps capacity by December 2029. The planner recommends adding **400 Gbps**. The connection first goes over its safe limit in **July 2027**, and with a 12-month lead time the order was due in **July 2026**, six months *before* the study begins.

## Data sources

| Data | Real or example? | Used for |
| --- | --- | --- |
| The 12-site network, its circuits and starting traffic | **Example**, declared in [gen/demo.py](gen/demo.py) | Everything on the Planning pages |
| Growth rates, limits, purchase steps, lead times, failure tests | **Example assumptions**, in [scenarios/demo.yaml](scenarios/demo.yaml) | Order dates and upgrade sizes |
| Traffic history for forecasts and telemetry | **Generated** with fixed random seeds, so results repeat exactly | Forecast explorer and Telemetry |
| Internet2 Abilene, week of March 1, 2004 | **Real public data**, downloaded from the [University of Texas archive](https://www.cs.utexas.edu/~yzhang/research/AbileneTM/) | Checking the routing engine on the Public data evidence page |
| TCP experiment | **Real measurements** on one machine | Comparing predicted and measured traffic split |

The network, traffic and growth rates are a realistic but *invented* example, so the planning results show the method, not a real network. Example rows and the limits of each source are in [Input files, example rows and limits](docs/data-sources.md).

## Approach and key decisions

| Decision | What I chose | Why |
| --- | --- | --- |
| Routing model | A custom routing engine: lowest-cost paths, with traffic split equally across tied paths at every hop | Off-the-shelf simulators rarely fit a company's own network, constraints and failure definitions. The engine is small, tested by hand calculation, and checked against a real routing archive |
| Failure definitions | A failure catalogue in YAML: every single circuit, every shared fiber route, named cable events, maintenance plus a cut, and whole-site loss | Failure definitions belong to the operator, so they are configuration, not code. Duplicate outages are detected and simulated once (39 named tests, 33 distinct) |
| Capacity rule | Size each direction for its worst month across all failures; order by the first month over the limit minus the delivery lead time | Separates *how much* (worst case) from *when* (first breach), which is how procurement decisions are actually made |
| Purchase units | Undersea capacity in 400 Gbps steps with a 12-month lead time; land capacity in 100 Gbps steps with 3 months; both directions bought together | Matches how circuits are bought: one full-duplex order per physical circuit |
| Overload versus stranded traffic | Reported separately | More capacity fixes an overload; it cannot fix traffic with no route, which needs another path or site |
| Comparisons | Every change is an editable branch, compared with the unchanged baseline under the same growth, dates and failure tests | A difference then comes only from the change being tested |
| Forecasting | Simple baselines, damped trend, seasonal and gradient-boosting models, scored by rolling backtests; middle (P50) and high (P90) estimates | The plan should show how sensitive it is to the forecast, not hide it |
| Long simulations | A database-backed job queue with a background worker and leases | A three-year sweep over every failure can take a while; jobs survive restarts and are never published twice |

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

## Under the hood

```mermaid
flowchart LR
    UI["React + TypeScript web app<br/>map, controls, results"] -->|"HTTP / JSON"| API["FastAPI service<br/>33 API paths"]
    API <--> DB[("SQLite or PostgreSQL<br/>scenarios, jobs, runs")]
    Worker["Background worker"] <-->|"claim jobs, publish runs"| DB
    Worker --> Engine["Python planning engine<br/>routing · failures · sizing"]
    API --> Engine
    API --> Analytics["Forecasting and telemetry<br/>statsmodels · scikit-learn · DuckDB"]
```

### How a planning run works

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

### API

FastAPI publishes an interactive reference for every endpoint at [/docs on the live planner](https://backbone-what-if-planner.onrender.com/docs) (or `http://127.0.0.1:8000/docs` locally).

| Area | Endpoints | What they do |
| --- | --- | --- |
| Scenarios | `GET`/`POST /api/scenarios` · `GET /api/scenarios/{id}` · `GET /api/scenarios/{id}/topology` · `PATCH /api/scenarios/{id}/edits` · `GET /api/scenarios/{id}/audit` · `POST /api/scenarios/{id}/promote` | Create a branch of the network, edit circuits, read its change history, save an edited network as a new version |
| Simulation runs | `POST /api/scenarios/{id}/runs` · `POST /api/scenarios/{id}/jobs` · `GET /api/jobs/{job_id}` | Run a study at once, or queue it for the background worker and poll its progress |
| Results | `GET /api/runs/{run_id}` and `/links`, `/pairs`, `/failures/{failure_id}`, `/diff`, `/memo`, `/topology` | Upgrade plan, per-link and per-pair results, one failure in one month, comparison with the baseline, text memo, the network used |
| Service requests | `POST /api/requests/parse` · `POST /api/requests` | Turn a plain-English request into structured fields, then evaluate it against the same network |
| Forecasting and telemetry | `GET /api/forecasts` · `GET /api/forecasts/long-horizon` · `GET /api/telemetry/series` · `GET /api/alerts` · `GET /api/alerts/memo` | Weekly and monthly forecasts with backtests, link utilization series, detected incidents |
| Evidence | `GET /api/evidence/public-replay` · `GET /api/evidence/operations` · `GET /api/evidence/tcp-replay` · `GET /api/calibration` · `GET /api/benchmarks` | The public-data check, the route-aware incident, measured experiments and runtimes |
| Operations | `GET /api/health` · `GET /metrics` · `GET /api/config` · `GET /api/topologies/{version}` | Health check, Prometheus-format request and queue metrics, planning policy, stored network versions |

Example: simulate the Seattle–Tokyo cable cut on the live planner and print the run summary.

```bash
curl -s -X POST https://backbone-what-if-planner.onrender.com/api/scenarios/baseline/runs \
  -H 'Content-Type: application/json' \
  -d '{"growth_case": "expected", "horizon_months": 36, "failure_sets": ["trans-pacific-single"]}' \
  | python3 -c 'import json, sys; s = json.load(sys.stdin)["summary"]; print(s["overloaded_links"], "overloaded links,", s["total_upgrade_gbps"], "Gbps to add,", round(s["max_link_risk_gbps"], 1), "Gbps worst overload")'
```

```text
2 overloaded links, 800 Gbps to add, 314.3 Gbps worst overload
```

### Database

The same schema runs on SQLite (local and live) and PostgreSQL (Docker Compose). [Storage design](docs/architecture.md#storage-and-deployment)

| Table | Holds |
| --- | --- |
| `topology_versions` | Immutable network versions, identified by a hash of their content |
| `scenarios` | Editable branches: a base network version plus the edits made to it |
| `planning_jobs` | Queued simulations, their frozen inputs, progress, worker lease and status |
| `run_cache` | Each computed result, stored once per unique set of inputs |
| `runs` | Each branch's saved runs, pointing at their cached result |
| `audit_log` | Every committed action on a branch |

### Technology stack

| Layer | Technologies |
| --- | --- |
| Planning engine | Python 3.12: custom shortest-path routing (Dijkstra), equal-cost traffic splitting, failure expansion, capacity sizing |
| Backend | FastAPI, Pydantic, Uvicorn; a background worker with database leases |
| Data and analytics | statsmodels (Holt and Holt-Winters), scikit-learn (gradient boosting), DuckDB and SQL for busy-hour aggregation, SNMP-style counter cleaning |
| Databases | SQLite (WAL mode) and PostgreSQL 17 through psycopg 3 |
| Frontend | React 19, TypeScript, TanStack Query, D3 (map projection), Vite |
| Testing and quality | pytest with property-based tests (Hypothesis), more than 90 tests, ruff, mypy, Chromium browser checks |
| Delivery | Docker and Docker Compose, GitHub Actions CI (tests, PostgreSQL, Compose, browser), GitHub Pages for the Decision Lab, Render for the live planner |

Code map and developer commands: [For developers](#for-developers) · Full design: [Application architecture](docs/architecture.md) · [Routing and sizing](docs/routing-and-sizing.md)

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
