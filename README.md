# Backbone What-If Planner

**[Try the Decision Lab in your browser](https://karan240997.github.io/backbone-what-if-planner/)** · [Follow the Pacific cable cut in three pictures](docs/design.md) · [Run the full application](#run-the-application)

## At a glance

If an undersea cable breaks, which surviving connection needs an upgrade, how large should it be, and when should the team order it? In the Pacific study, the Seattle–Tokyo cut calls for one 400 Gbps full-duplex addition on San Jose–Seoul. **At the January 2027 study start, the plan is already six months late.** The first projected breach is July 2027 and the assumed installation lead time is one year.

- **Data.** The Pacific case starts from 12 sites, 24 circuits and 21 directed traffic totals listed in the project. A separate historical replay downloads one week of Internet2 Abilene traffic and routing files from the University of Texas archive. [Input files, example rows and limits](docs/data-sources.md)
- **Stack.** Python, FastAPI, React, TypeScript, PostgreSQL or SQLite, Docker Compose and GitHub Actions.
- **Author.** Sai Karan Kondapalli · [GitHub profile](https://github.com/Karan240997) · [Email](mailto:saikaran.k97@gmail.com)

**Two ways to look.** The [Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) opens in any browser and replays saved snapshots: change the outage, month and installed capacity. The full planner in the screenshots below runs on your own computer. It runs new simulations, edits the network, prepares quarterly circuit orders and evaluates service requests. [Setup takes about five minutes](#run-the-application). [See the decision in three pictures](docs/design.md)

## Worked example — a Pacific cable cut

Suppose the Seattle → Tokyo cable is unavailable during the expected-growth study. In December 2029, the surviving San Jose → Seoul direction carries **364.2 Gbps of normal traffic plus 310.1 Gbps shifted by the cut**. The combined **674.3 Gbps** is the traffic that would try to use a 400 Gbps connection. Gbps means gigabits per second. A modeled value above 100% signals that the connection is too small for the offered traffic.

![Monthly modeled load on San Jose to Seoul from January 2027 to December 2029. The cable-cut curve first exceeds the 360 Gbps budget in July 2027 and ends at 674.3 Gbps, below the proposed 720 Gbps budget.](docs/figures/pacific-capacity.png)

| Decision | Calculation from the simulation |
| --- | --- |
| How much capacity is required? | The failure limit is 90%. The end-of-horizon load requires **674.2922 ÷ 0.90 = 749.2 Gbps** of installed capacity. |
| What would the change accomplish? | The forward direction drives one full-duplex increment, bringing installed capacity to **800 Gbps each way**. The reverse direction offers 241.4 Gbps under the same cut. Demand on that route is still 674.3 Gbps. Utilization falls from **168.6% to 84.3%**, leaving 45.7 Gbps to the policy limit. |
| When is the order due? | The first breach occurs in **July 2027**. The assumed 12-month subsea lead time gives an order date of **July 2026**, six months before the study begins. |
| What remains elsewhere? | In the full default failure sweep, two other directions still require 500 Gbps combined after the edit. The quarterly report pairs directions by physical circuit and lists inventory that needs manual review. |

The dashed lines show the 90% failure budgets. Under normal routing, the same direction first crosses its separate 70% budget of 280 Gbps in December 2028. Each point comes from the application's monthly snapshots. [Check both directions against the API](docs/routing-and-sizing.md#reproduce-the-pacific-cable-cut) · [Reproduce the figure](docs/development.md#regenerate-the-capacity-figure) · [Recorded walkthrough of the earlier interface](https://karan240997.github.io/backbone-what-if-planner/Backbone_Planner_Demo.mp4)

## Run the application

The full planner shown in the screenshots runs on your own computer. It is not hosted online. The [Decision Lab](https://karan240997.github.io/backbone-what-if-planner/) is the only part that opens in a browser without setup. Choose one option below. Both open the same workspace at http://127.0.0.1:8000.

### Option A: Python only (quickest)

This option needs no Docker and no Node.js, because the built web app is already in the repository.

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/), the Python package manager. On macOS, run `brew install uv`. On any system with Python, `pip install uv` also works. uv downloads Python 3.12 if your computer doesn't have it.
2. Download the project. Either click **Code → Download ZIP** at the top of this page and unzip it, or run:
   ```bash
   git clone https://github.com/Karan240997/backbone-what-if-planner.git
   cd backbone-what-if-planner
   ```
3. In a terminal opened in the project folder, start the planner. The first start installs the pinned Python packages, which takes a minute or two.
   ```bash
   uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
   ```
4. When the terminal shows `Uvicorn running on http://127.0.0.1:8000`, open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.
5. To stop, press **Ctrl+C** in the terminal. Saved runs stay in `.state/planner.sqlite3` in the project folder.

### Option B: Docker (separate database and worker)

This option runs PostgreSQL, an independent planning worker and the FastAPI service that serves the React app, as in production.

1. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and start it. Wait until it reports that Docker is running.
2. Download the project as in Option A, step 2.
3. In a terminal opened in the project folder, run the command below. The first build takes several minutes.
   ```bash
   docker compose up --build --detach --wait
   ```
4. Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The API reference is at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).
5. To stop, run `docker compose down`. The database volume keeps your saved runs for next time.

### First five minutes

1. Open **Scenario examples** and select **Load cable outage →**. Then select **Run simulation**.
2. Under **Capacity results → Upgrade plan**, find `PAC-SJC-ICN-F`, the San Jose → Seoul direction. Its order date is July 2026.
3. Open **Scenario examples** again and select **Test capacity 400 → 800 Gbps**. Run it, then open **Capacity results → Baseline diff**. The peak falls from 168.6% to 84.3%.

The [operator walkthrough](docs/using-the-planner.md) continues with service requests, the quarterly order report and telemetry.

### If something goes wrong

| What you see | What to do |
| --- | --- |
| `uv: command not found` | Close the terminal, open a new one and try again. If it persists, reinstall uv. |
| `address already in use` on port 8000 | Another program is using the port. Stop it, or start with `--port 8001` and open http://127.0.0.1:8001. Docker always uses port 8000. |
| `Cannot connect to the Docker daemon` | Start Docker Desktop and wait until it reports that it is running. |
| The browser shows an empty page | Wait until the terminal reports that the server is running, or until `docker compose` reports the services as healthy, then reload. |

To work on the code itself, see [local development](docs/development.md#local-development). For an offline copy of the browser lab, save [the Pacific decision lab](docs/Backbone_Decision_Lab.html) with **Download raw file** and open it in a browser.

![The full planner running locally: network map, failure controls and directional upgrade results](docs/screenshots/baseline.png)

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

1. **Define the study.** Choose a growth case, time horizon and failure sets. The bundled three-region topology has 12 sites and 24 physical circuits represented as 48 directed links. Its default study evaluates normal operation and 33 distinct outages. The 39 named scenarios include six duplicates: on each intercontinental cable, the one-circuit fiber-group failure disables exactly the same links as the individual circuit failure. [Circuits and starting traffic](gen/demo.py) · [Growth, failures and limits](scenarios/demo.yaml)
2. **Route demand.** For each case the engine removes affected links, applies traffic-class constraints and allocates demand to eligible next hops. A surviving direction can be overloaded even when every destination remains reachable. [Routing example and split diagram](docs/routing-and-sizing.md)
3. **Inspect the decision.** The first month over the limit, together with the delivery lead time, sets the order deadline. The largest capacity requirement across the horizon sets the upgrade size. The results show which failure, service and direction drove the recommendation. [Case snapshot and quarterly report](docs/using-the-planner.md)
4. **Change one assumption.** Edit a branch, rerun with matching growth and failure inputs, then open the comparison. Keeping the original run lets an operator inspect the previous routing and the effect of the edit. [Job and snapshot lifecycle](docs/architecture.md)

Use the [source tree and development guide](docs/development.md) to find the modules and tests behind each step.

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
- **Runtime.** The recorded 1,000-site benchmark sweeps 2,681 failures for 12 active origin–destination pairs at one timestamp. Reusing unaffected routes reduced that sweep from **25.817 s to 5.679 s** on an AMD EPYC 9V74 host with four workers. [Sparse workload](bench/results.json)
- **Traffic density.** With 250 sites and 2,000 active directed pairs, a separate four-worker run on an Intel Xeon Platinum 8573C swept 681 named outages in **41.466 s** with fresh plans and **11.706 s** with reuse. Both implementations produced identical per-case summaries. [Dense workload](bench/dense-250.json)
- **Repeatability.** The release record includes browser and API comparisons, independent PostgreSQL checks and recovery of a queued job across container recreation. [Verification record](docs/release-verification.md) · [Model assumptions](docs/model-card.md)

## How I built this

I designed the planning workflow and defined how to validate its results. For the Pacific cable cut, I wanted the planner to answer three questions. Where does the traffic go? How much capacity does the surviving circuit need in each direction? When would the team need to order it?

I used OpenAI Codex to implement the design, iterate on the app, run the tests and revise the documentation. One of my validation criteria was that increasing capacity alone should lower utilization while leaving the routed traffic unchanged. The first public import brought in work from an existing workspace.

Three choices explain the implementation. In the routing engine, reverse Dijkstra finds the eligible next hops to a destination, and the traffic split happens at each hop. In capacity planning, the worst month determines the size while the first breach and delivery time determine the order date. In the worker, a lease token prevents a restarted worker from publishing over a newer attempt. The regression checks exercise fractional-cost ties, the Pacific cut and recovery after process recreation. [Routing](planner/engine/routing.py) · [Sizing](planner/engine/sizing.py) · [Worker](api/jobs.py) · [CI](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml)

The request form uses a small rule-based parser. It shows the interpreted endpoints, rate and month before an operator authorizes a run. The routing study covers steady-state internal forwarding. Internet-edge exit policy, device convergence, queueing and packet loss require other inputs and models.
