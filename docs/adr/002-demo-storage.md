# ADR 002 | Keep planning inputs, jobs, and results in one database

## Decision

Store the scenario branch, immutable submitted inputs, job state, and completed result in the same database. Compose runs an API and a separate worker against PostgreSQL. The local launch can use SQLite with an embedded worker.

## Reasoning

A queued job must keep the assumptions in force at submission, even if an engineer edits the branch or the API process restarts. A unique scenario and input fingerprint identify repeat submissions. The stored snapshot lets a worker recompute a job after an interruption.

A short database transaction claims work, and calculation runs outside that transaction. PostgreSQL workers skip rows another worker has locked. A leased job can be reclaimed when its worker stops renewing ownership. Publication checks the ownership token and commits the result, audit entry, and succeeded state together. The queue allows repeated computation after an interruption and one committed result per scenario and fingerprint.

Sharing storage gives the worker and reader one transaction boundary for results and job state. Additional PostgreSQL workers can claim different jobs. A shared deployment needs its own identity, backup, and retention policies. [Job lifecycle](../architecture.md) · [Restart verification](../release-verification.md#hosted-docker-verification)
