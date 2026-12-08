"""Ensure an engineer can review a typed draft before committing a simulation."""

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.store import Store
from scripts.score_requests import score


def test_labeled_request_corpus():
    result = score()
    assert result["proposals"] >= 20 and result["clarifications"] >= 20
    assert result["exact"] == result["total"], result["failures"]


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "planner.db"
    with TestClient(create_app(path)) as app:
        yield app, Store.from_env(path)


def test_parse_then_confirm_matches_direct_request_and_writes_only_on_confirmation(client):
    http, store = client
    case = http.post("/api/scenarios", json={"name": "July streaming event"}).json()["id"]
    context = {
        "scenario_id": case,
        "horizon_months": 2,
        "run_start_month": "2027-06",
        "growth_case": "high",
        "failure_sets": ["trans-pacific-single"],
        "service_growth": {"corporate": 0.2},
    }
    response = http.post(
        "/api/requests/parse",
        json={
            **context,
            "text": "Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027.",
        },
    )
    assert response.status_code == 200
    result = response.json()
    expected = {
        **context,
        "source": "SEA",
        "target": "NRT",
        "service": "media-streaming",
        "extra_gbps": 400.0,
        "start_month": "2027-07",
    }
    assert result["proposal"] == expected and result["issues"] == []
    assert result["status"] == "ready" and result["parser"] == "deterministic-v1"
    with store.connect() as conn:
        assert conn.execute("SELECT id FROM runs").fetchone() is None
        assert conn.execute("SELECT id FROM planning_jobs").fetchone() is None
        assert len(store.read_audit(conn, case)) == 1
    submitted = http.post("/api/requests", json=result["proposal"])
    direct = http.post("/api/requests", json=expected)
    assert submitted.status_code == 200 and submitted.json() == direct.json()
    assert submitted.json()["run"]["inputs"]["additional_demand"]["extra_gbps"] == 400


def test_ambiguous_site_uses_branch_scope_and_requires_explicit_id(client):
    http, _ = client
    scenario = http.post("/api/scenarios", json={"name": "Second Tokyo metro site"}).json()["id"]
    added = http.patch(
        f"/api/scenarios/{scenario}/edits",
        json={"add_sites": [{"id": "HND", "name": "Tokyo", "region": "APAC", "lat": 35.55, "lon": 139.78}]},
    )
    assert added.status_code == 200
    text = "Add 8G messaging from SEA to Tokyo starting July 2027."
    baseline = http.post("/api/requests/parse", json={"text": text}).json()
    assert baseline["proposal"]["target"] == "NRT"
    ambiguous = http.post("/api/requests/parse", json={"text": text, "scenario_id": scenario}).json()
    assert ambiguous["status"] == "clarification_needed" and ambiguous["proposal"] is None
    assert [issue["field"] for issue in ambiguous["issues"]] == ["target"]
    assert all(site in ambiguous["issues"][0]["message"] for site in ("NRT", "HND"))
    assert "target" not in ambiguous["recognized"]
    resolved = http.post(
        "/api/requests/parse", json={"text": text.replace("Tokyo", "HND"), "scenario_id": scenario}
    )
    assert resolved.json()["proposal"]["target"] == "HND"
    assert (
        http.post("/api/requests/parse", json={"text": text, "scenario_id": "no-such-site"}).status_code
        == 404
    )


def test_parse_context_and_horizon_are_checked_before_confirmation(client):
    http, _ = client
    text = "Add 8G messaging from SEA to Tokyo starting July 2027."
    outside = http.post("/api/requests/parse", json={"text": text, "horizon_months": 1}).json()
    assert outside["proposal"] is None and outside["issues"][0]["field"] == "start_month"
    invalid = http.post("/api/requests/parse", json={"text": text, "growth_case": "unreviewed"})
    assert invalid.status_code == 422
    confusable = http.post("/api/requests/parse", json={"text": text.replace("July", "Aprıl")})
    assert confusable.status_code == 200 and confusable.json()["issues"][0]["field"] == "start_month"
    malformed = http.post("/api/requests/parse", json={"text": "", "horizon_months": -1})
    assert malformed.status_code == 422
