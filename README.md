# Backbone What-If Planner

**Which circuit should a network team order, how large should it be, and by when?** This application answers that question for an editable three-region backbone. It lets a reviewer reproduce a decision in a few clicks and inspect the routing, demand, failure and lead-time assumptions behind it.

**[Watch the 102-second demo](docs/Backbone_Planner_Demo.mp4)** · [Three-pass verification](docs/release-verification.md) · [Docker and PostgreSQL checks](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml?query=branch%3Amain)

![Pacific network planning workspace](docs/screenshots/baseline.png)

## Start with the Pacific decision

Open **Scenario examples** in the app. Pick the cable-cut example, inspect San Jose → Seoul, then use a scenario branch to increase that direction from 400 to 800 Gbps. The expected-growth study covers January 2027 through December 2029, twelve sites and twenty-four physical circuits. Its default catalogue includes 39 physical-circuit and shared-fiber failure cases plus normal operation.

| Question | Result in the synthetic planning case |
| --- | --- |
| Where does the displaced traffic go? | In January 2027, 175 Gbps normal load plus 149 Gbps of shifted traffic equals 324 Gbps. In December 2029, the corresponding total is 674.3 Gbps. |
| What must be ordered? | At a 90% failure planning limit, the minimum installed capacity is 749.2 Gbps. The demo adds one 400 Gbps increment. Utilization falls from 168.6% to 84.3% on that direction. |
| When? | The first policy breach is July 2027. With a 12-month assumed subsea lead time, the order was due in July 2026, before the forecast starts. |
| What remains? | Across the other required failures, two directions still need 500 Gbps combined. Each row describes a direction. Converting this list into physical circuit purchase orders requires an operator's procurement catalogue. |

Follow a topology change from the map and saved inputs through link sizing and the quarterly order report. Open the [portable browser decision lab](docs/Backbone_Decision_Lab.html) or watch the [102-second narrated tour](docs/Backbone_Planner_Demo.mp4).

## Run the full app

The release includes compiled frontend assets. With Python 3.12 and [uv](https://docs.astral.sh/uv/), start it from the extracted project directory:

```bash
uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Open [the planner](http://127.0.0.1:8000) or its [interactive API reference](http://127.0.0.1:8000/docs). The local process uses SQLite and an embedded background worker. Omit `--extra analytics` for a lighter installation with the core planner and the built-in forecasting models.

For a shared database and independent worker, the project also includes Compose:

```bash
docker compose up --build
```

The three services are PostgreSQL, the FastAPI application with its compiled React client, and the worker. The local Compose settings bind the application to loopback and persist PostgreSQL in a named volume. The example credentials are for the local installation. See the [verification record](docs/release-verification.md) for the environment actually exercised.

## Four questions to investigate

| What the planner hears | What to do | What the result teaches |
| --- | --- | --- |
| “Can we launch a large software update during maintenance?” | Select the 48-hour launch and inspect either Pacific failure. | The demo adds 325.5 Gbps across the network. The surviving Pacific direction can be 61.2 Gbps over its planning budget during the event. The quarterly plan keeps temporary and persistent demand separate. |
| “How about changing the route instead of buying a circuit?” | On a fresh branch, lower the San Jose → Seoul metric from 34 to 22 and inspect the first normal month. | San Jose → Seoul rises from 175 to 324 Gbps. Seattle → Tokyo drops from 149 to zero. Maintaining routing cost while upgrading capacity produces a different outcome. |
| “Would more bandwidth fix a site outage?” | Select a Seoul site failure and inspect the unreachable pairs. | Some demand loses its endpoint. Additional capacity on a disabled direction cannot restore reachability. |
| “Do we have evidence that the simulator predicts actual routing?” | Open **Public data evidence**, compare archived paths, then inspect the receiver-counter experiment. | The Abilene routing matrix checks a real topology. An independent loopback measurement demonstrates how forwarding policy and flow imbalance affect predicted bytes. |

A plain-English request first produces an editable draft. Review the interpreted endpoints, service, units and month before running it. Ambiguous inputs return a clarification. The request workspace evaluates new service demand, identifies the first impacted month, and keeps pre-existing risks visible. The quarterly report supports CSV and browser printing to PDF.

## Evidence and trade-offs

- **Real historical input.** The public replay processes 2,016 five-minute Abilene traffic matrices. The engine independently reconstructs all 132 inter-router route vectors in the published matrix. A modeled Chicago–Indianapolis outage changes 40 routes. Washington → Atlanta rises from 0.392 to 1.498 Gbps and every OD remains reachable. The archive provides flow-derived demand. Both link-load reconstructions use that same demand. [Method and source files](docs/public-replay.md)
- **Independent local measurement.** An 80-flow held-out TCP batch passes through two real localhost relay paths. Counting payload bytes at the receivers reveals 6.00% median link error after accounting for the bulk class's policy, above the project's 5% goal. A cut exposes a separate mismatch between a strict pin and the relay's actual backup policy. [Experiment, assumptions and replication](docs/standards-and-evidence.md)
- **Forecast performance.** Damped Holt beat the seasonal baseline on 81 of 105 synthetic series at four weeks and 40 of 105 at twelve weeks. The second horizon misses the majority-win goal. The forecast explorer shows per-service results. Optional fitted P50 and P90 runs allocate synchronized monthly service/region estimates to OD pairs. The P90 stress assumes all groups are high together. It has no calibrated network-wide 90% coverage. [Forecast comparison](docs/forecast-backtest.md) · [Monthly fit](docs/long-horizon.md)
- **Scale.** On the recorded AMD EPYC server workload, evaluating 2,681 failures for a 1,000-site graph with 4,012 directed links, 12 OD pairs and four workers took 25.817 s with fresh routes and 5.679 s with unaffected routes reused. These are single-timestamp sweep measurements on that host. Additional runs vary with CPU load. [Workload and recorded timings](bench/results.json)
- **Triage.** The telemetry view joins time-aligned probes with engine-computed service paths. In the synthetic incident, only two latency spikes overlap the hot cable they actually traverse. A third spike on another route stays separate. Scheduled maintenance suppresses its covered alerts. [Route-aware incident exercise](docs/route-aware-operations.md)
- **Persistence.** Submitted jobs capture their topology, policy, demand and options. Leased claims, progress, atomic publication and retry fencing handle worker failure. Reopening a saved run preserves the original input fingerprint. [Storage decision and failure tests](docs/adr/002-demo-storage.md)

## Where the implementation lives

| Code | Responsibility |
| --- | --- |
| `web/src/` | React/TypeScript map, scenario editing, queue recovery, requests, reports and evidence |
| `api/` | FastAPI, SQLite and PostgreSQL storage, run snapshots, jobs, comparisons and source-linked memos |
| `planner/engine/` | Directed graph, reverse Dijkstra, hop-by-hop ECMP, policies, failed links and sites, capacity sizing |
| `scenarios/demo.yaml`, `gen/` | Failure catalogues, growth/launch policies and deterministic demo data |
| `planner/data/`, `planner/forecast/`, `planner/monitor/` | Counter cleaning, replay, forecast backtests and anomaly detection |
| `tests/`, `bench/`, `scripts/` | Reference comparisons, property tests, measurement harnesses and release verification |

```bash
make install
make lint test typecheck
uv run --locked python -m planner --failure-set trans-pacific-single
uv run --locked python -m bench.tcp_replay
uv run --locked python -m bench.forecast_win_rate
uv run --locked python -m bench.run --sizes 50 250 1000 --pairs 12 --workers 4
uv run --locked python -m scripts.build_briefing decision-lab.html
```

Use `make demo` when developing with Node.js 24 and rebuilding React. Verification instructions and measured results accompany the release. [Design note](docs/design.md) · [Model card](docs/model-card.md) · [Verification record](docs/release-verification.md) · [Request grammar and scored cases](docs/request-intake.md)

This is an AI-assisted portfolio project. Its Pacific topology and business inputs are synthetic. Protocol convergence, packet loss, production deployment controls and actual purchase commitments are outside the modeled decision. The public archive, TCP experiment and benchmarks each have their own stated measurement scope.
