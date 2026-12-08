# Release verification

The release checks the same planning decision through the API, browser, and saved topology snapshot. The three passes started from separate clean extractions of the frozen source archive, with independent database state for each. All three rebuilt the same frontend and matched the stable API, browser, parser, forecast, and TCP results.

| Pass | Database | Python tests | Engine coverage | 1,000-site fresh sweep | 1,000-site reused sweep |
| --- | --- | --- | --- | ---: | ---: |
| 1 | SQLite | 80 passed, 3 PostgreSQL-only skipped | 95.50% | 41.656 s | 7.266 s |
| 2 | PostgreSQL 16.2 | 83 passed | 95.50% | 35.367 s | 6.220 s |
| 3 | SQLite | 80 passed, 3 PostgreSQL-only skipped | 95.50% | 31.524 s | 5.816 s |

The earlier reviewed source archive passed 42 tests with 96.56% engine coverage, rebuilt the prior frontend, and passed its browser flow and SQLite process-recreation check. That check establishes the starting point and sits outside the three passes above.

A concurrent Chromium attempt stopped, and a later install reported that the temporary volume was full. The third completed pass used another clean extraction on the workspace volume with the same implementation fingerprint.

The implementation fingerprint is `583be8877af57a47329e0e4906faf43a661f3009805953c2203523f1b120cde5` across 99 source, configuration, and fixture files. The [machine-readable receipt](release-verification.json) compares the results. It excludes generated run IDs from stable-result comparisons and records measured durations separately.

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
| Independent byte counts | A fresh loopback TCP run matches the packaged bytes. Held-out median error moves from 204.181% under uniform splitting to 5.995% with the calibrated policy. Explicit failover delivers 1,405,865 bytes on the survivor and has 0% error in the cut fixture. |
| Persistence | The queued job survives an API process restart. The external worker completes it, then the original result is read back unchanged after restarting both processes. |
| Browser | Chromium checks the editor, historical run, comparisons, structured demand, exports, forecast and telemetry views, calibration, archive evidence, launch episode route-aware operations card, and scale view. The 390 px layout passes navigation and viewport-width checks. |

The [operations screenshot](screenshots/operations.png) shows the routed and off-path probes for the same incident window.

## Reproduce the checks

```bash
uv sync --locked --extra analytics
npm --prefix web ci
make lint test typecheck
uv run --locked python scripts/verification_stack.py --database sqlite --output /tmp/backbone-verification
uv run --locked python scripts/verification_evidence.py --benchmark
```

For the PostgreSQL stack, start a disposable test database, set `BACKBONE_TEST_POSTGRES_URL`, and use `--database postgresql` with the same script. The environment variable also enables the isolated PostgreSQL pytest cases. For browser coverage add `--browser-python /path/to/python-with-playwright` and optionally `--browser /path/to/chromium`. To re-run browser tests against an already-running instance, use `python scripts/verification_browser.py --expanded`.

Each full timing measurement uses four workers, 12 active origin–destination pairs, one demand timestamp for all 2,681 physical-circuit and shared-fiber failure cases, and a separate 12-snapshot cache comparison. Timings vary across runs. The harness checks the workload shape and matching routing summaries for each timing, then compares stable API, browser, and byte-count results across all three passes.

## Container evidence

Docker Compose CLI 2.26.1 accepted the manifest and resolved the `db`, `planner`, and `worker` services. The native environment denied the Unix socket needed by the Docker daemon. The disposable VM could not fetch the runtime layers and exited with code 137. A real Compose image build and stack start remain unverified. The workflow includes container acceptance and a disposable PostgreSQL service for a Docker-enabled runner. An external CI run remains pending.

The process-recreation checks above ran native FastAPI and a separate worker against actual SQLite and PostgreSQL 16.2 databases. They verified durable queued and completed state independently of Compose.
