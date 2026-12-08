"""Compare planning-engine link loads with a declared reference on aligned traffic."""

from __future__ import annotations

import csv
import hashlib
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import fsum, isclose, isfinite
from pathlib import Path
from statistics import median
from typing import Literal, TypedDict

from planner.engine.models import Demand, Failure, Link, Simulation, Site, Topology
from planner.engine.routing import RoutingPlan

from .counters import CounterPoll, clean_counters
from .traffic import TrafficSample, read_abilene_week

ARCHIVE = "https://www.cs.utexas.edu/~yzhang/research/AbileneTM/"
PAPER = "https://www.usenix.org/legacy/event/imc05/tech/full_papers/zhang/zhang_html/paper.html"
ARCHIVE_CLOCK_BASIS = "Published week date and five-minute row order, represented on a nominal UTC clock."
ARCHIVE_WEEK_START = datetime(2004, 3, 1, tzinfo=UTC)
ABSLINK_TOLERANCE = 1e-12
Pair = tuple[str, str]


class Provenance(TypedDict):
    label: str
    url: str
    role: str


class ReplaySample(TypedDict):
    start: str
    end: str
    interval_minutes: int
    intervals: int
    archive_intervals: int
    sites: int
    directed_links: int
    traffic_gbps: float
    clock_basis: str


class ReplayMetrics(TypedDict):
    median_absolute_error_gbps: float
    median_relative_error: float | None
    wape: float | None
    total_stranded_gbps: float
    matched_routes: int | None
    compared_routes: int | None


class ReplayRow(TypedDict):
    link_id: str
    source: str
    target: str
    modeled_gbps: float
    reference_gbps: float
    relative_error: float | None


class OutageLink(TypedDict):
    link_id: str
    source: str
    target: str
    baseline_gbps: float
    outage_gbps: float
    delta_gbps: float


class OutageRoute(TypedDict):
    source: str
    target: str
    demand_gbps: float
    before_links: list[str]
    after_links: list[str]


class ModeledOutage(TypedDict):
    label: str
    description: str
    failed_directions: list[OutageLink]
    shifted_links: list[OutageLink]
    example: OutageRoute | None
    stranded_gbps: float
    changed_routes: int
    compared_routes: int


class ReplayReport(TypedDict):
    source: str
    mode: Literal["routing-reconstruction", "independent-counters"]
    independent_link_measurements: bool
    summary: str
    provenance: list[Provenance]
    sample: ReplaySample
    metrics: ReplayMetrics
    rows: list[ReplayRow]
    modeled_outage: ModeledOutage | None
    inputs_sha256: dict[str, str]


@dataclass(frozen=True)
class LinkRate:
    timestamp: datetime
    link_id: str
    gbps: float

    def __post_init__(self) -> None:
        if self.timestamp.utcoffset() is None or not self.link_id:
            raise ValueError("Counter rates require a timezone and link ID")
        if not isfinite(self.gbps) or self.gbps < 0:
            raise ValueError("Counter rate must be finite and nonnegative")


def _document_rows(path: Path) -> Iterator[list[str]]:
    with path.open(encoding="ascii") as stream:
        for row in stream:
            fields = row.split()
            if fields and not fields[0].startswith("#"):
                yield fields


def _archive_key(value: str) -> Pair:
    left, right = value.split(",")
    return left, right


def _indexed_pairs(path: Path) -> tuple[Pair, ...]:
    entries = {}
    for pair, index in _document_rows(path):
        position = int(index)
        if position in entries:
            raise ValueError("Archive demand indexes must be unique")
        entries[position] = _archive_key(pair)
    if sorted(entries) != list(range(1, 145)) or len(set(entries.values())) != 144:
        raise ValueError("Archive demands must contain all 144 indexed pairs")
    return tuple(pair for _, pair in sorted(entries.items()))


def _archive_topology(path: Path) -> Topology:
    sites, links = [], []
    section = ""
    for fields in _document_rows(path):
        if fields in (["router"], ["link"]):
            section = fields[0]
        elif section == "router":
            site, city, lat, lon = fields
            sites.append(Site(site, city.replace("_", " "), "US", float(lat), float(lon)))
        elif section == "link":
            source, target, capacity_kbps, cost = fields
            links.append(
                Link(f"{source},{target}", source, target, float(capacity_kbps) / 1e6, float(cost))
            )
        else:
            raise ValueError("Archive topology requires a site or link section")
    return Topology(tuple(sites), tuple(links))


def _archive_fractions(
    links_path: Path,
    matrix_path: Path,
    topology: Topology,
    pairs: Sequence[Pair],
) -> dict[Pair, dict[str, float]]:
    link_indexes: dict[int, tuple[str, int]] = {}
    for link, index, kind_text in _document_rows(links_path):
        position = int(index)
        if position in link_indexes:
            raise ValueError("Archive link indexes must be unique")
        link_indexes[position] = (link, int(kind_text))
    internal_link_ids = {link for link, kind in link_indexes.values() if kind == 0}
    if internal_link_ids != {link.id for link in topology.links}:
        raise ValueError("Archive topology and link indexes disagree")

    reference: dict[Pair, dict[str, float]] = defaultdict(dict)
    for link, demand, link_index, pair_index, fraction in _document_rows(matrix_path):
        indexed_link, kind = link_indexes[int(link_index)]
        position = int(pair_index)
        if not 1 <= position <= len(pairs):
            raise ValueError("Archive routing matrix has an invalid demand index")
        pair = pairs[position - 1]
        if indexed_link != link or pair != _archive_key(demand):
            raise ValueError("Archive routing matrix and reference indexes disagree")
        share = float(fraction)
        if not isfinite(share) or not 0 <= share <= 1:
            raise ValueError("Archive routing fractions must be between zero and one")
        if kind != 0:
            continue
        if link in reference[pair]:
            raise ValueError("Duplicate archive fraction for a pair and link")
        if share:
            reference[pair][link] = share
    expected = {(source, target) for source, target in pairs if source != target}
    if reference.keys() != expected:
        raise ValueError("Archive routing matrix must cover every inter-router pair")
    return dict(reference)


def _rate_rows(samples: Iterable[TrafficSample]) -> dict[datetime, dict[tuple[str, str, str], float]]:
    observations: dict[datetime, dict[tuple[str, str, str], float]] = defaultdict(dict)
    for sample in samples:
        time = sample.timestamp.astimezone(UTC)
        key = (sample.source, sample.destination, sample.service)
        if key in observations[time]:
            raise ValueError(f"Duplicate demand at {time.isoformat()} for {key}")
        observations[time][key] = sample.gbps
    if not observations:
        raise ValueError("Replay requires observed demand")
    return dict(observations)


def _cadence(times: Sequence[datetime], interval_minutes: int) -> None:
    interval = timedelta(minutes=interval_minutes)
    if not times or interval_minutes <= 0:
        raise ValueError("Replay needs an interval and timestamps")
    if any(right - left != interval for left, right in zip(times, times[1:])):
        raise ValueError("Replay timestamps must be complete and regularly spaced")


def _demand_average(
    observations: Mapping[datetime, Mapping[tuple[str, str, str], float]],
    times: Sequence[datetime],
) -> list[Demand]:
    aligned_rates: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for timestamp in times:
        for key, value in observations[timestamp].items():
            if key[0] != key[1]:
                aligned_rates[key].append(value)
    return [
        Demand(source, target, service, fsum(rates) / len(times))
        for (source, target, service), rates in sorted(aligned_rates.items())
    ]


def _comparison(
    topology: Topology,
    modeled: Mapping[str, float],
    reference: Mapping[str, float],
    *,
    stranded: float,
    matched_routes: int | None = None,
    compared_routes: int | None = None,
) -> tuple[list[ReplayRow], ReplayMetrics]:
    rows: list[ReplayRow] = []
    absolute, relative, reference_values = [], [], []
    for link in topology.links:
        if not link.enabled:
            continue
        expected, prediction = reference[link.id], modeled[link.id]
        deviation = abs(prediction - expected)
        if deviation < ABSLINK_TOLERANCE:
            deviation = 0.0
        relative_error = deviation / expected if expected > 0 else None
        rows.append(
            {
                "link_id": link.id,
                "source": link.source,
                "target": link.target,
                "modeled_gbps": prediction,
                "reference_gbps": expected,
                "relative_error": relative_error,
            }
        )
        absolute.append(deviation)
        if relative_error is not None:
            relative.append(relative_error)
        reference_values.append(expected)
    total_reference = fsum(reference_values)
    return rows, {
        "median_absolute_error_gbps": median(absolute),
        "median_relative_error": median(relative) if relative else None,
        "wape": fsum(absolute) / total_reference if total_reference else None,
        "total_stranded_gbps": stranded,
        "matched_routes": matched_routes,
        "compared_routes": compared_routes,
    }


def _sample(
    topology: Topology,
    times: Sequence[datetime],
    interval_minutes: int,
    archive_intervals: int,
    traffic_gbps: float,
    clock_basis: str,
) -> ReplaySample:
    return {
        "start": times[0].isoformat(),
        "end": (times[-1] + timedelta(minutes=interval_minutes)).isoformat(),
        "interval_minutes": interval_minutes,
        "intervals": len(times),
        "archive_intervals": archive_intervals,
        "sites": len(topology.sites),
        "directed_links": sum(link.enabled for link in topology.links),
        "traffic_gbps": traffic_gbps,
        "clock_basis": clock_basis,
    }


def _hashes(paths: Iterable[Path]) -> dict[str, str]:
    results = {}
    for path in paths:
        with path.open("rb") as stream:
            results[path.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return results


def _modeled_cut(
    topology: Topology, plan: RoutingPlan, demand: list[Demand], before: Simulation
) -> ModeledOutage:
    busiest = max(topology.links, key=lambda link: before.links[link.id].load_gbps)
    endpoints = {busiest.source, busiest.target}
    failed = frozenset(link.id for link in topology.links if {link.source, link.target} == endpoints)
    cut_plan = plan.with_failure(Failure("archive-busiest-circuit-cut", disabled_links=failed))
    cut = cut_plan.simulate(demand)

    shifts: list[OutageLink] = []
    for link in topology.links:
        baseline = before.links[link.id].load_gbps
        outage = cut.links[link.id].load_gbps
        shifts.append(
            {
                "link_id": link.id,
                "source": link.source,
                "target": link.target,
                "baseline_gbps": baseline,
                "outage_gbps": outage,
                "delta_gbps": outage - baseline,
            }
        )

    changed: list[OutageRoute] = []
    for flow in demand:
        previous = plan.route(flow.source, flow.target)
        next_route = cut_plan.route(flow.source, flow.target)
        if previous == next_route:
            continue
        changed.append(
            {
                "source": flow.source,
                "target": flow.target,
                "demand_gbps": flow.gbps,
                "before_links": list(previous.fractions) if previous else [],
                "after_links": list(next_route.fractions) if next_route else [],
            }
        )
    sites = {site.id: site.name for site in topology.sites}
    gaining = [
        row for row in shifts if row["link_id"] not in failed and row["delta_gbps"] > ABSLINK_TOLERANCE
    ]
    return {
        "label": f"{sites[busiest.source]}–{sites[busiest.target]} circuit loss",
        "description": (
            "Model both directions of the busiest circuit going down. The observed busy-hour demand is held "
            "fixed so the results show traffic redistribution attributable to the simulated cut."
        ),
        "failed_directions": [row for row in shifts if row["link_id"] in failed],
        "shifted_links": sorted(gaining, key=lambda row: -row["delta_gbps"])[:6],
        "example": max(changed, key=lambda row: row["demand_gbps"]) if changed else None,
        "stranded_gbps": cut.stranded_gbps,
        "changed_routes": len(changed),
        "compared_routes": len(demand),
    }


def replay_abilene(archive_dir: Path) -> ReplayReport:
    """Rebuild a real-data busy hour against the original published routing fractions."""
    inputs = [archive_dir / name for name in ("X01.gz", "demands", "links", "A", "topo-2003-04-10.txt")]
    week_path, demands_path, links_path, matrix_path, topology_path = inputs
    pairs = _indexed_pairs(demands_path)
    topology = _archive_topology(topology_path)
    plan = RoutingPlan(topology)
    reference_fractions = _archive_fractions(links_path, matrix_path, topology, pairs)
    observations = _rate_rows(read_abilene_week(week_path, ARCHIVE_WEEK_START, pairs))
    times = sorted(observations)
    _cadence(times, 5)
    if len(times) != 2016 or any(len(row) != len(pairs) for row in observations.values()):
        raise ValueError("The original archive week must have 2,016 complete demand snapshots")

    network_rates = {
        timestamp: fsum(rate for (source, target, _), rate in matrix.items() if source != target)
        for timestamp, matrix in observations.items()
    }
    hour = max(
        (times[start : start + 12] for start in range(0, len(times), 12)),
        key=lambda window: fsum(network_rates[timestamp] for timestamp in window),
    )
    demand = _demand_average(observations, hour)
    simulation = plan.simulate(demand)
    # Both calculations use the same demand. The reference fractions come from archive A.
    expected_load: dict[str, list[float]] = defaultdict(list)
    for entry in demand:
        for link_id, fraction in reference_fractions[entry.source, entry.target].items():
            expected_load[link_id].append(entry.gbps * fraction)
    modeled = {key: result.load_gbps for key, result in simulation.links.items()}
    reference = {link.id: fsum(expected_load[link.id]) for link in topology.links}
    same = 0
    for (source, target), published in reference_fractions.items():
        route = plan.route(source, target)
        if (
            route is not None
            and route.fractions.keys() == published.keys()
            and all(
                isclose(route.fractions[key], share, abs_tol=ABSLINK_TOLERANCE)
                for key, share in published.items()
            )
        ):
            same += 1
    rows, metrics = _comparison(
        topology,
        modeled,
        reference,
        stranded=simulation.stranded_gbps,
        matched_routes=same,
        compared_routes=len(reference_fractions),
    )
    return {
        "source": "Internet2 Abilene 2004",
        "mode": "routing-reconstruction",
        "independent_link_measurements": False,
        "summary": (
            "Real sampled-flow demand is replayed over published static OSPF weights. The reference is the "
            "archival routing matrix applied to the same demand. Agreement validates the routing reconstruction "
            "against that archive. Independent interface measurements are unavailable for this replay."
        ),
        "provenance": [
            {
                "label": "UT Austin Abilene archive",
                "url": ARCHIVE,
                "role": "Original X01 OD traffic, demand and link indexes, static topology and routing matrix",
            },
            {
                "label": "Archive format and collection notes",
                "url": ARCHIVE + "readme.txt",
                "role": "Five-minute bins, sampling-adjusted unit conversion and week dating",
            },
            {
                "label": "Anomography, USENIX IMC 2005",
                "url": PAPER,
                "role": "Measurement methodology and limits of reconstructed link loads",
            },
        ],
        "sample": _sample(topology, hour, 5, len(times), simulation.total_gbps, ARCHIVE_CLOCK_BASIS),
        "metrics": metrics,
        "rows": rows,
        "modeled_outage": _modeled_cut(topology, plan, demand, simulation),
        "inputs_sha256": _hashes(inputs),
    }


def read_link_counter_csv(path: Path, interval_minutes: int, width_bits: int = 64) -> Iterator[LinkRate]:
    """Read interval-start link rates or derive them from interval-end octet polls."""
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = set(reader.fieldnames or ())
        if not {"timestamp", "link_id"} <= fields or len({"gbps", "octets"} & fields) != 1:
            raise ValueError("Counter CSV requires timestamp, link_id and exactly one of gbps or octets")
        if "gbps" in fields:
            for row in reader:
                yield LinkRate(datetime.fromisoformat(row["timestamp"]), row["link_id"], float(row["gbps"]))
            return
        polls: dict[str, list[CounterPoll]] = defaultdict(list)
        for row in reader:
            flag = (row.get("discontinuity") or "").lower()
            if flag not in {"true", "false", "1", "0", ""}:
                raise ValueError("Counter discontinuity must be true, false, 1 or 0")
            polls[row["link_id"]].append(
                CounterPoll(
                    datetime.fromisoformat(row["timestamp"]), int(row["octets"]), flag in {"true", "1"}
                )
            )
    for link_id, observations in polls.items():
        poll_times = sorted({poll.timestamp for poll in observations})
        _cadence(poll_times, interval_minutes)
        result = clean_counters(observations, period_minutes=interval_minutes, width_bits=width_bits)
        for timestamp, rate in result.rates:
            # A delta ending at this poll belongs to the demand bin that began one interval earlier.
            yield LinkRate(timestamp - timedelta(minutes=interval_minutes), link_id, rate)


def replay_independent(
    topology: Topology,
    samples: Iterable[TrafficSample],
    measurements: Iterable[LinkRate],
    *,
    interval_minutes: int,
    source: str,
    provenance: list[Provenance],
) -> ReplayReport:
    """Score aligned planning estimates against caller-supplied interface measurements."""
    if not source.strip() or not provenance:
        raise ValueError("Describe the separate measurement and demand sources")
    observations = _rate_rows(samples)
    times = sorted(observations)
    _cadence(times, interval_minutes)
    measured: dict[tuple[datetime, str], float] = {}
    active = {link.id for link in topology.links if link.enabled}
    if not active:
        raise ValueError("A measured replay requires enabled links")
    for item in measurements:
        time = item.timestamp.astimezone(UTC)
        key = (time, item.link_id)
        if key in measured:
            raise ValueError(f"Duplicate counter rate: {key}")
        if item.link_id not in active:
            raise ValueError(f"Counter measurement refers to an inactive or unknown link: {item.link_id}")
        measured[key] = item.gbps

    reference = {}
    for link in sorted(active):
        values = []
        for time in times:
            if (key := (time, link)) not in measured:
                raise ValueError(f"Missing aligned counter for {link} at {time.isoformat()}")
            values.append(measured[key])
        reference[link] = fsum(values) / len(times)
    simulation = RoutingPlan(topology).simulate(_demand_average(observations, times))
    rows, metrics = _comparison(
        topology,
        {key: value.load_gbps for key, value in simulation.links.items()},
        reference,
        stranded=simulation.stranded_gbps,
    )
    return {
        "source": source,
        "mode": "independent-counters",
        "independent_link_measurements": True,
        "summary": "Engine-predicted mean link loads are compared with separately supplied interface rates.",
        "provenance": provenance,
        "sample": _sample(
            topology, times, interval_minutes, len(times), simulation.total_gbps, "Input UTC timestamps"
        ),
        "metrics": metrics,
        "rows": rows,
        "modeled_outage": None,
        "inputs_sha256": {},
    }
