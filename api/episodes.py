"""Summarize temporary demand stress separately from recurring monthly capacity."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from math import isclose

from planner.engine import Simulation, Topology, plan_capacity_snapshots
from planner.growth import LaunchWindow

EPSILON = 1e-8


@dataclass(frozen=True, slots=True)
class LaunchSnapshot:
    """A segment with matching event and background cases in the same failure order."""

    start_at: datetime
    end_at: datetime
    background: tuple[Simulation, ...]
    cases: tuple[Simulation, ...]


def limit_for(failure_id: str, limits: dict[str, float]) -> float:
    return limits["normal" if failure_id == "normal" else "failure"]


def case_severity(case: Simulation, limits: dict[str, float]) -> tuple[float, float, int, float]:
    """Rank snapshots by stranded demand, largest link excess, breach count, then total demand."""
    limit = limit_for(case.failure_id, limits)
    excess = [link.load_gbps - limit * link.capacity_gbps for link in case.links.values() if link.active]
    return (
        case.stranded_gbps,
        max(0.0, max(excess, default=0.0)),
        sum(amount > EPSILON for amount in excess),
        case.total_gbps,
    )


def launch_report(
    topology: Topology,
    launch: LaunchWindow,
    snapshots: Sequence[LaunchSnapshot],
    policy: dict,
) -> dict:
    limits = policy["util_limit"]
    capacity = plan_capacity_snapshots(
        topology,
        [(snapshot.start_at.date(), snapshot.cases) for snapshot in snapshots],
        normal_limit=limits["normal"],
        failure_limit=limits["failure"],
        upgrade_steps=policy["upgrade_steps"],
        lead_months=policy["lead_months"],
    )
    worst = max(
        (case for snapshot in snapshots for case in snapshot.cases),
        key=lambda case: case_severity(case, limits),
    )
    peak_added = 0.0
    additional_stranded = 0.0
    additional_risk: dict[str, float] = {}
    added_load: dict[str, float] = {}
    peak_loads: dict[str, float] = {}
    first_breach: dict[str, datetime] = {}
    for snapshot in snapshots:
        for event, background in zip(snapshot.cases, snapshot.background, strict=True):
            if event.failure_id != background.failure_id:
                raise ValueError("Launch and background snapshots must use the same failure cases.")
            peak_added = max(peak_added, event.total_gbps - background.total_gbps)
            additional_stranded = max(additional_stranded, event.stranded_gbps - background.stranded_gbps)
            limit = limit_for(event.failure_id, limits)
            for link_id, link in event.links.items():
                if not link.active:
                    continue
                before = background.links[link_id].load_gbps
                ceiling = limit * link.capacity_gbps
                risk = max(0.0, link.load_gbps - ceiling)
                # Deduct policy excess already present in this background case.
                incremental = risk - max(0.0, before - ceiling)
                peak_loads[link_id] = max(link.load_gbps, peak_loads.get(link_id, 0.0))
                added_load[link_id] = max(link.load_gbps - before, added_load.get(link_id, 0.0))
                additional_risk[link_id] = max(incremental, additional_risk.get(link_id, 0.0))
                if risk > 0 and not isclose(link.load_gbps, ceiling, rel_tol=1e-12):
                    first_breach.setdefault(link_id, snapshot.start_at)

    links: list[dict] = []
    for plan in capacity:
        link_id = plan.link_id
        if added_load.get(link_id, 0.0) <= EPSILON and plan.exhaustion_month is None:
            continue
        links.append(
            {
                "link_id": link_id,
                "peak_load_gbps": peak_loads[link_id],
                "peak_utilization": plan.peak_utilization,
                "peak_added_load_gbps": added_load[link_id],
                "utilization_limit": limit_for(plan.driving_failure_id, limits)
                if plan.driving_failure_id
                else None,
                "driving_failure_id": plan.driving_failure_id,
                "traffic_at_risk_gbps": plan.traffic_at_risk_gbps,
                "additional_risk_gbps": additional_risk[link_id],
                "required_gbps": plan.required_gbps,
                "add_gbps": plan.add_gbps,
                "first_breach_at": first_breach[link_id].isoformat() if link_id in first_breach else None,
                "order_by": plan.order_by.isoformat() if plan.order_by else None,
            }
        )
    capacity_fits = all(plan.exhaustion_month is None for plan in capacity)
    reachability_fits = worst.stranded_gbps <= EPSILON
    return {
        "id": launch.id,
        "label": launch.label,
        "service": launch.service,
        "multiplier": launch.multiplier,
        "start_at": launch.start_at.isoformat(),
        "end_at": launch.end_at.isoformat(),
        "duration_hours": int((launch.end_at - launch.start_at).total_seconds() / 3600),
        "fits": capacity_fits and reachability_fits,
        "capacity_fits": capacity_fits,
        "reachability_fits": reachability_fits,
        "worst_failure_id": worst.failure_id,
        "stranded_gbps": worst.stranded_gbps,
        "additional_stranded_gbps": additional_stranded,
        "peak_added_gbps": peak_added,
        "max_link_risk_gbps": max((link["traffic_at_risk_gbps"] for link in links), default=0.0),
        "max_additional_link_risk_gbps": max((link["additional_risk_gbps"] for link in links), default=0.0),
        "overloaded_links": sum(plan.exhaustion_month is not None for plan in capacity),
        "links": links,
    }
