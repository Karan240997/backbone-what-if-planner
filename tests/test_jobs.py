"""Exercise durable job submission, worker ownership, atomic publish and recovery."""

import os
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from time import monotonic, sleep

import pytest
import yaml
from fastapi.testclient import TestClient

from api import jobs
from api.main import create_app
from api.planning import demo_config
from api.store import Store

OPTIONS = {"horizon_months": 2, "failure_sets": ["trans-pacific-single"]}


@pytest.fixture
def queue(tmp_path, monkeypatch):
    path = tmp_path / "planner.sqlite3"
    monkeypatch.setenv("BACKBONE_EMBEDDED_WORKER", "0")
    with TestClient(create_app(path)) as client:
        yield client, Store.from_env(path)


def submit(client, scenario_id="baseline"):
    response = client.post(f"/api/scenarios/{scenario_id}/jobs", json=OPTIONS)
    assert response.status_code == 202, response.text
    return response.json()


def status(client, job):
    response = client.get(f"/api/jobs/{job['id']}")
    assert response.status_code == 200
    return response.json()


def expire(store, job):
    # Advance the faulted worker's lease into the past without sleeping for a minute.
    with store.connect(write=True) as conn:
        conn.execute("UPDATE planning_jobs SET lease_until=0 WHERE id=?", (job["id"],))


def test_queue_freezes_inputs_and_publishes_progress(queue, monkeypatch):
    client, store = queue
    assert client.get("/api/jobs/unknown").status_code == 404
    assert client.post("/api/scenarios/missing/jobs", json=OPTIONS).status_code == 404
    assert client.post("/api/scenarios/baseline/jobs", json={"horizon_months": 0}).status_code == 422
    scenario_id = client.post("/api/scenarios", json={"name": "Pacific landing upgrade"}).json()["id"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        submissions = list(pool.map(lambda _: submit(client, scenario_id), range(8)))
    job = submissions[0]
    assert {item["id"] for item in submissions} == {job["id"]}
    assert (job["state"], job["progress"], job["attempts"], job["run_id"]) == ("queued", 0, 0, None)
    link_id = "PAC-SJC-ICN-F"
    edited = client.patch(
        f"/api/scenarios/{scenario_id}/edits",
        json={"links": [{"id": link_id, "capacity_gbps": 800}]},
    )
    assert edited.status_code == 200

    calculate = jobs.calculate_run
    seen = []

    def watch(*args, on_progress):
        def record(fraction):
            on_progress(fraction)
            observed = status(client, job)
            assert observed["state"] == "running"
            assert observed["progress"] == fraction
            seen.append(fraction)

        return calculate(*args, on_progress=record)

    with monkeypatch.context() as patch:
        patch.setattr(jobs, "calculate_run", watch)
        assert jobs.process_one(store)
    assert seen == sorted(seen) and len(seen) >= 2 and 0 < seen[0] <= seen[-1] < 1
    finished = status(client, job)
    assert (finished["state"], finished["progress"], finished["attempts"]) == ("succeeded", 1, 1)
    original = client.get(f"/api/runs/{finished['run_id']}").json()
    baseline = client.post("/api/scenarios/baseline/runs", json=OPTIONS).json()
    assert original["provenance"] == baseline["provenance"]
    assert original["links"] == baseline["links"]

    next_job = submit(client, scenario_id)
    assert next_job["id"] != job["id"] and jobs.process_one(store)
    new_run_id = status(client, next_job)["run_id"]
    updated = client.post(f"/api/scenarios/{scenario_id}/runs", json=OPTIONS).json()
    assert updated["id"] == new_run_id
    assert updated["provenance"]["input_hash"] != original["provenance"]["input_hash"]
    assert submit(client, scenario_id) == status(client, next_job)


def test_only_one_worker_claims_duplicate_job_and_crashes_are_bounded(queue):
    client, store = queue
    job = submit(client)
    with ThreadPoolExecutor(max_workers=4) as pool:
        claims = list(pool.map(lambda _: jobs.claim(store), range(8)))
    owners = [item["owner"] for item in claims if item]
    assert len(owners) == 1
    for attempt in range(2, jobs.MAX_ATTEMPTS + 1):
        expire(store, job)
        next_owner = jobs.claim(store)
        assert next_owner and next_owner["owner"] not in owners
        owners.append(next_owner["owner"])
        assert status(client, job)["attempts"] == attempt
    expire(store, job)
    assert jobs.claim(store) is None
    failed = status(client, job)
    assert failed["state"] == "failed" and "lease expired" in failed["error"]
    resubmitted = submit(client)
    assert resubmitted["id"] == job["id"]
    assert (resubmitted["state"], resubmitted["error"], resubmitted["attempts"]) == ("queued", None, 0)


def test_stale_worker_cannot_publish_after_a_reclaim(queue, monkeypatch):
    client, store = queue
    job = submit(client)
    calculate = jobs.calculate_run

    def displaced(*args, on_progress):
        expire(store, job)
        assert jobs.claim(store) is not None
        return calculate(*args)

    with monkeypatch.context() as patch:
        patch.setattr(jobs, "calculate_run", displaced)
        assert jobs.process_one(store)
    pending = status(client, job)
    assert (pending["state"], pending["attempts"], pending["run_id"]) == ("running", 2, None)
    assert client.get("/api/scenarios/baseline/audit").json() == []
    expire(store, job)
    assert jobs.process_one(store)
    finished = status(client, job)
    assert (finished["state"], finished["attempts"]) == ("succeeded", 3)
    assert client.get(f"/api/runs/{finished['run_id']}").status_code == 200


def test_retry_after_publication_error_is_atomic(queue, monkeypatch):
    client, store = queue
    job = submit(client)
    save_run = store.save_run

    def interrupted_save(*args):
        save_run(*args)
        raise RuntimeError("internal filesystem detail")

    with monkeypatch.context() as patch:
        patch.setattr(store, "save_run", interrupted_save)
        assert jobs.process_one(store)
    failed = status(client, job)
    assert failed["state"] == "failed" and failed["run_id"] is None
    assert failed["error"] == "Simulation failed. Inspect worker logs using this job ID."
    with store.connect() as conn:
        assert conn.execute("SELECT id FROM runs").fetchone() is None
        assert conn.execute("SELECT input_hash FROM run_cache").fetchone() is None
    assert client.get("/api/scenarios/baseline/audit").json() == []
    assert submit(client)["id"] == job["id"]
    assert jobs.process_one(store)
    assert status(client, job)["state"] == "succeeded"
    assert len(client.get("/api/scenarios/baseline/audit").json()) == 1


def test_metrics_show_waiting_work_and_return_to_zero(queue):
    client, store = queue
    job = submit(client)
    queued_at = (datetime.now(UTC) - timedelta(seconds=90)).isoformat()
    with store.connect(write=True) as conn:
        conn.execute("UPDATE planning_jobs SET updated_at=? WHERE id=?", (queued_at, job["id"]))
    metrics = client.get("/metrics").text.splitlines()
    assert 'backbone_planning_jobs{state="queued"} 1' in metrics
    age = next(
        line.split()[-1] for line in metrics if line.startswith("backbone_oldest_queued_job_age_seconds ")
    )
    assert 90 <= float(age) < 120
    assert jobs.process_one(store)
    metrics = client.get("/metrics").text.splitlines()
    assert 'backbone_planning_jobs{state="queued"} 0' in metrics
    assert 'backbone_planning_jobs{state="succeeded"} 1' in metrics
    assert "backbone_oldest_queued_job_age_seconds 0.0" in metrics


def test_failure_replay_after_policy_change_uses_submitted_snapshot(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite3"
    monkeypatch.setenv("BACKBONE_EMBEDDED_WORKER", "0")
    config_path = tmp_path / "policy.yaml"
    original_config = demo_config()
    config_path.write_text(yaml.safe_dump(original_config))
    monkeypatch.setenv("BACKBONE_SCENARIO_CONFIG", str(config_path))
    with TestClient(create_app(path)) as old_client:
        job = submit(old_client)
        assert jobs.process_one(Store.from_env(path))
        run_id = status(old_client, job)["run_id"]
        endpoint = f"/api/runs/{run_id}/failures/trans-pacific-single?month_offset=1"
        original_snapshot = old_client.get(endpoint)
        assert original_snapshot.status_code == 200
    original_config["growth_cases"]["expected"]["factor"] += 0.25
    config_path.write_text(yaml.safe_dump(original_config))
    with TestClient(create_app(path)) as new_client:
        replay = new_client.get(endpoint)
        assert replay.status_code == 200 and replay.json() == original_snapshot.json()
        assert submit(new_client)["id"] != job["id"]


def test_queued_launch_can_replay_both_sides_of_month_boundary(tmp_path, monkeypatch):
    path = tmp_path / "jobs.sqlite3"
    config = demo_config()
    config["growth_cases"]["launch-spike"]["episode"]["start_day"] = 31
    config_path = tmp_path / "policy.yaml"
    config_path.write_text(yaml.safe_dump(config))
    monkeypatch.setenv("BACKBONE_SCENARIO_CONFIG", str(config_path))
    monkeypatch.setenv("BACKBONE_EMBEDDED_WORKER", "0")
    with TestClient(create_app(path)) as client:
        for horizon in (1, 3):
            queued = client.post(
                "/api/scenarios/baseline/jobs",
                json={"growth_case": "launch-spike", "failure_sets": [], "horizon_months": horizon},
            )
            assert queued.status_code == 202 and jobs.process_one(Store.from_env(path))
            run_id = status(client, queued.json())["run_id"]
            endpoint = f"/api/runs/{run_id}/failures/normal"
            event = {"episode_id": "software-launch"}
            first = client.get(endpoint, params=event)
            second = client.get(endpoint, params={**event, "month_offset": 1})
            assert first.status_code == second.status_code == 200
            assert (
                first.json()["active_end_at"]
                == second.json()["active_start_at"]
                == "2027-02-01T00:00:00+00:00"
            )
            assert client.get(endpoint, params={**event, "month_offset": 99}).status_code == 404
            assert client.get(endpoint, params={"episode_id": "unknown"}).status_code == 404


def test_job_recovers_from_killed_worker_and_api_restart(tmp_path, monkeypatch):
    path = tmp_path / "queue.sqlite3"
    monkeypatch.setenv("BACKBONE_EMBEDDED_WORKER", "0")
    with TestClient(create_app(path)) as original:
        job = submit(original)
    environment = dict(os.environ, BACKBONE_DB_PATH=str(path))
    environment.pop("BACKBONE_DATABASE_URL", None)
    # Kill an actual worker after it claimed the job, before it could publish.
    crash = subprocess.run(
        [
            sys.executable,
            "-c",
            "import os, signal; from api import jobs; "
            "jobs.calculate_run = lambda *a, **k: os.kill(os.getpid(), signal.SIGKILL); jobs.main()",
        ],
        env=environment,
        timeout=15,
    )
    assert crash.returncode == -signal.SIGKILL
    store = Store.from_env(path)
    interrupted = jobs.get_job(store, job["id"])
    assert interrupted and interrupted["state"] == "running"
    assert jobs.claim(store) is None
    expire(store, job)
    worker = subprocess.Popen([sys.executable, "-m", "api.jobs"], env=environment)
    try:
        with TestClient(create_app(path)) as reopened:
            deadline = monotonic() + 15
            while monotonic() < deadline:
                observed = status(reopened, job)
                if observed["state"] in {"succeeded", "failed"} or worker.poll() is not None:
                    break
                sleep(0.05)
            assert observed["state"] == "succeeded", observed
            assert observed["attempts"] == 2
            run = reopened.get(f"/api/runs/{observed['run_id']}")
            assert run.status_code == 200 and run.json()["scenario_id"] == "baseline"
    finally:
        worker.terminate()
        try:
            assert worker.wait(timeout=10) == 0
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait()
            raise
