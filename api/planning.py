"""Connect branch snapshots and growth assumptions to the routing and sizing engine."""

import hashlib
import json
import os
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import asdict, replace
from datetime import date, datetime
from pathlib import Path

import yaml

from gen.demo import build_demo, demo_policy
from planner.engine import (
    Demand,
    Failure,
    Link,
    Policy,
    RoutingPlan,
    Simulation,
    Site,
    Topology,
    expand_failures,
    plan_capacity,
    validate_simulation,
)
from planner.forecast.sizing import FittedDemandProjection, fitted_projection, fitted_source
from planner.growth import LaunchWindow, launch_window, project_demands

from .episodes import EPSILON, LaunchSnapshot, case_severity, launch_report, limit_for
from .reporting import circuit_procurement, failure_equivalence, group_outages
from .schemas import RunInput, ScenarioEdits

ENGINE_VERSION = "ecmp-v2"
FORECAST_VERSION = "synthetic-growth-v2"
DEMO_CONFIG_PATH = Path(__file__).resolve().parents[1] / "scenarios" / "demo.yaml"


def stable_hash(value: object) -> str:
    canonical = json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def demo_config() -> dict:
    config_path = Path(os.environ.get("BACKBONE_SCENARIO_CONFIG", str(DEMO_CONFIG_PATH)))
    return yaml.safe_load(config_path.read_text(encoding="utf-8"))


def demo_data() -> tuple[Topology, tuple[Demand, ...]]:
    return build_demo()


def routing_policy(config: dict) -> Policy:
    given = config["policy"].get("routing", {})
    defaults = demo_policy()
    restrictions = {
        traffic_class: frozenset(kinds) for traffic_class, kinds in given.get("avoid_kinds", {}).items()
    }
    pins = {
        (pin["source"], pin["target"], pin.get("traffic_class", "default")): tuple(pin["links"])
        for pin in given.get("pinned_paths", [])
    }
    return Policy({**defaults.avoid_kinds, **restrictions}, {**defaults.pinned_paths, **pins})


def topology_data(topology: Topology) -> dict:
    return {
        "sites": [asdict(site) for site in sorted(topology.sites, key=lambda item: item.id)],
        "links": [asdict(link) for link in sorted(topology.links, key=lambda item: item.id)],
    }


def topology_from_data(data: dict) -> Topology:
    return Topology(
        tuple(Site(**site) for site in data["sites"]),
        tuple(Link(**{**link, "srlgs": tuple(link["srlgs"])}) for link in data["links"]),
    )


def topology_view(version: str, data: dict) -> dict:
    fiber_links: dict[str, list[str]] = defaultdict(list)
    for link in data["links"]:
        for group in link["srlgs"]:
            fiber_links[group].append(link["id"])
    return {
        "version": version,
        **data,
        "srlgs": [{"id": group, "links": ids} for group, ids in sorted(fiber_links.items())],
    }


def merge_edits(existing: dict, patch: ScenarioEdits) -> dict:
    merged_links = {link["id"]: link for link in existing["links"]}
    for link in patch.links:
        previous = merged_links.get(link.id, {})
        merged_links[link.id] = {**previous, **link.model_dump(exclude_none=True)}
    return {
        "links": list(merged_links.values()),
        "add_sites": existing["add_sites"] + [site.model_dump() for site in patch.add_sites],
        "add_links": existing["add_links"] + [link.model_dump() for link in patch.add_links],
    }


def edited_topology(base: dict, edits: dict) -> Topology:
    """Materialize a branch from a saved topology and validate references after applying edits."""
    sites = {site["id"]: site for site in base["sites"]}
    links = {link["id"]: link for link in base["links"]}
    for site in edits["add_sites"]:
        if site["id"] in sites:
            raise ValueError(f"Site {site['id']} already exists.")
        sites[site["id"]] = site
    for link in edits["add_links"]:
        if link["id"] in links:
            raise ValueError(f"Link {link['id']} already exists.")
        if link["source"] == link["target"]:
            raise ValueError(f"Link {link['id']} needs two different endpoints.")
        if link["source"] not in sites or link["target"] not in sites:
            raise ValueError(f"Link {link['id']} references an unknown site.")
        links[link["id"]] = link
    for change in edits["links"]:
        if change["id"] not in links:
            raise ValueError(f"Link {change['id']} does not exist.")
        links[change["id"]] = {**links[change["id"]], **change}
    return topology_from_data({"sites": sites.values(), "links": links.values()})


class PlanningOptionError(ValueError):
    """The caller selected an option outside the configured planning catalogue."""


def run_inputs(options: RunInput, config: dict) -> dict:
    if options.growth_case not in config["growth_cases"]:
        raise PlanningOptionError(f"Unknown growth case {options.growth_case!r}.")
    names = {spec["name"] for spec in config["failure_sets"]}
    requested = config["default_failure_sets"] if options.failure_sets is None else options.failure_sets
    unknown = set(requested) - names
    if unknown and options.failure_sets is None:
        raise ValueError("Configured default failure sets are missing from the catalogue.")
    if unknown:
        raise PlanningOptionError(f"Unknown failure sets: {', '.join(sorted(unknown))}.")
    unknown_services = options.service_growth.keys() - config["services"].keys()
    if unknown_services:
        raise PlanningOptionError(
            f"Unknown growth override services: {', '.join(sorted(unknown_services))}."
        )
    percentile = config["growth_cases"][options.growth_case].get("forecast_percentile")
    if percentile is not None:
        fitted_source(percentile)
        if options.service_growth:
            raise PlanningOptionError(
                "Choose a configured growth case to override declared service growth rates."
            )
    start = options.start_month or config["start_month"]
    if start < config["start_month"]:
        raise PlanningOptionError(f"Start month must be {config['start_month']} or later.")
    return {
        "growth_case": options.growth_case,
        "failure_sets": sorted(set(requested)),
        "horizon_months": options.horizon_months or config["default_horizon_months"],
        "start_month": start,
        "service_growth": options.service_growth,
    }


def months_between(first: str, second: str) -> int:
    first_year, first_month = map(int, first.split("-"))
    second_year, second_month = map(int, second.split("-"))
    return (second_year - first_year) * 12 + second_month - first_month


def reporting_month(first: str, offset: int) -> str:
    first_year, first_month = map(int, first.split("-"))
    year, month = divmod(first_year * 12 + first_month - 1 + offset, 12)
    return date(year, month + 1, 1).isoformat()


def failures_for(topology: Topology, config: dict, selected: list[str]) -> tuple[Failure, ...]:
    configured = [
        {key: value for key, value in spec.items() if key != "label"}
        for spec in config["failure_sets"]
        if spec["name"] in selected
    ]
    return (Failure("normal"), *expand_failures(topology, configured))


def provenance_for(
    topology: Topology, version: str, demands: tuple[Demand, ...], config: dict, inputs: dict
) -> dict:
    """Fingerprint the effective inputs used to reuse or reconstruct a planning run."""
    policy = routing_policy(config)
    snapshot = "synthetic-" + stable_hash([asdict(demand) for demand in demands])[:12]
    percentile = config["growth_cases"][inputs["growth_case"]].get("forecast_percentile")
    fitted = fitted_source(percentile) if percentile is not None else None
    version_id = fitted["model_version"] if fitted else FORECAST_VERSION
    fingerprint = {
        "topology_version": version,
        "topology_hash": stable_hash(topology_data(topology)),
        "demand_snapshot": snapshot,
        "forecast_version": version_id,
        "engine_version": ENGINE_VERSION,
        "config": config,
        "policy": {
            "avoid_kinds": {key: sorted(values) for key, values in policy.avoid_kinds.items()},
            "pinned_paths": sorted([key, value] for key, value in policy.pinned_paths.items()),
        },
        "inputs": inputs,
    }
    if fitted is not None:
        fingerprint["fitted_forecast"] = fitted
    return {
        "topology_version": version,
        "topology_hash": fingerprint["topology_hash"],
        "demand_snapshot": snapshot,
        "forecast_version": version_id,
        "engine_version": ENGINE_VERSION,
        "input_hash": stable_hash(fingerprint),
        **({"fitted_forecast": fitted} if fitted is not None else {}),
    }


def _fitted_for(
    demands: tuple[Demand, ...],
    site_regions: Mapping[str, str],
    config: dict,
    inputs: dict,
    *,
    start_offset: int = 0,
    horizon_months: int | None = None,
) -> FittedDemandProjection | None:
    percentile = config["growth_cases"][inputs["growth_case"]].get("forecast_percentile")
    if percentile is None:
        return None
    return fitted_projection(
        demands,
        site_regions,
        config["services"],
        percentile,
        start_month=date.fromisoformat(reporting_month(inputs["start_month"], start_offset)),
        horizon_months=inputs["horizon_months"] if horizon_months is None else horizon_months,
    )


def _monthly_demands(
    demands: tuple[Demand, ...],
    inputs: dict,
    config: dict,
    index: int,
    site_regions: Mapping[str, str],
    launch: LaunchWindow | None = None,
    fitted: FittedDemandProjection | None = None,
) -> tuple[Demand, ...]:
    if fitted is not None:
        month = date.fromisoformat(reporting_month(inputs["start_month"], index))
        planned = fitted.distribute(demands, month)
        if launch is not None:
            planned = tuple(
                replace(demand, gbps=demand.gbps * launch.multiplier)
                if demand.service == launch.service
                else demand
                for demand in planned
            )
    else:
        # A later planning start still compounds from the configured demand seed month.
        start_offset = months_between(config["start_month"], inputs["start_month"])
        months_elapsed = start_offset + index
        case = config["growth_cases"][inputs["growth_case"]]
        factor = case["factor"]
        rates = {service: rate * factor for service, rate in config["services"].items()}
        rates.update(case.get("service_rates", {}))
        rates.update(inputs["service_growth"])
        planned = project_demands(
            demands, rates, case.get("region_rates", {}), site_regions, months_elapsed, launch
        )
    # Add an absolute request after forecasting and any launch multiplier.
    request = inputs.get("additional_demand")
    if request and index >= months_between(inputs["start_month"], request["start_month"]):
        extra = Demand(request["source"], request["target"], request["service"], request["extra_gbps"])
        for offset, demand in enumerate(planned):
            if (demand.source, demand.target, demand.service, demand.traffic_class) == (
                extra.source,
                extra.target,
                extra.service,
                extra.traffic_class,
            ):
                combined = replace(demand, gbps=demand.gbps + extra.gbps)
                return (*planned[:offset], combined, *planned[offset + 1 :])
        return (*planned, extra)
    return planned


def _launch_for(inputs: dict, config: dict) -> LaunchWindow | None:
    spec = config["growth_cases"][inputs["growth_case"]].get("episode")
    if not spec:
        return None
    offset = spec.get("month_offset", 0)
    if type(offset) is not int or offset < 0:
        raise ValueError("A launch month offset must be a nonnegative whole number.")
    if offset >= inputs["horizon_months"]:
        return None
    month = date.fromisoformat(reporting_month(inputs["start_month"], offset))
    return launch_window(spec, month, config["services"])


def _simulate_checked(plan: RoutingPlan, demands: tuple[Demand, ...]) -> Simulation:
    simulation = plan.simulate(demands)
    validate_simulation(plan.topology, simulation)
    return simulation


def _launch_overlap(inputs: dict, launch: LaunchWindow, offset: int) -> tuple[datetime, datetime] | None:
    start = date.fromisoformat(reporting_month(inputs["start_month"], offset))
    end = date.fromisoformat(reporting_month(inputs["start_month"], offset + 1))
    return launch.overlap(start, end)


def _launch_snapshots(
    launch: LaunchWindow,
    plans: tuple[RoutingPlan, ...],
    monthly_cases: list[tuple[Simulation, ...]],
    demands: tuple[Demand, ...],
    inputs: dict,
    config: dict,
    site_regions: Mapping[str, str],
    fitted: FittedDemandProjection | None,
) -> list[LaunchSnapshot]:
    """Cut the launch at month boundaries to pair every segment with its own background."""
    snapshots = []
    offset = months_between(inputs["start_month"], launch.start_at.strftime("%Y-%m"))
    while (segment := _launch_overlap(inputs, launch, offset)) is not None:
        current_projection = fitted
        if offset < len(monthly_cases):
            background = monthly_cases[offset]
        else:
            # Finish the event when it starts in the last forecast month and crosses into the next.
            if fitted is not None:
                current_projection = _fitted_for(
                    demands, site_regions, config, inputs, start_offset=offset, horizon_months=1
                )
            base_demand = _monthly_demands(
                demands, inputs, config, offset, site_regions, fitted=current_projection
            )
            background = tuple(_simulate_checked(plan, base_demand) for plan in plans)
        event_demand = _monthly_demands(
            demands, inputs, config, offset, site_regions, launch, current_projection
        )
        snapshots.append(
            LaunchSnapshot(
                *segment, background, tuple(_simulate_checked(plan, event_demand) for plan in plans)
            )
        )
        offset += 1
    return snapshots


def _pair_rows(last_cases: tuple) -> list[dict]:
    """Use final-month reachability first, then the largest stretch against normal operation."""
    normal = {
        (pair.source, pair.target, pair.service, pair.traffic_class): pair.latency_ms
        for pair in last_cases[0].pairs
    }
    selected: dict[tuple[str, str, str, str], dict] = {}
    for case in last_cases:
        for pair in case.pairs:
            key = pair.source, pair.target, pair.service, pair.traffic_class
            normal_latency = normal.get(key)
            stretch = (
                pair.latency_ms / normal_latency if pair.latency_ms is not None and normal_latency else None
            )
            row = {
                **asdict(pair),
                "normal_latency_ms": normal_latency,
                "latency_stretch": stretch,
                "failure_id": case.failure_id,
            }
            previous = selected.get(key)
            if not previous or (pair.stranded_gbps, stretch or 0) > (
                previous["stranded_gbps"],
                previous["latency_stretch"] or 0,
            ):
                selected[key] = row
    return sorted(
        selected.values(),
        key=lambda row: (
            -row["stranded_gbps"],
            -(row["latency_stretch"] or 0),
            row["source"],
            row["target"],
            row["service"],
        ),
    )


def _quarterly_rollup(links: list[dict]) -> list[dict]:
    totals: dict[str, float] = defaultdict(float)
    for link in links:
        if link["order_by"] and link["add_gbps"]:
            month = date.fromisoformat(link["order_by"])
            totals[f"{month.year}-Q{(month.month - 1) // 3 + 1}"] += link["add_gbps"]
    return [{"quarter": quarter, "add_gbps": total} for quarter, total in sorted(totals.items())]


def _request_impact(
    plans: tuple[RoutingPlan, ...],
    cases: list[tuple[Simulation, ...]],
    inputs: dict,
    limits: dict[str, float],
    launch_snapshots: list[LaunchSnapshot],
) -> dict:
    request = inputs.get("additional_demand")
    if not request:
        return {}
    start = months_between(inputs["start_month"], request["start_month"])
    snapshots = [
        (reporting_month(inputs["start_month"], offset), month, "monthly")
        for offset, month in enumerate(cases[start:], start=start)
    ]
    snapshots.extend(
        (snapshot.start_at.date().isoformat(), snapshot.cases, "launch")
        for snapshot in launch_snapshots
        if snapshot.start_at.strftime("%Y-%m") >= request["start_month"]
    )
    affected: dict[str, dict] = {}
    additional_stranded = 0.0
    for index, plan in enumerate(plans):
        route = plan.route(request["source"], request["target"])
        if route is None:
            additional_stranded = request["extra_gbps"]
            continue
        for impact_date, snapshot, scope in snapshots:
            case = snapshot[index]
            limit = limit_for(case.failure_id, limits)
            for link_id, fraction in route.fractions.items():
                link = case.links[link_id]
                risk = link.load_gbps - limit * link.capacity_gbps
                # Attribute at most the request's routed share to an existing or new breach.
                additional_risk = min(risk, fraction * request["extra_gbps"])
                if additional_risk <= EPSILON:
                    continue
                impact = affected.setdefault(
                    link_id,
                    {
                        "request_first_impact_month": impact_date[:7] + "-01",
                        "request_peak_additional_risk_gbps": 0.0,
                        "request_monthly_impact": False,
                        "request_launch_impact": False,
                    },
                )
                impact["request_first_impact_month"] = min(
                    impact["request_first_impact_month"], impact_date[:7] + "-01"
                )
                impact["request_peak_additional_risk_gbps"] = max(
                    impact["request_peak_additional_risk_gbps"], additional_risk
                )
                impact[f"request_{scope}_impact"] = True
    return {"affected": affected, "additional_stranded_gbps": additional_stranded}


def calculate_run(
    topology: Topology,
    demands: tuple[Demand, ...],
    config: dict,
    inputs: dict,
    provenance: dict,
    *,
    on_progress: Callable[[float], None] | None = None,
) -> dict:
    """Route dated demand snapshots, then produce link recommendations and case summaries."""
    failures = failures_for(topology, config, inputs["failure_sets"])
    policy = routing_policy(config)
    normal = RoutingPlan(topology, failures[0], policy)
    outage_groups = group_outages(normal.with_failure(failure) for failure in failures[1:])
    # Keep named aliases selectable for replay but simulate each distinct outage once per month.
    prepared = (normal, *(group[0] for group in outage_groups))
    monthly_cases = []
    site_regions = {site.id: site.region for site in topology.sites}
    fitted = _fitted_for(demands, site_regions, config, inputs)
    # Reuse a case's forwarding fractions as demand grows across monthly snapshots.
    for index in range(inputs["horizon_months"]):
        demand = _monthly_demands(demands, inputs, config, index, site_regions, fitted=fitted)
        monthly_cases.append(tuple(_simulate_checked(plan, demand) for plan in prepared))
        if on_progress is not None:
            on_progress((index + 1) / (inputs["horizon_months"] + 1))

    limits = config["policy"]["util_limit"]
    plans = plan_capacity(
        topology,
        monthly_cases,
        start_month=date.fromisoformat(inputs["start_month"] + "-01"),
        normal_limit=limits["normal"],
        failure_limit=limits["failure"],
        upgrade_steps=config["policy"]["upgrade_steps"],
        lead_months=config["policy"]["lead_months"],
    )
    driving_index, maximum = max(
        ((index, case) for index, month in enumerate(monthly_cases) for case in month),
        key=lambda item: case_severity(item[1], limits),
    )
    link_rows = []
    for plan in plans:
        row = asdict(plan)
        for field in ("driving_month", "exhaustion_month", "order_by"):
            row[field] = row[field].isoformat() if row[field] is not None else None
        link_rows.append(row)

    labels = {spec["name"]: spec["label"] for spec in config["failure_sets"]}
    failure_labels = [{"id": "normal", "label": "Normal operation"}]
    for failure in failures[1:]:
        name, _, subject = failure.id.partition(":")
        label = labels.get(name, name)
        failure_labels.append({"id": failure.id, "label": f"{label} · {subject}" if subject else label})

    launch = _launch_for(inputs, config)
    launch_snapshots = (
        _launch_snapshots(launch, prepared, monthly_cases, demands, inputs, config, site_regions, fitted)
        if launch is not None
        else []
    )
    episodes = (
        [launch_report(topology, launch, launch_snapshots, config["policy"])] if launch is not None else []
    )
    return {
        "status": "completed",
        "progress": 1.0,
        "growth_case": inputs["growth_case"],
        "failure_sets": inputs["failure_sets"],
        "horizon_months": inputs["horizon_months"],
        "start_month": inputs["start_month"],
        "provenance": provenance,
        "summary": {
            "demand_gbps": maximum.total_gbps,
            "delivered_gbps": maximum.delivered_gbps,
            "stranded_gbps": maximum.stranded_gbps,
            "max_link_risk_gbps": max((link["traffic_at_risk_gbps"] for link in link_rows), default=0.0),
            "capacity_fits": all(link["exhaustion_month"] is None for link in link_rows),
            "reachability_fits": maximum.stranded_gbps <= EPSILON,
            "overloaded_links": sum(link["exhaustion_month"] is not None for link in link_rows),
            "recommended_links": sum(link["add_gbps"] > 0 for link in link_rows),
            "total_upgrade_gbps": sum(link["add_gbps"] for link in link_rows),
            "driving_failure_id": maximum.failure_id,
            "driving_month": reporting_month(inputs["start_month"], driving_index),
            "failure_count": len(failures) - 1,
        },
        "links": link_rows,
        "pairs": _pair_rows(monthly_cases[-1]),
        "failures": failure_labels,
        "inputs": inputs,
        "quarterly_upgrades": _quarterly_rollup(link_rows),
        "circuit_procurement": circuit_procurement(topology, link_rows),
        "failure_equivalence": failure_equivalence(outage_groups),
        "episodes": episodes,
        **({"demand_forecast": fitted.metadata} if fitted is not None else {}),
        "request_impact": _request_impact(prepared, monthly_cases, inputs, limits, launch_snapshots),
    }


def failure_snapshot(
    topology: Topology,
    demands: tuple[Demand, ...],
    config: dict,
    inputs: dict,
    failure_id: str,
    offset: int,
    *,
    episode_id: str | None = None,
) -> dict | None:
    """Reconstruct one month's directed loads for a saved failure or launch segment."""
    failures = failures_for(topology, config, inputs["failure_sets"])
    chosen = next((failure for failure in failures if failure.id == failure_id), None)
    if chosen is None:
        return None
    launch = None
    event_fields = {}
    if episode_id is not None:
        launch = _launch_for(inputs, config)
        if launch is None or launch.id != episode_id:
            return None
        segment = _launch_overlap(inputs, launch, offset)
        if segment is None:
            return None
        event_fields = {
            "episode_id": launch.id,
            "active_start_at": segment[0].isoformat(),
            "active_end_at": segment[1].isoformat(),
        }
    site_regions = {site.id: site.region for site in topology.sites}
    fitted = _fitted_for(demands, site_regions, config, inputs, start_offset=offset, horizon_months=1)
    routed = _simulate_checked(
        RoutingPlan(topology, chosen, routing_policy(config)),
        _monthly_demands(demands, inputs, config, offset, site_regions, launch, fitted),
    )
    limit = limit_for(failure_id, config["policy"]["util_limit"])
    return {
        **asdict(routed),
        "month": reporting_month(inputs["start_month"], offset),
        "utilization_limit": limit,
        **event_fields,
    }


def compare_runs(current: dict, baseline: dict) -> dict:
    """Report current-minus-baseline deltas and preserve both records for changed links."""
    keys = (
        "stranded_gbps",
        "overloaded_links",
        "recommended_links",
        "total_upgrade_gbps",
        "max_link_risk_gbps",
    )
    link_fields = ("capacity_gbps", "peak_utilization", "add_gbps", "required_gbps", "traffic_at_risk_gbps")
    current_links = {link["link_id"]: link for link in current["links"]}
    baseline_links = {link["link_id"]: link for link in baseline["links"]}
    diffs = []
    for link_id in sorted(current_links.keys() | baseline_links.keys()):
        before = baseline_links.get(link_id)
        after = current_links.get(link_id)
        differences = {
            field: ((after or {}).get(field) or 0) - ((before or {}).get(field) or 0)
            for field in link_fields
        }
        reference = after or before
        assert reference is not None
        drivers = ("driving_failure_id", "driving_month", "driving_service", "exhaustion_month", "order_by")
        if before and after and all(abs(value) <= EPSILON for value in differences.values()):
            if all(after.get(field) == before.get(field) for field in drivers):
                continue
        date_deltas = {}
        for field, name in (
            ("exhaustion_month", "exhaustion_month_delta"),
            ("order_by", "order_by_month_delta"),
        ):
            start = (before or {}).get(field)
            end = (after or {}).get(field)
            date_deltas[name] = months_between(start[:7], end[:7]) if start and end else None
        diffs.append(
            {
                "link_id": link_id,
                "change": "added" if before is None else "removed" if after is None else "changed",
                **differences,
                **{field: reference.get(field) for field in drivers},
                **date_deltas,
                "before": before,
                "after": after,
            }
        )
    return {
        "run_id": current["id"],
        "against_id": baseline["id"],
        "summary": {
            field: current["summary"].get(field, 0) - baseline["summary"].get(field, 0) for field in keys
        },
        "links": diffs,
        "episodes": _compare_episodes(current, baseline),
    }


def _compare_episodes(current: dict, baseline: dict) -> list[dict]:
    current_episodes = {episode["id"]: episode for episode in current.get("episodes", ())}
    baseline_episodes = {episode["id"]: episode for episode in baseline.get("episodes", ())}
    changes = []
    for episode_id in sorted(current_episodes.keys() | baseline_episodes.keys()):
        before, after = baseline_episodes.get(episode_id), current_episodes.get(episode_id)
        if before == after:
            continue
        changes.append(
            {
                "id": episode_id,
                "before": before,
                "after": after,
                "overloaded_links_delta": (after or {}).get("overloaded_links", 0)
                - (before or {}).get("overloaded_links", 0),
                "max_link_risk_gbps_delta": (after or {}).get("max_link_risk_gbps", 0.0)
                - (before or {}).get("max_link_risk_gbps", 0.0),
                "stranded_gbps_delta": (after or {}).get("stranded_gbps", 0.0)
                - (before or {}).get("stranded_gbps", 0.0),
            }
        )
    return changes


def evaluate_request(current: dict, baseline: dict) -> dict:
    impact = current["request_impact"]
    affected = impact["affected"]
    launch_links = {
        link["link_id"]: link for episode in current.get("episodes", ()) for link in episode["links"]
    }
    affected_links = []
    for link in current["links"]:
        impact_link = affected.get(link["link_id"])
        if impact_link is None:
            continue
        launch_link = (
            launch_links.get(link["link_id"], {}) if impact_link.get("request_launch_impact") else {}
        )
        monthly_link = link if impact_link.get("request_monthly_impact", True) else {}
        deadlines = [case["order_by"] for case in (monthly_link, launch_link) if case.get("order_by")]
        affected_links.append(
            {
                **link,
                **impact_link,
                "order_by": min(deadlines, default=None),
                "add_gbps": max(monthly_link.get("add_gbps", 0.0), launch_link.get("add_gbps", 0.0)),
            }
        )
    affected_links.sort(
        key=lambda link: (
            link["order_by"] or date.max.isoformat(),
            -link["request_peak_additional_risk_gbps"],
            link["link_id"],
        )
    )
    extra_stranded = impact["additional_stranded_gbps"]
    fits = not affected_links and extra_stranded <= EPSILON
    baseline_had_risk = (
        baseline["summary"]["overloaded_links"]
        or baseline["summary"]["stranded_gbps"] > EPSILON
        or any(not episode["fits"] for episode in baseline.get("episodes", ()))
    )
    if fits and baseline_had_risk:
        explanation = (
            "The request adds no capacity or reachability issue. Existing baseline risks still apply."
        )
    elif fits:
        explanation = "The added demand fits within the selected routing and failure limits."
    elif extra_stranded > EPSILON:
        explanation = "At least one selected failure leaves some added traffic without a route. Check path diversity before sizing capacity."
    else:
        explanation = "Added demand brings forward or worsens a link planning-limit breach. Review the affected links and their order-by dates."
    return {
        "fits": fits,
        "affected_links": affected_links,
        "additional_stranded_gbps": max(0.0, extra_stranded),
        "explanation": explanation,
    }
