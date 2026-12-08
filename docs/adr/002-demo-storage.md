# ADR 002 | Store planning inputs, jobs and results together

A planner submits a 36-month study for a proposed Pacific circuit upgrade. While the study runs, another planner edits the same scenario and the API restarts. The first planner still needs the result for the topology and assumptions they submitted.

## Decision

The Compose deployment runs PostgreSQL, the API and a separate worker. The API returns a job ID as soon as the database commits the submission. The browser can reconnect using that ID. The API and worker share the same versioned application image. A local installation can use a SQLite file and an embedded worker thread.

| Event | Database operation | Effect on the planner |
| --- | --- | --- |
| Submit | Store the immutable topology version, demand values, configuration, run options and version fingerprint. Enforce uniqueness on scenario ID and fingerprint. | Repeated submissions identify the same job. An edit that changes the inputs creates a different job. |
| Claim | In a short transaction, assign a unique ownership token and a 60-second lease measured on the database clock. PostgreSQL workers skip rows another worker has locked. SQLite serializes writers. | The worker releases the transaction before starting the simulation. Other planners can keep editing. |
| Calculate | Rebuild from the submitted inputs and verify the fingerprint. Renew the lease every 20 seconds and record progress as planning months finish. | The client can poll for progress. A completed run with the same fingerprint can supply a cached result. |
| Publish | Check the ownership token and lease, save the run, record its audit entry and mark the job complete in one transaction. | A completed job links to a readable result. A superseded worker cannot publish a second result. |

## Failure and recovery

An unclean worker exit leaves its job in the running state until the lease expires. A surviving worker reclaims it and recomputes from the saved inputs. The third expired attempt marks the job failed. A simulation or publication error also records a failure. Submitting the same inputs again resets a failed job for an explicit retry. A graceful worker shutdown finishes its current job before exiting.

This provides at-least-once computation and one committed run for each scenario and input fingerprint. Saving a run, cache entry and audit event in the same database transaction avoids coordinating a separate message broker with result storage. A worker consumes one job at a time. Additional PostgreSQL workers can claim different jobs concurrently.

## Operations and verification

- Inspect a job with `GET /api/jobs/{id}`. A succeeded job includes the saved run ID. Use the job ID to correlate worker error logs.
- Scrape `/metrics` for `backbone_planning_jobs{state="queued"}` and `backbone_oldest_queued_job_age_seconds`. A growing backlog with increasing wait time is a reason to check worker and database health.
- The queued run retains its demand and policy inputs for later failure drill-down. Recomputing a drill-down requires a compatible engine. A saved result remains directly readable by run ID.
- Run `uv run --locked pytest -q tests/test_jobs.py` to exercise competing claims, edits after submission, a killed worker, stale ownership, rollback and replay. The killed-worker test advances its stored expiry before starting the replacement so the test stays fast.

SQLite supports a credential-free local demonstration. PostgreSQL supports independent worker processes and row-level claim locks in the Compose deployment. Both use durable storage. Operate a shared service with deployment-specific identity, retention and backup policies.
