"""Replay a route-aware monitoring and incident workflow on the demo backbone."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from random import Random
from statistics import median
from typing import TypedDict

from gen.demo import build_demo
from planner.engine import Demand, Failure, Link, RoutingPlan, Topology, plan_capacity

from .detector import Event, detect_hot

INTERVAL = timedelta(minutes=5)
START = datetime(2026, 12, 3, 15, tzinfo=UTC)
SAMPLES = 24
HOT_LIMIT = 0.80
FAILURE_LIMIT = 0.90
SERVICE_IMPACT = 0.30
STALE_MINUTES = 15
NORMAL_POLICY = 0.70
MAINTENANCE = ("EU-WEST", 15, 21)
PACIFIC_SURGE = range(7, 14)


class ProbePoint(TypedDict):
    timestamp: str
    p95_ms: float
    max_path_utilization: float | None


class Probe(TypedDict):
    id: str
    service: str
    source: str
    target: str
    route_link_ids: list[str]
    reference_p95_ms: float
    peak_p95_ms: float
    peak_change: float
    points: list[ProbePoint]


class Incident(TypedDict):
    id: str
    group: str
    group_kind: str
    severity: str
    first_seen: str
    last_seen: str
    link_ids: list[str]
    peak_utilization: float
    peak_policy_excess_gbps: float
    correlated_probe_ids: list[str]
    reason: str


class Suppressed(TypedDict):
    group: str
    link_ids: list[str]
    start: str
    end: str
    reason: str


class FailureExposure(TypedDict):
    link_id: str
    failure_group: str
    utilization: float
    stranded_gbps: float
    limit: float


class Runway(TypedDict):
    link_id: str
    exhaustion_month: str | None
    order_by: str | None
    within_90_days: bool
    assumption: str


class Stale(TypedDict):
    link_id: str
    last_seen: str
    age_minutes: int


class Signals(TypedDict):
    failure_exposure: FailureExposure
    runway: Runway
    stale: list[Stale]


class Operations(TypedDict):
    source: str
    as_of: str
    description: str
    incidents: list[Incident]
    suppressed: list[Suppressed]
    probes: list[Probe]
    signals: Signals


@dataclass
class _Window:
    first: int
    last: int
    events: list[Event]


@dataclass(frozen=True)
class _ProbeInput:
    source: str
    target: str
    service: str
    reference_ms: float
    change_ms: float
    change_intervals: range


def _demands_at(base: tuple[Demand, ...], index: int) -> tuple[Demand, ...]:
    if index in PACIFIC_SURGE:
        return (
            *base,
            Demand("SJC", "ICN", "media-streaming", 220),
            Demand("ICN", "SJC", "media-streaming", 280),
        )
    if index in range(MAINTENANCE[1], MAINTENANCE[2]):
        return (
            *base,
            Demand("DUB", "LHR", "backup-sync", 352),
            Demand("LHR", "DUB", "backup-sync", 344),
        )
    return base


def _resource(link: Link) -> tuple[str, str]:
    return ("srlg", link.srlgs[0]) if link.srlgs else ("site", link.source)


def _group_windows(events: Sequence[Event]) -> list[_Window]:
    merged: list[_Window] = []
    for event in sorted(events, key=lambda item: (item.start_index, item.end_index)):
        if merged and event.start_index <= merged[-1].last:
            merged[-1].last = max(merged[-1].last, event.end_index)
            merged[-1].events.append(event)
        else:
            merged.append(_Window(event.start_index, event.end_index, [event]))
    return merged


def _probe(
    plan: RoutingPlan,
    spec: _ProbeInput,
    utilization: dict[str, list[float | None]],
    dates: list[datetime],
) -> Probe:
    route = plan.route(spec.source, spec.target)
    assert route is not None
    links = list(route.fractions)
    pid = f"{spec.service}:{spec.source}:{spec.target}"
    rng = Random(f"operations-app-v1:{pid}")
    values: list[ProbePoint] = []
    for index, date in enumerate(dates):
        counters = [utilization[link_id][index] for link_id in links]
        available = [value for value in counters if value is not None]
        values.append(
            {
                "timestamp": date.isoformat(),
                "p95_ms": round(
                    spec.reference_ms
                    + rng.uniform(-1.5, 1.5)
                    + (spec.change_ms if index in spec.change_intervals else 0),
                    2,
                ),
                "max_path_utilization": max(available)
                if available and len(available) == len(counters)
                else None,
            }
        )
    reference = median(point["p95_ms"] for point in values[:6])
    peak = max(point["p95_ms"] for point in values)
    return {
        "id": pid,
        "service": spec.service,
        "source": spec.source,
        "target": spec.target,
        "route_link_ids": links,
        "reference_p95_ms": reference,
        "peak_p95_ms": peak,
        "peak_change": peak / reference - 1,
        "points": values,
    }


def _incident(
    group_kind: str,
    group: str,
    window: _Window,
    dates: list[datetime],
    counters: dict[str, list[float | None]],
    links: dict[str, Link],
    probes: list[Probe],
) -> Incident:
    relevant = sorted({event.series_id for event in window.events})
    coincident = []
    peaks = []
    for event in window.events:
        updated = range(event.start_index, event.end_index + 1)
        levels = [counters[event.series_id][index] or 0.0 for index in updated]
        peaks.append((max(levels), links[event.series_id].capacity_gbps))
    for probe in probes:
        # Use each hot link's own interval. The merged window can contain gaps for that link.
        if any(
            event.series_id in probe["route_link_ids"]
            and any(
                probe["points"][index]["p95_ms"] > probe["reference_p95_ms"] * (1 + SERVICE_IMPACT)
                for index in range(event.start_index, event.end_index + 1)
            )
            for event in window.events
        ):
            coincident.append(probe["id"])
    return {
        "id": f"{group_kind}:{group}:{dates[window.first].isoformat()}",
        "group": group,
        "group_kind": group_kind,
        "severity": "high" if coincident else "warning",
        "first_seen": dates[window.first].isoformat(),
        "last_seen": dates[window.last].isoformat(),
        "link_ids": relevant,
        "peak_utilization": max(level for level, _ in peaks),
        "peak_policy_excess_gbps": max((level - NORMAL_POLICY) * capacity for level, capacity in peaks),
        "correlated_probe_ids": sorted(coincident),
        "reason": (
            "Link utilization exceeded 80% for three polls and a routed service's p95 rose more than 30% during the same window."
            if coincident
            else "Link utilization exceeded 80% for three consecutive polls."
        ),
    }


def _planning_signals(
    topology: Topology,
    plan: RoutingPlan,
    base: tuple[Demand, ...],
    as_of: datetime,
) -> tuple[FailureExposure, Runway]:
    group = "PAC-2"
    cut = plan.with_failure(Failure("loss-pac-2", disabled_srlgs=frozenset((group,))))
    # Keep the temporary surge for the failure test. The purchasing forecast starts at steady demand.
    stress = cut.simulate(_demands_at(base, PACIFIC_SURGE.start))
    worst = max(
        (item for item in stress.links.values() if item.active), key=lambda item: item.utilization or 0.0
    )
    cases = []
    for month in range(36):
        raised = tuple(replace(demand, gbps=demand.gbps * 1.35 ** (month / 12)) for demand in base)
        cases.append((plan.simulate(raised), cut.simulate(raised)))
    sizing = plan_capacity(
        topology,
        cases,
        start_month=as_of.date().replace(day=1),
        normal_limit=NORMAL_POLICY,
        failure_limit=FAILURE_LIMIT,
    )
    projected = next(entry for entry in sizing if entry.link_id == worst.link_id)
    exhaustion, order_by = projected.exhaustion_month, projected.order_by
    return {
        "link_id": worst.link_id,
        "failure_group": group,
        "utilization": worst.utilization or 0.0,
        "stranded_gbps": stress.stranded_gbps,
        "limit": FAILURE_LIMIT,
    }, {
        "link_id": projected.link_id,
        "exhaustion_month": exhaustion.isoformat() if exhaustion else None,
        "order_by": order_by.isoformat() if order_by else None,
        "within_90_days": exhaustion is not None and (exhaustion - as_of.date()).days <= 90,
        "assumption": "Steady baseline demand grows 35% annually for 36 months, tested with and without PAC-2.",
    }


@lru_cache(maxsize=1)
def demo_operations() -> Operations:
    """Run a reproducible synthetic operations scenario on the portal's route graph."""
    topology, base = build_demo()
    plan = RoutingPlan(topology)
    dates = [START + step * INTERVAL for step in range(SAMPLES)]
    links = {link.id: link for link in topology.links}
    counters: dict[str, list[float | None]] = {link_id: [] for link_id in links}
    rng = Random("operations-link-counters-v1")
    for index in range(SAMPLES):
        snapshot = plan.simulate(_demands_at(base, index))
        for link_id, measurement in snapshot.links.items():
            absent = link_id == "NRT-SIN-F" and index >= SAMPLES - 4
            reading = max(0.0, (measurement.utilization or 0.0) + rng.uniform(-0.006, 0.006))
            counters[link_id].append(None if absent else reading)

    probes = [
        _probe(plan, spec, counters, dates)
        for spec in (
            _ProbeInput("SJC", "ICN", "media-streaming", 78.0, 40.0, PACIFIC_SURGE),
            _ProbeInput("ICN", "SJC", "media-streaming", 82.0, 35.0, PACIFIC_SURGE),
            _ProbeInput("NRT", "SIN", "media-streaming", 53.0, 23.0, PACIFIC_SURGE),
        )
    ]
    groups: dict[tuple[str, str], list[Event]] = defaultdict(list)
    suppressed_links = []
    group_name, begins, ends = MAINTENANCE
    for link_id, values in counters.items():
        kind, group = _resource(links[link_id])
        observed = [value or 0.0 for value in values]
        if group == group_name:
            if detect_hot(link_id, observed[begins:ends], threshold=HOT_LIMIT):
                suppressed_links.append(link_id)
            observed[begins:ends] = [0.0] * (ends - begins)
        groups[kind, group].extend(detect_hot(link_id, observed, threshold=HOT_LIMIT))

    incidents = [
        _incident(kind, group, window, dates, counters, links, probes)
        for (kind, group), events in sorted(groups.items())
        for window in _group_windows(events)
    ]
    as_of = dates[-1]
    stale: list[Stale] = []
    for link_id, values in counters.items():
        available = [index for index, value in enumerate(values) if value is not None]
        if available:
            last_seen = dates[available[-1]]
            age = int((as_of - last_seen).total_seconds() / 60)
            if age > STALE_MINUTES:
                stale.append({"link_id": link_id, "last_seen": last_seen.isoformat(), "age_minutes": age})
    failure_exposure, runway = _planning_signals(topology, plan, base, as_of)
    return {
        "source": "synthetic-route-aware-operations-v1",
        "as_of": as_of.isoformat(),
        "description": (
            "The routing engine places synthetic traffic on actual links in the demo topology. Separate synthetic "
            "latency samples align by timestamp and matched OD paths. Correlation suggests where to investigate."
        ),
        "incidents": incidents,
        "suppressed": [
            {
                "group": group_name,
                "link_ids": sorted(suppressed_links),
                "start": dates[begins].isoformat(),
                "end": dates[ends].isoformat(),
                "reason": "Scheduled maintenance window",
            }
        ],
        "probes": probes,
        "signals": {"failure_exposure": failure_exposure, "runway": runway, "stale": stale},
    }
