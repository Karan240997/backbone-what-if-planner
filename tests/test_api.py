"""Exercise the editable scenario and structured request through HTTP."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app


@pytest.fixture
def client(tmp_path: Path):
    with TestClient(create_app(tmp_path / "planner.sqlite3")) as application:
        yield application


def create_branch(client: TestClient, **options) -> dict:
    response = client.post("/api/scenarios", json={"name": "Q3 study", **options})
    assert response.status_code == 201
    return response.json()


def run_branch(client: TestClient, scenario_id: str, **options) -> dict:
    response = client.post(
        f"/api/scenarios/{scenario_id}/runs",
        json={"horizon_months": 2, "failure_sets": ["trans-pacific-single"], **options},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_scenario_patch_run_diff_and_snapshot(client: TestClient):
    baseline = client.get("/api/topologies/baseline").json()
    case = create_branch(client)
    scenario_id = case["id"]
    before = run_branch(client, scenario_id)
    link_id = "PAC-SJC-ICN-F"
    initial_capacity = next(link["capacity_gbps"] for link in baseline["links"] if link["id"] == link_id)

    edit = client.patch(
        f"/api/scenarios/{scenario_id}/edits",
        json={"links": [{"id": link_id, "capacity_gbps": initial_capacity + 400}]},
    )
    assert edit.status_code == 200
    assert client.get("/api/topologies/baseline").json() == baseline
    after = run_branch(client, scenario_id)
    assert after["id"] != before["id"]
    assert after["provenance"]["topology_hash"] != before["provenance"]["topology_hash"]
    assert after["provenance"]["demand_snapshot"] == before["provenance"]["demand_snapshot"]
    assert client.get(f"/api/runs/{after['id']}").json() == after
    assert run_branch(client, scenario_id)["id"] == after["id"]

    diff = client.get(f"/api/runs/{after['id']}/diff", params={"against": before["id"]})
    assert diff.status_code == 200
    row = next(row for row in diff.json()["links"] if row["link_id"] == link_id)
    assert row["capacity_gbps"] == 400
    assert row["peak_utilization"] < 0

    failure = client.get(
        f"/api/runs/{after['id']}/failures/trans-pacific-single", params={"month_offset": 0}
    )
    assert failure.status_code == 200
    case_snapshot = failure.json()
    assert case_snapshot["month"] == "2027-01-01"
    assert case_snapshot["links"]["PAC-SEA-NRT-F"]["active"] is False
    assert case_snapshot["links"][link_id]["active"] is True

    topology_from_run = client.get(f"/api/runs/{before['id']}/topology").json()
    snapshot_capacity = next(
        link["capacity_gbps"] for link in topology_from_run["links"] if link["id"] == link_id
    )
    assert snapshot_capacity == initial_capacity

    audit = client.get(f"/api/scenarios/{scenario_id}/audit").json()
    assert [event["action"] for event in audit] == ["run", "edited", "run", "created"]


def test_new_site_link_and_promotion(client: TestClient):
    branch = create_branch(client)
    scenario_id = branch["id"]
    path = f"/api/scenarios/{scenario_id}"
    edits = {
        "add_sites": [{"id": "PDX", "name": "Portland", "region": "US", "lat": 45.5, "lon": -122.7}],
        "add_links": [{"id": "PDX-SEA", "source": "PDX", "target": "SEA", "capacity_gbps": 100, "cost": 4}],
        "links": [{"id": "PDX-SEA", "capacity_gbps": 200}],
    }
    assert client.patch(f"{path}/edits", json=edits).status_code == 200
    topology = client.get(f"{path}/topology").json()
    assert any(site["id"] == "PDX" for site in topology["sites"])
    assert next(link for link in topology["links"] if link["id"] == "PDX-SEA")["capacity_gbps"] == 200

    promoted = client.post(f"{path}/promote")
    assert promoted.status_code == 201
    second = create_branch(client, base_version=promoted.json()["version"])
    assert client.get(f"/api/scenarios/{second['id']}/topology").json() == topology


def test_invalid_edit_is_atomic(client: TestClient):
    scenario_id = create_branch(client)["id"]
    path = f"/api/scenarios/{scenario_id}"
    response = client.patch(
        f"{path}/edits",
        json={
            "links": [{"id": "PAC-SEA-NRT-F", "enabled": False}],
            "add_links": [
                {"id": "invalid", "source": "SEA", "target": "UNKNOWN", "capacity_gbps": 100, "cost": 4}
            ],
        },
    )
    assert response.status_code == 422
    assert client.get(path).json()["edits"] == {"links": [], "add_sites": [], "add_links": []}
    response = client.patch(
        "/api/scenarios/baseline/edits", json={"links": [{"id": "PAC-SEA-NRT-F", "enabled": False}]}
    )
    assert response.status_code == 409


def test_structured_request_merges_existing_pair_and_assesses_all_cases(client: TestClient):
    response = client.post(
        "/api/requests",
        json={
            "source": "SEA",
            "target": "NRT",
            "service": "media-streaming",
            "extra_gbps": 400,
            "start_month": "2027-01",
            "horizon_months": 1,
            "failure_sets": ["trans-pacific-single"],
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["fits"] is False
    assert result["affected_links"]
    assert result["affected_links"][0]["request_peak_additional_risk_gbps"] > 0
    assert result["affected_links"][0]["request_first_impact_month"] == "2027-01-01"
    assert result["additional_stranded_gbps"] == 0
    before = client.get(f"/api/runs/{result['baseline_run_id']}").json()
    after = result["run"]
    key = "SEA", "NRT", "media-streaming"
    pair = [row for row in after["pairs"] if (row["source"], row["target"], row["service"]) == key]
    assert len(pair) == 1
    assert pair[0]["demand_gbps"] == pytest.approx(452.8)
    assert after["summary"]["demand_gbps"] - before["summary"]["demand_gbps"] == pytest.approx(400)
    assert after["summary"]["demand_gbps"] == pytest.approx(
        after["summary"]["delivered_gbps"] + after["summary"]["stranded_gbps"]
    )


def test_structured_request_reports_new_stranded_traffic(client: TestClient):
    response = client.post(
        "/api/requests",
        json={
            "source": "SEA",
            "target": "NRT",
            "service": "media-streaming",
            "extra_gbps": 17,
            "start_month": "2027-01",
            "horizon_months": 1,
            "failure_sets": ["n1-sites"],
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["fits"] is False
    assert payload["additional_stranded_gbps"] == 17


def test_baseline_query_controls_and_analytics(client: TestClient):
    normal_only = client.get(
        "/api/baseline/run",
        params={"growth_case": "low", "horizon_months": 1, "failure_sets": "none"},
    )
    assert normal_only.status_code == 200
    assert normal_only.json()["failure_sets"] == []
    invalid = client.get("/api/baseline/run", params={"failure_sets": "unwrap"})
    assert invalid.status_code == 422

    scale = client.get("/api/topologies/scale-1000")
    assert scale.status_code == 200 and len(scale.json()["sites"]) == 1000
    assert client.get("/api/forecasts?service=media-streaming&source=SEA&target=NRT").status_code == 200
    assert len(client.get("/api/telemetry/series?rows=4&periods=8").json()["series"]) == 4
    assert client.get("/api/calibration").status_code == 200
    assert client.get("/api/health").json()["status"] == "ok"
    assert "backbone_http_requests_total " in client.get("/metrics").text


def test_shared_run_baseline_preserves_service_growth_overrides(client: TestClient):
    branch = create_branch(client)
    overrides = {"media-streaming": 1.1, "software-updates": -0.05}
    options = {
        "growth_case": "expected",
        "horizon_months": 2,
        "failure_sets": [],
        "service_growth": overrides,
    }
    shared = run_branch(client, branch["id"], **options)
    params = {
        "growth_case": "expected",
        "horizon_months": 2,
        "failure_sets": "none",
        "service_growth": json.dumps(overrides),
    }
    matching = client.get("/api/baseline/run", params=params)
    assert matching.status_code == 200
    expected = client.post("/api/scenarios/baseline/runs", json=options).json()
    assert matching.json()["id"] == expected["id"]
    assert matching.json()["inputs"] == shared["inputs"]
    assert matching.json()["links"] == shared["links"]
    assert matching.json()["provenance"]["input_hash"] == shared["provenance"]["input_hash"]
    for invalid in ["media", "[]", "null", '{"media-streaming": -1}', '{"unknown-service": 0.15}']:
        assert (
            client.get("/api/baseline/run", params={**params, "service_growth": invalid}).status_code == 422
        )


def test_demo_decision_capacity_and_route_are_separate(client: TestClient):
    case = "n1-links:PAC-SEA-NRT"
    link = "PAC-SJC-ICN-F"
    other = "PAC-SEA-NRT-F"
    options = {"horizon_months": 36, "failure_sets": ["n1-links", "fiber-cuts"]}
    base = client.get("/api/baseline/run", params=options)
    assert base.status_code == 200, base.text
    before = base.json()
    scenario = create_branch(client)["id"]
    edit = client.patch(
        f"/api/scenarios/{scenario}/edits", json={"links": [{"id": link, "capacity_gbps": 800}]}
    )
    assert edit.status_code == 200
    after = run_branch(client, scenario, **options)
    assert before["summary"]["failure_count"] == after["summary"]["failure_count"] == 39
    assert before["provenance"]["demand_snapshot"] == after["provenance"]["demand_snapshot"]
    assert before["provenance"]["topology_hash"] != after["provenance"]["topology_hash"]

    def snapshot(run, failure, month):
        result = client.get(f"/api/runs/{run['id']}/failures/{failure}", params={"month_offset": month})
        assert result.status_code == 200, result.text
        return result.json()["links"]

    for offset, expected_normal, expected_shift in [(0, 175, 149), (35, 364.201, 310.091)]:
        for version, run in [("before", before), ("after", after)]:
            normal = snapshot(run, "normal", offset)[link]["load_gbps"]
            failed = snapshot(run, case, offset)
            assert failed[other]["active"] is False
            total = failed[link]["load_gbps"]
            shift = total - normal
            assert normal == pytest.approx(expected_normal, abs=0.001)
            assert shift == pytest.approx(expected_shift, abs=0.001)
            print(
                f"{version}: month +{offset}: normal {normal:.3f} + rerouted {shift:.3f} = {total:.3f} Gbps"
            )
    rows = [{row["link_id"]: row for row in run["links"]} for run in (before, after)]
    assert rows[0][link]["peak_utilization"] == pytest.approx(1.68573, abs=0.00001)
    assert rows[1][link]["peak_utilization"] == pytest.approx(0.84287, abs=0.00001)
    assert rows[0][link]["exhaustion_month"] == "2027-07-01"
    assert rows[1][link]["exhaustion_month"] is None
    remaining = {key: row["add_gbps"] for key, row in rows[1].items() if row["add_gbps"]}
    assert remaining == {other: 400, "SEA-SJC-R": 100}
    print(
        f"Peak utilization: {rows[0][link]['peak_utilization']:.1%} -> {rows[1][link]['peak_utilization']:.1%}"
    )
    print(f"Other required upgrades: {remaining}")

    route_branch = create_branch(client)["id"]
    edit = client.patch(f"/api/scenarios/{route_branch}/edits", json={"links": [{"id": link, "cost": 24}]})
    assert edit.status_code == 200
    route = run_branch(client, route_branch, horizon_months=1, failure_sets=[])
    new = snapshot(route, "normal", 0)
    assert [new[key]["load_gbps"] for key in (link, other)] == pytest.approx([324, 0])
    print("Separate route-cost branch: normal traffic moved 175 -> 324 and 149 -> 0 Gbps.")


def test_invalid_planning_options_and_internal_compute_failure_have_distinct_status(tmp_path, monkeypatch):
    import api.main as main

    def broken_calculation(*args, **kwargs):
        raise ValueError("internal fixture invariant")

    monkeypatch.setattr(main, "calculate_run", broken_calculation)
    with TestClient(create_app(tmp_path / "planner.sqlite3"), raise_server_exceptions=False) as client:
        url = "/api/scenarios/baseline/runs"
        assert client.post(url, json={"failure_sets": ["unknown"]}).status_code == 422
        response = client.post(url, json={"horizon_months": 1, "failure_sets": []})
        assert response.status_code == 500
        assert "internal fixture invariant" not in response.text
        assert client.get("/api/forecasts/long-horizon?start_month=2020-01").status_code == 422


def test_baseline_post_uses_config_defaults_or_explicit_empty_failure_set(client):
    url = "/api/scenarios/baseline/runs"
    default = client.post(url, json={"horizon_months": 1})
    normal = client.post(url, json={"horizon_months": 1, "failure_sets": []})
    default.raise_for_status()
    normal.raise_for_status()
    assert default.json()["failure_sets"] == sorted(
        client.get("/api/config").json()["default_failure_sets"]
    )
    assert normal.json()["failure_sets"] == []
    assert normal.json()["summary"]["failure_count"] == 0
    legacy = client.get("/api/baseline/run?horizon_months=1&failure_sets=none")
    assert legacy.json()["id"] == normal.json()["id"]


def test_prior_pacific_configuration_replays_synchronous_runs(tmp_path: Path, monkeypatch):
    database = tmp_path / "history.sqlite3"
    archived = Path(__file__).resolve().parents[1] / "scenarios/archive/pacific-baseline-v1.yaml"
    with monkeypatch.context() as settings:
        settings.setenv("BACKBONE_SCENARIO_CONFIG", str(archived))
        with TestClient(create_app(database)) as old:
            saved = run_branch(old, "baseline", horizon_months=36)
    with TestClient(create_app(database)) as current:
        response = current.get(f"/api/runs/{saved['id']}/failures/trans-pacific-single?month_offset=35")
        assert response.status_code == 200, response.text
        assert response.json()["links"]["PAC-SJC-ICN-F"]["load_gbps"] == pytest.approx(674.2922)
