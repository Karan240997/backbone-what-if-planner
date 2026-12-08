"""Exercise persistence and concurrent edits against a real PostgreSQL database."""

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from api.main import create_app


@pytest.fixture
def postgres_dsn(monkeypatch: pytest.MonkeyPatch):
    base_dsn = os.environ.get("BACKBONE_TEST_POSTGRES_URL")
    if not base_dsn:
        pytest.skip("BACKBONE_TEST_POSTGRES_URL is required for the PostgreSQL integration tests.")
    # The API and replacement worker open separate connections. A shared schema isolates each test.
    schema = "planner_test_" + uuid4().hex
    with psycopg.connect(base_dsn, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    dsn = make_conninfo(base_dsn, options=f"-c search_path={schema}")
    monkeypatch.setenv("BACKBONE_DATABASE_URL", dsn)
    try:
        yield dsn
    finally:
        with psycopg.connect(base_dsn, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def _start(client: TestClient, scenario_id: str) -> dict:
    response = client.post(
        f"/api/scenarios/{scenario_id}/runs",
        json={"horizon_months": 1, "failure_sets": ["trans-pacific-single"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_postgres_restarts_with_saved_scenario_and_cached_run(postgres_dsn: str):
    with TestClient(create_app()) as client:
        assert client.get("/api/health").json()["database"] == "postgresql"
        branch = client.post("/api/scenarios", json={"name": "Pacific procurement"}).json()
        scenario_id = branch["id"]
        link_id = "PAC-SJC-ICN-F"
        edited = client.patch(
            f"/api/scenarios/{scenario_id}/edits",
            json={"links": [{"id": link_id, "capacity_gbps": 800}]},
        )
        assert edited.status_code == 200, edited.text
        run = _start(client, scenario_id)
    with TestClient(create_app()) as restarted:
        saved = restarted.get(f"/api/runs/{run['id']}")
        assert saved.status_code == 200
        assert saved.json() == run
        rerun = _start(restarted, scenario_id)
        assert rerun["id"] == run["id"]
        stored = restarted.get(f"/api/runs/{run['id']}/topology").json()
        assert next(link for link in stored["links"] if link["id"] == link_id)["capacity_gbps"] == 800
        audit = restarted.get(f"/api/scenarios/{scenario_id}/audit").json()
        assert [event["action"] for event in audit] == ["run", "edited", "created"]

    with psycopg.connect(postgres_dsn) as conn:
        assert conn.execute(
            "SELECT jsonb_typeof(edits) FROM scenarios WHERE id=%s", (scenario_id,)
        ).fetchone() == ("object",)
        assert conn.execute(
            "SELECT jsonb_typeof(result), COUNT(*) FROM run_cache GROUP BY 1"
        ).fetchone() == (
            "object",
            1,
        )


def test_postgres_serializes_concurrent_edits(postgres_dsn: str):
    with TestClient(create_app()) as client:
        branch = client.post("/api/scenarios", json={"name": "Concurrent edits"}).json()
        path = f"/api/scenarios/{branch['id']}"

        def edit(link_id: str) -> int:
            return client.patch(
                f"{path}/edits",
                json={"links": [{"id": link_id, "enabled": False}]},
            ).status_code

        link_ids = ("PAC-SJC-ICN-F", "PAC-SEA-NRT-F")
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert list(pool.map(edit, link_ids)) == [200, 200]
        snapshot = client.get(path).json()
        assert {link["id"] for link in snapshot["edits"]["links"]} == set(link_ids)


def test_postgres_external_worker_processes_persisted_job(
    postgres_dsn: str, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setenv("BACKBONE_EMBEDDED_WORKER", "0")
    with TestClient(create_app()) as client:
        scenario = client.post("/api/scenarios", json={"name": "Worker integration"}).json()
        response = client.post(
            f"/api/scenarios/{scenario['id']}/jobs",
            json={"horizon_months": 1, "failure_sets": ["trans-pacific-single"]},
        )
        assert response.status_code == 202, response.text
        job_id = response.json()["id"]
        assert response.json()["state"] == "queued"

    # Both HTTP app instances exit independently of the worker process.
    with subprocess.Popen([sys.executable, "-m", "api.jobs"]) as worker:
        try:
            with TestClient(create_app()) as restarted:
                deadline = monotonic() + 25
                while monotonic() < deadline:
                    reply = restarted.get(f"/api/jobs/{job_id}")
                    assert reply.status_code == 200, reply.text
                    job = reply.json()
                    if job["state"] == "succeeded":
                        break
                    assert job["state"] != "failed", job
                    assert worker.poll() is None, "The PostgreSQL worker exited before finishing."
                    sleep(0.05)
                else:
                    pytest.fail("The PostgreSQL worker did not finish in 25 seconds.")
                outcome = restarted.get(f"/api/runs/{job['run_id']}")
                assert outcome.status_code == 200, outcome.text
                assert outcome.json()["summary"]["failure_count"] == 1
                assert job["progress"] == 1
        finally:
            worker.terminate()
            try:
                worker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()
