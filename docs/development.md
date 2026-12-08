# Source tree and development

The application has three execution entry points. The React client sends HTTP requests to FastAPI. A planning worker executes jobs saved in the database. The Python CLI sends the starting demand snapshot through the routing engine and lists its busiest links. The API and worker also project demand across months and turn those loads into capacity orders.

## Repository map

```mermaid
flowchart TD
    Root["backbone-what-if-planner"] --> Web["web/src · React application"]
    Root --> API["api · HTTP, storage and jobs"]
    Root --> Model["planner · modeling packages"]
    Root --> Inputs["gen and scenarios · case inputs"]
    Root --> Verify["tests, bench and scripts · verification"]
    Model --> Core["engine · routes, failures and sizing"]
    Model --> Data["data · inputs and counter replay"]
    Model --> Forecast["forecast · demand estimates"]
    Model --> Monitoring["monitor · telemetry and incidents"]
```

| To trace or change | Start here | Follow the result here |
| --- | --- | --- |
| Workspace state, map and saved run selection | [React application](../web/src/App.tsx) and [map](../web/src/NetworkMap.tsx) | [HTTP client](../web/src/api.ts), [browser acceptance checks](../scripts/verification_browser.py) |
| A topology branch, edit or comparison | [FastAPI routes](../api/main.py), [scenario assembly](../api/planning.py) | [API integration tests](../tests/test_api.py) |
| Background execution, retries or concurrent writes | [Job claims and leases](../api/jobs.py), [database transactions](../api/store.py) | [Worker tests](../tests/test_jobs.py), [PostgreSQL tests](../tests/test_postgres.py) |
| Growth rates, regional assumptions, launch timing or a failure catalogue | [Demo policy](../scenarios/demo.yaml), [traffic generator](../gen/demo.py), [demand growth](../planner/growth.py) | [Growth and launch tests](../tests/test_growth_scenarios.py) |
| Equal-cost routes and correlated failures | [Routing](../planner/engine/routing.py), [failure expansion](../planner/engine/failures.py) | [Reference and property tests](../tests/test_engine.py) |
| A capacity increment, first breach or order date | [Capacity sizing](../planner/engine/sizing.py), [snapshot validation](../planner/engine/validation.py) | [Output columns and worked example](routing-and-sizing.md) |
| A parsed service request | [Schema and calendar logic](../api/request_parser.py), [published request corpus](../scenarios/request_parser_cases.json) | [Intake tests](../tests/test_request_parser.py), [exact-match scorer](../scripts/score_requests.py) |
| An archival replay or a measurement mismatch | [Replay code](../planner/data/evidence.py), [TCP experiment](../bench/tcp_replay.py) | [Evidence tests](../tests/test_evidence.py), [public data methods](public-replay.md) |
| Forecasting, telemetry and alert grouping | [Forecast package](../planner/forecast/), [operational replay](../planner/monitor/operations.py) | [Forecast tests](../tests/test_long_forecast.py), [route and time correlation tests](../tests/test_operations.py) |

## Local development

Run these commands at the repository root. With Python 3.12 and uv, the tracked production frontend can be served immediately. SQLite persists local work in `.state/planner.sqlite3` by default. The app starts an embedded worker for submitted jobs.

```bash
uv run --locked --no-dev --extra analytics uvicorn api.main:app --host 127.0.0.1 --port 8000
```

For frontend development, install the locked dependencies with Node.js 24 and uv. Run the API above in one terminal and Vite in another. Vite proxies application requests to the API according to its [development configuration](../web/vite.config.ts).

```bash
make install
npm --prefix web run dev
```

Run `make web-build` to regenerate the assets served by FastAPI. For a separate database and worker process, start the [Compose stack](../docker-compose.yml). The API, browser and worker boundaries are described in [System architecture](architecture.md).

## Exercise a change

1. **Run the engine in isolation.** Use `uv run --locked python -m planner --failure-set trans-pacific-single` for the configured Seattle–Tokyo cable cut. Inspect the CLI options with `--help`.
2. **Check interfaces.** `make lint test typecheck` runs formatting, pytest with engine coverage, mypy and the production frontend build. Install optional analytics with `uv sync --locked --extra analytics` first to exercise those paths. Set `BACKBONE_TEST_POSTGRES_URL` to a disposable test database to run the PostgreSQL suite.
3. **Check the server boundary.** On a local test instance, `python scripts/verification_api.py --database sqlite --jobs` sends requests over HTTP, creates verification scenarios and reads back their results. For Compose, use `--database postgresql`. The [CI workflow](../.github/workflows/ci.yml) also recreates services while a job is pending.
4. **Check the operator's view.** Open a saved run after editing its branch. Inspect the old link capacity and compare runs with the same growth and failure settings. [Operator workflow](using-the-planner.md)

## Regenerate the capacity figure

Run this from the repository root. Matplotlib is a build-time dependency of the figure only.

```bash
uv run --locked --with matplotlib==3.10.8 python -m scripts.plot_capacity
```

The [figure generator](../scripts/plot_capacity.py) obtains normal and post-cut loads for the same 36 months. It takes the installed capacity, procurement increment and utilization limit from the planning result and policy. The dashed lines show the 90% failure budgets before and after adding capacity. The normal-load curve shows where the same demand routes when the cable is available. The normal-operation limit is 70%. The order date in the README comes from the first breach and the assumed lead time.

## If a result looks unexpected

| Symptom | Inspect |
| --- | --- |
| A job stays queued | Check `GET /api/jobs/{job_id}` and the queue gauges at `/metrics`. In Compose, inspect `docker compose logs worker`; the API and worker must point at the same database. |
| An old comparison appears to show the wrong topology | Open `GET /api/runs/{run_id}/topology` for the saved version. Check the growth, start month, horizon, overrides and failure sets on both runs. |
| A direction has zero load during a failure | Inspect its active status and the affected pairs. A disabled direction cannot carry traffic; a reachable path may exist elsewhere. |
| The order date is before the first forecast month | Read the first policy breach and the lead time for that link type. The result flags an order that would already have needed to be placed at the beginning of the study. |

## Reproduce the dense benchmark

```bash
uv run --locked python -m bench.run --sizes 250 --pairs 2000 --workers 4 --snapshots 12 --output /tmp/dense-250.json
```

The benchmark fixes the graph and demand seed, checks conservation, and compares the two algorithms' output for each named failure. The sweep has one traffic snapshot. A separate cache test changes demand volume across twelve snapshots. Runtime varies with machine and contention. [Recorded workload](../bench/dense-250.json)

## Define another outage

Add a named entry under `failure_sets` in [the scenario file](../scenarios/demo.yaml), then restart the local application so it reloads the catalogue. Use existing physical circuit IDs from the generator. For example, this single event takes the Pacific and Atlantic circuits below out together:

```yaml
- name: pacific-atlantic-maintenance
  label: Pacific and Atlantic maintenance
  kind: explicit
  fail:
    physical_links: [PAC-SEA-NRT, ATL-IAD-LHR]
```

Select the new label under the failure assumptions for a new run, or use `python -m planner --failure-set pacific-atlantic-maintenance`. Old saved runs retain their original inputs and results.

## Walkthrough recording

The [published MP4](https://karan240997.github.io/backbone-what-if-planner/Backbone_Planner_Demo.mp4) records the earlier directional report. The current interactive lab and full app include the duplex circuit view. The screenshot renderer in [verification_video.py](../scripts/verification_video.py) creates captioned frames and a silent video; the archived MP4 also has a narration track.
