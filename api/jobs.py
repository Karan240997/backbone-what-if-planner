"""Durable scenario-run queue with leased claims and fenced result publication."""

from __future__ import annotations

import json
import logging
import os
import signal
from contextlib import contextmanager
from dataclasses import asdict
from datetime import UTC, datetime
from threading import Event, Thread
from uuid import uuid4

from planner.engine import Demand, Topology

from .planning import (
    calculate_run,
    demo_data,
    provenance_for,
    stable_hash,
    topology_data,
    topology_from_data,
)
from .store import Connection, Store, utc_timestamp

LOG = logging.getLogger("backbone.jobs")
LEASE_SECONDS = 60
MAX_ATTEMPTS = 3
STATES = ("queued", "running", "succeeded", "failed")
PUBLIC_FIELDS = (
    "id",
    "scenario_id",
    "state",
    "progress",
    "attempts",
    "created_at",
    "updated_at",
    "run_id",
    "error",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS planning_jobs (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL REFERENCES scenarios(id),
    input_hash TEXT NOT NULL,
    topology_version TEXT NOT NULL REFERENCES topology_versions(id),
    payload TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('queued','running','succeeded','failed')),
    progress DOUBLE PRECISION NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    owner TEXT,
    lease_until DOUBLE PRECISION,
    run_id TEXT REFERENCES runs(id),
    error TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(scenario_id, input_hash)
)
"""


def initialize_queue(store: Store) -> None:
    with store.connect(write=True) as conn:
        conn.schema_lock()
        conn.execute(SCHEMA)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS jobs_pending ON planning_jobs(state, lease_until, created_at)"
        )


def _view(row) -> dict:
    return {field: row[field] for field in PUBLIC_FIELDS}


def get_job(store: Store, job_id: str) -> dict | None:
    with store.connect() as conn:
        row = conn.execute("SELECT * FROM planning_jobs WHERE id=?", (job_id,)).fetchone()
        return _view(row) if row else None


def queue_stats(store: Store) -> tuple[dict[str, int], float]:
    counts = dict.fromkeys(STATES, 0)
    oldest_seconds = 0.0
    with store.connect() as conn:
        for row in conn.execute(
            "SELECT state,COUNT(*) AS count,MIN(updated_at) AS oldest FROM planning_jobs GROUP BY state"
        ):
            counts[row["state"]] = row["count"]
            if row["state"] == "queued":
                oldest = datetime.fromisoformat(row["oldest"])
                oldest_seconds = max(0.0, (datetime.now(UTC) - oldest).total_seconds())
    return counts, oldest_seconds


def archived_inputs(
    conn: Connection, scenario_id: str, fingerprint: str
) -> tuple[tuple[Demand, ...], dict] | None:
    """Recover a queued submission's demand and policy inputs for historical failure replay."""
    row = conn.execute(
        "SELECT payload FROM planning_jobs WHERE scenario_id=? AND input_hash=?",
        (scenario_id, fingerprint),
    ).fetchone()
    if row is None:
        return None
    payload = json.loads(row["payload"])
    return tuple(Demand(**item) for item in payload["demands"]), payload["config"]


def enqueue(
    store: Store,
    scenario: dict,
    topology: Topology,
    demands: tuple[Demand, ...],
    config: dict,
    inputs: dict,
) -> dict:
    """Freeze the edited topology and its inputs together before returning the public job ID.

    Repeating a submission finds the same row for this scenario and fingerprint.
    A failed row can be queued again with a fresh attempt budget.
    """
    data = topology_data(topology)
    version = "topo-" + stable_hash(data)
    provenance = provenance_for(topology, version, demands, config, inputs)
    fingerprint = provenance["input_hash"]
    payload = json.dumps(
        {
            "demands": [asdict(d) for d in demands],
            "config": config,
            "inputs": inputs,
            "provenance": provenance,
        },
        allow_nan=False,
        separators=(",", ":"),
    )
    now = utc_timestamp()
    with store.connect(write=True) as conn:
        store.save_topology(conn, version, data, scenario["base_version"])
        conn.execute(
            "INSERT INTO planning_jobs (id,scenario_id,input_hash,topology_version,payload,state,"
            "progress,created_at,updated_at) VALUES (?,?,?,?,?,'queued',0,?,?) "
            "ON CONFLICT(scenario_id,input_hash) DO UPDATE SET state='queued', error=NULL, attempts=0, "
            "progress=0, updated_at=excluded.updated_at WHERE planning_jobs.state='failed'",
            (uuid4().hex, scenario["id"], fingerprint, version, payload, now, now),
        )
        row = conn.execute(
            "SELECT * FROM planning_jobs WHERE scenario_id=? AND input_hash=?",
            (scenario["id"], fingerprint),
        ).fetchone()
        if row is None:
            raise RuntimeError("The submitted job could not be read.")
        return _view(row)


def _clock(store: Store) -> str:
    # Compare leases on the database clock across machines.
    return "EXTRACT(EPOCH FROM clock_timestamp())" if store.backend == "postgresql" else "unixepoch()"


def claim(store: Store) -> dict | None:
    """Lease one eligible row and commit before the worker starts computing.

    Each claim gets a new token, including a replacement worker after an expiry.
    The next worker to scan the queue also closes jobs whose last attempt expired.
    """
    clock = _clock(store)
    lock = " FOR UPDATE SKIP LOCKED" if store.backend == "postgresql" else ""
    with store.connect(write=True) as conn:
        conn.execute(
            f"UPDATE planning_jobs SET state='failed',error=?,updated_at=?,owner=NULL,lease_until=NULL "
            f"WHERE state='running' AND lease_until<={clock} AND attempts>=?",
            (
                "Worker lease expired on all attempts. Submit the same scenario to retry.",
                utc_timestamp(),
                MAX_ATTEMPTS,
            ),
        )
        row = conn.execute(
            f"SELECT id FROM planning_jobs WHERE state='queued' OR (state='running' AND lease_until<={clock}) "
            f"ORDER BY created_at,id LIMIT 1{lock}"
        ).fetchone()
        if row is None:
            return None
        claimed = conn.execute(
            f"UPDATE planning_jobs SET state='running',owner=?,lease_until={clock}+?,attempts=attempts+1,"
            "progress=0,updated_at=? WHERE id=? RETURNING *",
            (uuid4().hex, LEASE_SECONDS, utc_timestamp(), row["id"]),
        ).fetchone()
        if claimed is None:
            raise RuntimeError("A locked job disappeared during its claim.")
        return claimed


class LostLease(Exception):
    """This attempt can no longer write progress or publish a result."""


@contextmanager
def _heartbeat(store: Store, job: dict):
    """Renew ownership independently of how long a single simulation month takes."""
    stopped = Event()
    lost = Event()

    def renew():
        while not stopped.wait(LEASE_SECONDS / 3):
            try:
                with store.connect(write=True) as conn:
                    changed = conn.execute(
                        f"UPDATE planning_jobs SET lease_until={_clock(store)}+? WHERE id=? AND owner=? "
                        f"AND state='running' AND lease_until>{_clock(store)}",
                        (LEASE_SECONDS, job["id"], job["owner"]),
                    ).rowcount
                if not changed:
                    lost.set()
                    return
            except Exception:
                LOG.exception("Heartbeat failed for job %s", job["id"])
                lost.set()
                return

    thread = Thread(target=renew, name="planner-lease", daemon=True)
    thread.start()
    try:
        yield lost
    finally:
        stopped.set()
        thread.join()


def process_one(store: Store) -> bool:
    """Reuse or compute a result for one claim and publish it under the same lease."""
    job = claim(store)
    if job is None:
        return False
    owner = (job["id"], job["owner"])
    # A paused worker can resume after its lease has been reassigned. Every state-changing
    # write from this attempt checks both the token and the database's current time.
    fence = f"id=? AND owner=? AND state='running' AND lease_until>{_clock(store)}"
    try:
        with _heartbeat(store, job) as lost:
            with store.connect() as conn:
                result = store.read_cached_result(conn, job["input_hash"])
                data = store.read_topology(conn, job["topology_version"])
            assert data is not None
            payload = json.loads(job["payload"])
            if result is None:
                topology = topology_from_data(data)
                demands = tuple(Demand(**item) for item in payload["demands"])
                provenance = provenance_for(
                    topology, job["topology_version"], demands, payload["config"], payload["inputs"]
                )
                if provenance != payload["provenance"]:
                    raise ValueError("The worker cannot reproduce the submitted engine or data version.")

                def progress(fraction: float) -> None:
                    if lost.is_set():
                        raise LostLease
                    with store.connect(write=True) as conn:
                        changed = conn.execute(
                            f"UPDATE planning_jobs SET progress=?,updated_at=? WHERE {fence}",
                            (fraction, utc_timestamp(), *owner),
                        ).rowcount
                        if not changed:
                            raise LostLease

                result = calculate_run(
                    topology,
                    demands,
                    payload["config"],
                    payload["inputs"],
                    provenance,
                    on_progress=progress,
                )
            # Taking the job row first prevents a stale owner from writing any part of a run.
            # The success state, cache entry, run reference and audit event commit together.
            with store.connect(write=True) as conn:
                changed = conn.execute(
                    f"UPDATE planning_jobs SET state='succeeded',progress=1,owner=NULL,lease_until=NULL,"
                    f"updated_at=? WHERE {fence}",
                    (utc_timestamp(), *owner),
                ).rowcount
                if not changed:
                    raise LostLease
                run = store.save_run(conn, job["scenario_id"], job["input_hash"], result)
                conn.execute("UPDATE planning_jobs SET run_id=? WHERE id=?", (run["id"], job["id"]))
    except LostLease:
        LOG.warning("Abandoned stale claim on job %s", job["id"])
    except Exception as error:
        LOG.exception("Planning job %s failed", job["id"])
        message = (
            str(error)
            if isinstance(error, ValueError)
            else "Simulation failed. Inspect worker logs using this job ID."
        )
        with store.connect(write=True) as conn:
            conn.execute(
                f"UPDATE planning_jobs SET state='failed',error=?,owner=NULL,lease_until=NULL,"
                f"updated_at=? WHERE {fence}",
                (message, utc_timestamp(), *owner),
            )
    return True


def work(store: Store, stopped: Event) -> None:
    while not stopped.is_set():
        try:
            if process_one(store):
                continue
        except Exception:
            LOG.exception("Could not process a job. Retrying after a short delay.")
            stopped.wait(2)
        stopped.wait(0.25)


def embedded_worker_enabled() -> bool:
    return os.environ.get("BACKBONE_EMBEDDED_WORKER", "1").lower() in {"1", "true", "yes"}


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    store = Store.from_env()
    topology, _ = demo_data()
    data = topology_data(topology)
    store.initialize("topo-" + stable_hash(data), data, update_baseline=False)
    initialize_queue(store)
    stopped = Event()
    signal.signal(signal.SIGTERM, lambda *_: stopped.set())
    signal.signal(signal.SIGINT, lambda *_: stopped.set())
    work(store, stopped)


if __name__ == "__main__":
    main()
