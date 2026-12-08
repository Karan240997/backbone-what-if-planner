import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.evidence import router
from gen.demo import build_demo
from planner.engine import Link, RoutingPlan
from planner.monitor.detector import Event
from planner.monitor.operations import _group_windows, _resource, demo_operations


def test_operations_uses_engine_routes_and_coincident_hot_links() -> None:
    topology, _ = build_demo()
    plan = RoutingPlan(topology)
    report = demo_operations()
    for probe in report["probes"]:
        route = plan.route(probe["source"], probe["target"])
        assert route is not None
        assert set(probe["route_link_ids"]) == set(route.fractions)

    [incident] = report["incidents"]
    assert (incident["group_kind"], incident["group"], incident["severity"]) == ("srlg", "PAC-2", "high")
    assert incident["link_ids"] == ["PAC-SJC-ICN-F", "PAC-SJC-ICN-R"]
    assert incident["peak_utilization"] == pytest.approx(0.9925, abs=0.0001)
    assert incident["correlated_probe_ids"] == ["media-streaming:ICN:SJC", "media-streaming:SJC:ICN"]
    unrelated = next(probe for probe in report["probes"] if probe["source"] == "NRT")
    assert unrelated["peak_change"] > 0.30
    assert unrelated["id"] not in incident["correlated_probe_ids"]
    assert unrelated["points"][-1]["max_path_utilization"] is None


def test_operations_distinguishes_maintenance_and_planning_signals() -> None:
    report = demo_operations()
    [suppressed] = report["suppressed"]
    assert suppressed["group"] == "EU-WEST"
    assert suppressed["link_ids"] == ["DUB-LHR-F", "DUB-LHR-R"]
    assert all(incident["group"] != suppressed["group"] for incident in report["incidents"])
    exposure = report["signals"]["failure_exposure"]
    assert exposure["link_id"] == "PAC-SEA-NRT-F"
    assert exposure["utilization"] == pytest.approx(1.36)
    assert exposure["stranded_gbps"] == 0.0
    runway = report["signals"]["runway"]
    assert runway["exhaustion_month"] == "2027-05-01"
    assert runway["order_by"] == "2026-05-01"
    assert report["signals"]["stale"][0]["age_minutes"] == 20


def test_group_windows_uses_site_fallback_and_keeps_separate_events() -> None:
    assert _resource(Link("ab", "a", "b", 1, 1)) == ("site", "a")
    events = [
        Event("A", 1, 4, 3, "Hot link"),
        Event("B", 3, 7, 5, "Hot link"),
        Event("A", 9, 11, 11, "Hot link"),
    ]
    assert [(window.first, window.last) for window in _group_windows(events)] == [(1, 7), (9, 11)]


def test_operations_route_serializes() -> None:
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        result = client.get("/api/evidence/operations")
    assert result.status_code == 200
    assert result.json()["source"] == "synthetic-route-aware-operations-v1"
    assert result.json()["probes"][-1]["points"][-1]["max_path_utilization"] is None
