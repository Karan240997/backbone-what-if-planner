# Release verification

[Latest main-branch CI](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml?query=branch%3Amain) runs the current code. The archived results below belong to their named revisions. The next two commits after the reference application run changed the documentation and portable Decision Lab. Subsequent releases changed application behavior.

## Duplex circuit release, December 8, 2026

Three independent runs started with empty databases and exercised the FastAPI server, separate planning worker and Chromium. Each run submitted a job, restarted the server before starting its worker, then reloaded the completed result after both processes restarted. The 24 stable HTTP results and the browser results agreed in all three passes. [Machine-readable results](verification/duplex-circuit-release.json) · [Docker Compose CI](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml)

| Run | Python suite | Routing-engine coverage |
| --- | --- | ---: |
| PostgreSQL | 94 passed | 95.50% |
| SQLite, first run | 91 passed, 3 PostgreSQL-only skipped | 95.50% |
| SQLite, second run | 91 passed, 3 PostgreSQL-only skipped | 95.50% |

The browser checked the full-duplex edit and CSV, PAC-1 service request, historical runs, archive replay, telemetry, and desktop and mobile navigation. Separately, a database created with the previous public version reloaded both a synchronous run and a queued run. Both retained their original fields and reproduced the December 2029 outage at 674.2922 Gbps. The standalone Decision Lab also ran at 390 px and 1,440 px across all four operating conditions, both circuit sizes and three representative months per condition.

## Reference application run

The [reference source](https://github.com/Karan240997/backbone-what-if-planner/commit/a1681ded98e2a4c16256172c6214e4ee1c53afde), [container-readiness fix](https://github.com/Karan240997/backbone-what-if-planner/commit/dcf4f01c80602b4774a9d14259048f3363aee233) and [initial application import](https://github.com/Karan240997/backbone-what-if-planner/commit/23968119e2ee53b8f5205dbb23d892a68bb66eba) identify the corresponding revisions in the published history. The recorded archive hashes and workflow run IDs identify the original test inputs and executions.

For the reference application run, three clean runs agreed on all 24 checked HTTP results, browser workflows and TCP replay. PostgreSQL passed 86 tests. Each SQLite run passed 83 and skipped the three PostgreSQL-specific tests. Hosted CI also built the Compose stack and verified that a queued job survived service recreation. [Three-run measurements](verification/reference-application.json) · [Latest CI](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml)

## Earlier container-readiness release

This record covers the container-readiness fix and its measured planning results. [Current main-branch checks](https://github.com/Karan240997/backbone-what-if-planner/actions/workflows/ci.yml?query=branch%3Amain) report the status of subsequent changes.

The three passes used separate clean extractions of that candidate and independent database state. They rebuilt the same frontend and matched stable API, Chromium, request parser, forecast, and TCP results. The SQLite runs skip the PostgreSQL-specific tests. The native PostgreSQL run exercises them against a real database.

| Pass | Database | Python tests | Engine coverage | 1,000-site fresh sweep | 1,000-site reused sweep |
| --- | --- | --- | --- | ---: | ---: |
| 1 | SQLite | 81 passed, 3 PostgreSQL-only skipped | 95.50% | 38.692 s | 9.242 s |
| 2 | PostgreSQL 16.2 | 84 passed | 95.50% | 30.769 s | 7.402 s |
| 3 | SQLite | 81 passed, 3 PostgreSQL-only skipped | 95.50% | 28.801 s | 6.858 s |

The earlier reviewed archive passed 42 tests, rebuilt the prior frontend, and passed its SQLite recreation check. The previous release had three native passes before the hosted startup race was identified. The table above reports the three new passes after the fix.

The implementation fingerprint is `b97c10fe1e7cdffe464aec663281ca8ebb5fe37c1c43c42e89ae3fe762c4ed6e` across 100 source, configuration, and fixture files. The [machine-readable receipt](release-verification.json) records the exact retested archive, hosted runs, normalized engineering results, and measured durations.

## Decision trace

| Input or boundary | Check and observed result |
| --- | --- |
| Topology | 12 sites and 48 directed links appear in the planning workspace. The scale fixture has 1,000 sites and 4,012 directions. |
| January Pacific cut | Seattle–Tokyo is unavailable in both directions. San Jose→Seoul carries 324.0 Gbps with either capacity setting. |
| End of the planning horizon | Under the cut, San Jose→Seoul carries 674.2922 Gbps. At a 90% limit, it requires 749.2136 Gbps. |
| Capacity branch | A 400→800 Gbps edit changes peak utilization from 168.5731% to 84.2865%. The immutable baseline stays at 400 Gbps. |
| Runway | San Jose→Seoul first crosses the original limit in July 2027. Subtracting the 12-month planning lead time gives July 2026 as the order-by month. |
| Routing cost branch | Changing cost from 34 to 22 sends normal-path San Jose→Seoul load from 364.2010 to 674.2922 Gbps at the final month. Installed capacity stays at 400 Gbps. |
| Reachability | Seattle site loss strands 273.0 Gbps in the starting month. Increasing the surviving circuit capacity leaves that number unchanged. |
| Structured request | The added 400 Gbps Seattle→Tokyo request worsens planning exposure on four links. Additional stranded demand is 0 Gbps. |
| Temporary launch | The 48-hour software-update test uses a 4× multiplier and adds 325.5 Gbps at peak. The browser opens its distinct launch snapshot. |
| Fitted sizing | At 12 months with the same Pacific cut, the fitted P50 requires 487.945 Gbps on San Jose→Seoul and the fitted marginal-P90 stress case requires 519.385 Gbps. |
| Matched assumptions | A custom service-growth override appears on both sides of the comparison. Identical topology and inputs give an empty diff. |
| Request preview | The parser reproduces 24 of 24 proposals and 28 of 28 clarification cases. Looking at a proposal leaves the scenario audit history unchanged. |
| Route-aware monitoring | The PAC-2 incident peaks at 99.25% and associates only the two overlapping routed probes. The independent Tokyo→Singapore latency spike is excluded. |
| Quarterly handoff | CSV totals per quarter match the saved run’s recommendations. Print media shows the quarterly plan, and Chromium produces a PDF. |
| Archive reference | The browser displays 132 of 132 reconstructed Abilene routes from a 2,016-interval archive. The reference comes from published origin–destination loads and routing data. |
| Modeled archive cut | Disabling both Chicago–Indianapolis directions changes 40 of 132 routes on the archival demand snapshot. Stranded demand is 0 Gbps. |
| Independent byte counts | A fresh loopback TCP run matches the packaged bytes. Held-out median error moves from 204.181% under uniform splitting to 5.995% with the calibrated policy. Explicit failover delivers 1,405,865 bytes on the survivor and has 0% error in the cut fixture. |
| Persistence | The queued job survives an API process restart. The external worker completes it, then the original result is read back unchanged after restarting both processes. |
| Browser | Chromium checks the editor, historical run, comparisons, structured demand, exports, forecast and telemetry views, calibration, archive evidence, the launch episode, the route-aware operations card, and the scale view. The 390 px layout passes navigation and viewport-width checks. |

The [operations screenshot](screenshots/operations.png) shows the routed and off-path probes for the same incident window.

## Reproduce the checks

```bash
uv sync --locked --extra analytics
npm --prefix web ci
make lint test typecheck
uv run --locked python scripts/verification_stack.py --database sqlite --output verification-local
uv run --locked python scripts/verification_evidence.py --benchmark
```

For the PostgreSQL stack, start a disposable test database, set `BACKBONE_TEST_POSTGRES_URL`, and use `--database postgresql` with the same script. The environment variable also enables the isolated PostgreSQL pytest cases. For browser coverage add `--browser-python /path/to/python-with-playwright` and optionally `--browser /path/to/chromium`. To re-run browser tests against an already-running instance, use `python scripts/verification_browser.py --expanded`.

Each full timing measurement uses four workers, 12 active origin–destination pairs, one demand timestamp for all 2,681 physical-circuit and shared-fiber failure cases, and a separate 12-snapshot cache comparison. Timings vary across runs. The harness checks the workload shape and matching routing summaries for each timing, then compares stable API, browser, and byte-count results across all three passes.

## Hosted Docker verification

The first hosted run built the container image, made PostgreSQL healthy, and started the planner container. Its first readiness probe received a connection reset before the API was healthy. The readiness loop now retries transient socket errors, the CI workflow waits for container health at every startup and recreation, and a regression test injects the original connection reset. The archived workflow run ID is `47992041885`.

The second hosted run passed 84 tests and the packaged TCP replay, built the image, ran the planner and PostgreSQL under Compose, and verified queue persistence through application recreation, completion by the separate worker, and saved-run recovery after restarting both processes. It also passed the planning workflow through Compose, matching all 24 stable native API results. The hosted run finished in 124 seconds. The archived workflow run ID is `47992430644`.
