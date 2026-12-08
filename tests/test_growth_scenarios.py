"""Scenario acceptance tests with hand-solved loads, dates, and failure impact."""

from copy import deepcopy
from dataclasses import replace

import pytest

from api.planning import (
    calculate_run,
    compare_runs,
    demo_config,
    evaluate_request,
    failure_snapshot,
    run_inputs,
)
from api.schemas import RunInput
from planner.engine import Demand, Link, Site, Topology, simulate, validate_simulation
from planner.growth import project_demands


def two_sites(capacity_gbps: float = 100.0) -> Topology:
    return Topology(
        (Site("src", "US site", "US"), Site("dst", "APAC site", "APAC")),
        (Link("route", "src", "dst", capacity_gbps, 1),),
    )


def options(config: dict, growth_case: str, *, horizon=1, failures=None, **kwargs) -> dict:
    return run_inputs(
        RunInput(growth_case=growth_case, horizon_months=horizon, failure_sets=failures or [], **kwargs),
        config,
    )


def normal_demand(result: dict) -> dict[tuple[str, str, str], float]:
    return {(row["source"], row["target"], row["service"]): row["demand_gbps"] for row in result["pairs"]}


def test_service_and_regional_growth_scope_and_horizon_anchor():
    config = deepcopy(demo_config())
    topology = Topology(
        (
            Site("S", "Source", "US"),
            Site("T", "Tokyo", "APAC"),
            Site("P", "Sydney", "APAC"),
            Site("E", "Europe", "EU"),
        ),
        (
            Link("st", "S", "T", 200, 1),
            Link("tp", "T", "P", 200, 1),
            Link("se", "S", "E", 200, 1),
        ),
    )
    demands = (
        Demand("S", "T", "media-streaming", 50),
        Demand("S", "T", "messaging", 10),
        Demand("T", "P", "media-streaming", 20),
        Demand("S", "E", "media-streaming", 40),
    )
    stream = calculate_run(
        topology, demands, config, options(config, "streaming-only", start_month="2028-01"), {}
    )
    assert normal_demand(stream) == pytest.approx(
        {
            ("S", "T", "media-streaming"): 70,
            ("S", "T", "messaging"): 10,
            ("T", "P", "media-streaming"): 28,
            ("S", "E", "media-streaming"): 56,
        }
    )
    regional = calculate_run(
        topology, demands, config, options(config, "apac-growth", start_month="2028-01"), {}
    )
    assert normal_demand(regional) == pytest.approx(
        {
            ("S", "T", "media-streaming"): 75,
            ("S", "T", "messaging"): 15,
            ("T", "P", "media-streaming"): 30,
            ("S", "E", "media-streaming"): 40,
        }
    )
    longer = calculate_run(topology, demands, config, options(config, "apac-growth", horizon=13), {})
    assert normal_demand(longer) == pytest.approx(normal_demand(regional))


def test_multiple_growth_factors_compound_per_distinct_endpoint_region():
    demand = Demand("S", "T", "media-streaming", 20)
    (result,) = project_demands(
        (demand,), {"media-streaming": 0.4}, {"US": 0.25, "APAC": 0.5}, {"S": "US", "T": "APAC"}, 12
    )
    assert result.gbps == pytest.approx(20 * 1.4 * 1.25 * 1.5)


def test_launch_uses_full_48_hours_without_changing_monthly_or_quarterly_results():
    config = deepcopy(demo_config())
    topology = two_sites()
    demands = (Demand("src", "dst", "software-updates", 20), Demand("src", "dst", "media-streaming", 20))
    background_inputs = options(config, "expected", horizon=2)
    launch_inputs = options(config, "launch-spike", horizon=2)
    background = calculate_run(topology, demands, config, background_inputs, {})
    launch = calculate_run(topology, demands, config, launch_inputs, {})
    for field in ("summary", "links", "pairs", "quarterly_upgrades"):
        assert launch[field] == background[field]
    (event,) = launch["episodes"]
    assert (event["start_at"], event["end_at"], event["duration_hours"]) == (
        "2027-01-15T09:00:00+00:00",
        "2027-01-17T09:00:00+00:00",
        48,
    )
    assert event["reachability_fits"] and not event["capacity_fits"] and not event["fits"]
    assert event["peak_added_gbps"] == pytest.approx(60)
    (link,) = event["links"]
    assert link["peak_load_gbps"] == pytest.approx(100)
    assert link["additional_risk_gbps"] == pytest.approx(30)
    assert link["required_gbps"] == pytest.approx(100 / 0.7)
    assert link["add_gbps"] == 100
    assert link["order_by"] == "2026-10-15"
    normal = failure_snapshot(topology, demands, config, launch_inputs, "normal", 0)
    event_snapshot = failure_snapshot(
        topology, demands, config, launch_inputs, "normal", 0, episode_id=event["id"]
    )
    assert normal is not None and normal["total_gbps"] == 40
    assert event_snapshot is not None and event_snapshot["total_gbps"] == 100
    assert event_snapshot["active_end_at"] == event["end_at"]
    assert (
        failure_snapshot(topology, demands, config, launch_inputs, "normal", 1, episode_id=event["id"])
        is None
    )


def test_launch_crossing_month_boundary_uses_matching_background_and_discards_no_hours():
    config = deepcopy(demo_config())
    config["growth_cases"]["launch-spike"]["episode"]["start_day"] = 31
    topology = two_sites(200)
    demands = (Demand("src", "dst", "software-updates", 20),)
    launch_inputs = options(config, "launch-spike", horizon=2)
    result = calculate_run(topology, demands, config, launch_inputs, {})
    (event,) = result["episodes"]
    assert event["end_at"] == "2027-02-02T09:00:00+00:00"
    segment = failure_snapshot(
        topology, demands, config, launch_inputs, "normal", 1, episode_id=event["id"]
    )
    assert segment is not None
    assert segment["active_start_at"] == "2027-02-01T00:00:00+00:00"
    assert segment["total_gbps"] == pytest.approx(80 * (1.15 ** (1 / 12)))
    assert event["peak_added_gbps"] == pytest.approx(60 * (1.15 ** (1 / 12)))
    shorter = calculate_run(topology, demands, config, options(config, "launch-spike"), {})
    assert shorter["episodes"] == result["episodes"]


def test_launch_distinguishes_reachability_from_policy_excess():
    config = deepcopy(demo_config())
    config["failure_sets"].append(
        {"name": "isolated", "label": "Disconnected", "kind": "explicit", "fail": {"links": ["route"]}}
    )
    topology = two_sites(200)
    demands = (Demand("src", "dst", "software-updates", 20),)
    inputs = options(config, "launch-spike", failures=["isolated"])
    result = calculate_run(topology, demands, config, inputs, {})
    (event,) = result["episodes"]
    assert result["summary"]["stranded_gbps"] == 20
    assert event["worst_failure_id"] == "isolated"
    assert event["capacity_fits"] and not event["reachability_fits"]
    assert event["stranded_gbps"] == 80
    assert event["additional_stranded_gbps"] == 60
    assert event["max_link_risk_gbps"] == 0


def test_request_impact_can_be_limited_to_launch_window_and_has_event_order_by_date():
    config = deepcopy(demo_config())
    topology = two_sites(140)
    demands = (Demand("src", "dst", "software-updates", 20), Demand("src", "dst", "media-streaming", 10))
    launch_inputs = options(config, "launch-spike")
    baseline = calculate_run(topology, demands, config, launch_inputs, {})
    launch_inputs["additional_demand"] = {
        "source": "src",
        "target": "dst",
        "service": "software-updates",
        "extra_gbps": 20,
        "start_month": "2027-01",
    }
    with_request = calculate_run(topology, demands, config, launch_inputs, {})
    assert baseline["episodes"][0]["fits"] and with_request["summary"]["capacity_fits"]
    assert with_request["episodes"][0]["links"][0]["peak_load_gbps"] == 110
    answer = evaluate_request(with_request, baseline)
    assert not answer["fits"]
    (link,) = answer["affected_links"]
    assert link["request_launch_impact"] and not link["request_monthly_impact"]
    assert link["request_peak_additional_risk_gbps"] == pytest.approx(12)
    assert link["order_by"] == "2026-10-15"


def test_driving_service_reflects_growth_even_when_another_service_carries_more_load():
    config = demo_config()
    topology = two_sites()
    demands = (Demand("src", "dst", "software-updates", 60), Demand("src", "dst", "media-streaming", 10))
    inputs = options(config, "streaming-only", horizon=13)
    result = calculate_run(topology, demands, config, inputs, {})
    (link,) = result["links"]
    assert link["required_gbps"] == pytest.approx((60 + 14) / 0.7)
    assert link["driving_service"] == "media-streaming"


def test_comparison_reports_per_link_risk_and_order_date_shift():
    config = deepcopy(demo_config())
    demands = (Demand("src", "dst", "media-streaming", 50),)
    inputs = options(config, "apac-growth", horizon=25)
    before = {"id": "before", **calculate_run(two_sites(100), demands, config, inputs, {})}
    after = {"id": "after", **calculate_run(two_sites(120), demands, config, inputs, {})}
    comparison = compare_runs(after, before)
    (link,) = comparison["links"]
    assert link["before"]["exhaustion_month"] == "2027-11-01"
    assert link["after"]["exhaustion_month"] == "2028-05-01"
    assert link["exhaustion_month_delta"] == 6
    assert link["order_by_month_delta"] == 6
    assert link["traffic_at_risk_gbps"] == pytest.approx(-14)
    assert comparison["summary"]["max_link_risk_gbps"] == pytest.approx(-14)


def test_run_validation_detects_a_lost_transit_flow_despite_matching_headline_totals():
    topology = Topology(
        tuple(Site(site, site, "US") for site in ("a", "b", "c")),
        (Link("ab", "a", "b", 100, 1), Link("bc", "b", "c", 100, 1)),
    )
    intact = simulate(topology, (Demand("a", "c", "media-streaming", 12),))
    validate_simulation(topology, intact)
    changed_link = replace(intact.links["bc"], load_gbps=11, service_loads={"media-streaming": 11})
    corrupted = replace(intact, links={**intact.links, "bc": changed_link})
    with pytest.raises(ValueError, match="Flow conservation failed"):
        validate_simulation(topology, corrupted)
