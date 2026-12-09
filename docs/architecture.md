# Application architecture

A capacity run answers a question about a specific network snapshot. A scenario is an editable branch. A job tracks the work of evaluating one snapshot, and a run ID identifies its saved result. Editing a branch after submission can change the next run, while the earlier run still describes the topology and demand captured at submission.

```mermaid
flowchart TD
    UI["React workspace"] -->|"Submit, poll, read"| API["FastAPI"]
    API <-->|"Branches, jobs and saved runs"| DB[("Planning database")]
    Worker["Planning worker"] <-->|"Claim, renew and publish"| DB
    Worker -->|"Cache miss"| Engine["Routing and sizing engine"]
    API -->|"Synchronous calculation"| Engine
```

The API serves the built frontend and exposes the HTTP routes. Both execution paths call the same planning function, which applies demand growth, simulates the requested routing failures and sizes links over the selected months. [API entry point](../api/main.py) · [calculate_run](../api/planning.py) · [Routing and sizing](routing-and-sizing.md)

## From a branch edit to a saved run

1. **Edit a branch.** The workspace can create a branch with `POST /api/scenarios`. An edit such as increasing the forward San Jose–Seoul circuit to 800 Gbps goes to `PATCH /api/scenarios/{scenario_id}/edits`. The API locks the branch for writing, merges the patch into its existing edits and validates the resulting topology. The edit and its audit event commit together. [patch_scenario](../api/main.py)
2. **Capture the calculation.** With background jobs enabled, the Run action calls `POST /api/scenarios/{scenario_id}/jobs`. The API applies the saved edits to their base topology. The input fingerprint covers the topology version, demand snapshot identifier, planning options, policy, configuration, engine and forecast versions, and fitted forecast metadata where applicable. One transaction saves the immutable topology and the job payload containing its demand rows, configuration, normalized options and provenance. HTTP 202 includes the job ID. A repeat submission for the same scenario and fingerprint returns the existing job, reopening it if it previously failed. [runScenario](../web/src/App.tsx) · [queue_run](../api/main.py) · [provenance_for](../api/planning.py) · [enqueue](../api/jobs.py)
3. **Resolve the result.** A worker claims the job, then looks up `run_cache` by input fingerprint. A hit can serve multiple scenarios with identical inputs. On a miss, the worker rebuilds the topology and demand from the submission, checks the fingerprint and computes outside the claim transaction. Progress is recorded after each simulated month. Publication sets progress to 1. [process_one](../api/jobs.py)
4. **Publish atomically.** The worker checks that it still owns an unexpired lease, then records success, saves the result and links the job to its run ID in one transaction. A unique key on `runs(scenario_id, input_hash)` ensures concurrent completions resolve to the same run for that scenario. The first insertion adds the run audit event. [Store.save_run](../api/store.py)
5. **Read the snapshot.** The browser remembers the pending job ID in the tab's `sessionStorage` and polls `GET /api/jobs/{job_id}`. After success it fetches `GET /api/runs/{run_id}`. The workspace reads the map from `GET /api/runs/{run_id}/topology` so its installed capacities match the saved result. A same-tab reload can resume polling. Once complete, the run ID in the workspace URL can be shared. [useRunJob](../web/src/RunJob.tsx) · [HTTP client](../web/src/api.ts) · [Using the planner](using-the-planner.md)

## Worker ownership and recovery

```mermaid
stateDiagram-v2
    [*] --> queued: First submission
    queued --> running: Claim with new token
    running --> running: Reclaim expired lease
    running --> succeeded: Owner check and result commit
    running --> failed: Error or final lease expiry
    failed --> queued: Resubmit identical inputs
```

Each claim increments the attempt count and assigns a fresh owner token with a 60-second lease measured on the database clock. A heartbeat renews it every 20 seconds, independently of monthly progress. If the worker dies, the next worker to scan the queue can reclaim the expired job. On the third expired attempt, that scan marks it failed. A calculation error records failure immediately if the worker still owns the job. Resubmission resets a failed job's attempt budget. [claim](../api/jobs.py) · [_heartbeat](../api/jobs.py)

A paused worker can resume after another worker has taken over. Its progress and publication updates must match the row's owner token, running state and unexpired lease. When this check fails, the old worker abandons the attempt. A simulation may therefore execute more than once during recovery, while readers see one committed run for the scenario and fingerprint. The regression suite kills a worker process, advances the stored expiry and starts a replacement. It also forces a failure during publication to check that the run, cache insertion and audit event roll back together. [Job recovery tests](../tests/test_jobs.py) · [Storage decision](adr/002-demo-storage.md)

## Storage and deployment

| Concern | Local launch | Docker Compose | Live planner (Render) |
| --- | --- | --- | --- |
| Process layout | `uvicorn api.main:app` (or `make demo`) starts the API and an embedded worker thread by default. | The `planner` and `worker` services use the same image. The worker runs `python -m api.jobs` and the API sets `BACKBONE_EMBEDDED_WORKER=0`. | One container built from the repository's `Dockerfile` runs the API with its embedded worker thread. Each deploy builds the current `main` branch. |
| Durable database | SQLite defaults to `.state/planner.sqlite3`. Set `BACKBONE_DB_PATH` to select another file. | `BACKBONE_DATABASE_URL` selects PostgreSQL. The default `db` service stores its data in the `planner-postgres` named volume. | SQLite at `/state/planner.sqlite3` inside the container. The free plan has no persistent disk, so saved runs reset when the service restarts or sleeps. |
| Concurrent access | WAL supports readers while a writer works. Write operations start with `BEGIN IMMEDIATE`. | Scenario edits take a row lock. Workers use `FOR UPDATE SKIP LOCKED` so available workers can claim different jobs. | As for the local launch, with one instance. |

`topology_versions` stores content-addressed graphs. `scenarios` references a base version and holds editable patches. `planning_jobs` stores submissions, lease ownership and completion status. `run_cache` stores the computed JSON once per input fingerprint, `runs` gives each scenario a stable reference to that content, and `audit_log` records the scenario's committed actions. [Store.connect](../api/store.py) · [Compose services](../docker-compose.yml) · [PostgreSQL lifecycle tests](../tests/test_postgres.py)

## Synchronous routes and replay

- The workspace creates or reuses its baseline with `POST /api/scenarios/baseline/runs` at startup. A JSON body of `{}` uses configured defaults. A body of `{"failure_sets":[]}` evaluates normal operation alone. This endpoint and the equivalent POST on another scenario can compute and persist a run synchronously. [persist_run](../api/main.py)
- The deprecated `GET /api/baseline/run` remains available to existing clients. It can persist a run on a cache miss and create the scenario's run reference or audit event when missing. Legacy normal-only queries use `failure_sets=none`. Retrieve an already saved result by ID with `GET /api/runs/{run_id}`.
- `POST /api/requests/parse` reads the selected scenario and returns a proposed demand or a clarification. Confirming via `POST /api/requests` evaluates the original and augmented demand synchronously on the same topology. The response includes both run references so incremental risk can be traced to the request. [submit_request](../api/main.py) · [Request intake](request-intake.md)
- `GET /api/runs/{run_id}/failures/{failure_id}` recomputes a selected failure using the saved topology. For a queued run it checks the archived job inputs against the run fingerprint. For a synchronous run it checks the current inputs and, if needed, the [bundled historical Pacific configuration](../scenarios/archive/pacific-baseline-v1.yaml). It replays only an exact match. If neither source reproduces the fingerprint, the endpoint returns HTTP 409. The stored result remains readable by run ID. [run_failure](../api/main.py)
- `GET /api/health` reads the baseline row to check database connectivity. For a delayed simulation, inspect its job ID and the queue gauges at `/metrics`. A rising queued count alongside increasing `backbone_oldest_queued_job_age_seconds` indicates that accepted work is waiting to be claimed. The queue gauges read the database. The computed-run and cache-hit counters on the same endpoint count synchronous work in the serving API process. [Queue metrics](../api/jobs.py)
