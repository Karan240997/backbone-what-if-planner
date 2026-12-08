"""Deterministic topology and service-demand fixtures for planning and benchmarks."""

from __future__ import annotations

from dataclasses import replace
from math import asin, cos, radians, sin, sqrt
from random import Random

from planner.engine import Demand, Link, Policy, Site, Topology

SERVICES = ("messaging", "media-streaming", "software-updates", "backup-sync", "corporate")

_SITES = (
    Site("SEA", "Seattle", "US", 47.61, -122.33, "America/Los_Angeles", "edge"),
    Site("SJC", "San Jose", "US", 37.34, -121.89, "America/Los_Angeles", "core"),
    Site("IAD", "Ashburn", "US", 39.04, -77.49, "America/New_York", "core"),
    Site("ORD", "Chicago", "US", 41.88, -87.63, "America/Chicago", "aggregation"),
    Site("DUB", "Dublin", "EU", 53.35, -6.26, "Europe/Dublin", "edge"),
    Site("LHR", "London", "EU", 51.51, -0.13, "Europe/London", "core"),
    Site("FRA", "Frankfurt", "EU", 50.11, 8.68, "Europe/Berlin", "core"),
    Site("AMS", "Amsterdam", "EU", 52.37, 4.90, "Europe/Amsterdam", "aggregation"),
    Site("NRT", "Tokyo", "APAC", 35.68, 139.69, "Asia/Tokyo", "edge"),
    Site("ICN", "Seoul", "APAC", 37.57, 126.98, "Asia/Seoul", "core"),
    Site("SIN", "Singapore", "APAC", 1.35, 103.82, "Asia/Singapore", "core"),
    Site("SYD", "Sydney", "APAC", -33.87, 151.21, "Australia/Sydney", "aggregation"),
)


def _latency(source: Site, target: Site) -> float:
    dlat = radians(target.lat - source.lat)
    dlon = radians(target.lon - source.lon)
    chord = sin(dlat / 2) ** 2 + cos(radians(source.lat)) * cos(radians(target.lat)) * sin(dlon / 2) ** 2
    kilometers = 2 * 6371 * asin(sqrt(min(1.0, chord)))
    # Approximately 200 km/ms in fiber, with 20% extra route length.
    return round(max(0.2, 1.2 * kilometers / 200), 2)


def _circuit(
    physical_id: str,
    source: Site,
    target: Site,
    capacity: float,
    cost: int,
    srlg: str,
    kind: str = "terrestrial",
) -> tuple[Link, Link]:
    forward = Link(
        id=f"{physical_id}-F",
        source=source.id,
        target=target.id,
        capacity_gbps=capacity,
        cost=cost,
        kind=kind,
        physical_id=physical_id,
        srlgs=(srlg,),
        enabled=True,
        latency_ms=_latency(source, target),
    )
    return forward, replace(forward, id=f"{physical_id}-R", source=target.id, target=source.id)


def demo_topology() -> Topology:
    """Build the 12-site network with two diverse submarine circuits per region pair."""
    sites = {site.id: site for site in _SITES}
    circuits = (
        ("SEA", "SJC", 400, 4, "US-WEST"),
        ("SJC", "IAD", 400, 12, "US-WEST"),
        ("IAD", "ORD", 400, 4, "US-EAST"),
        ("ORD", "SEA", 400, 12, "US-EAST"),
        ("SEA", "IAD", 400, 15, "US-DIVERSE"),
        ("SJC", "ORD", 400, 11, "US-DIVERSE"),
        ("DUB", "LHR", 400, 3, "EU-WEST"),
        ("LHR", "FRA", 400, 5, "EU-WEST"),
        ("FRA", "AMS", 400, 3, "EU-CENTRAL"),
        ("AMS", "DUB", 400, 5, "EU-CENTRAL"),
        ("DUB", "FRA", 400, 7, "EU-DIVERSE"),
        ("LHR", "AMS", 400, 3, "EU-DIVERSE"),
        ("NRT", "ICN", 400, 4, "APAC-NORTH"),
        ("ICN", "SIN", 400, 10, "APAC-NORTH"),
        ("SIN", "SYD", 400, 14, "APAC-SOUTH"),
        ("SYD", "NRT", 400, 17, "APAC-SOUTH"),
        ("NRT", "SIN", 400, 12, "APAC-DIVERSE"),
        ("ICN", "SYD", 400, 19, "APAC-DIVERSE"),
    )
    subsea = (
        ("PAC", "SEA", "NRT", 400, 34, "PAC-1"),
        ("PAC", "SJC", "ICN", 400, 34, "PAC-2"),
        ("ATL", "IAD", "LHR", 400, 25, "ATL-1"),
        ("ATL", "ORD", "DUB", 400, 25, "ATL-2"),
        ("IND", "FRA", "SIN", 400, 40, "IND-1"),
        ("IND", "AMS", "SYD", 400, 42, "IND-2"),
    )
    links = [
        link
        for source, target, capacity, cost, srlg in circuits
        for link in _circuit(f"{source}-{target}", sites[source], sites[target], capacity, cost, srlg)
    ]
    links.extend(
        link
        for prefix, source, target, capacity, cost, srlg in subsea
        for link in _circuit(
            f"{prefix}-{source}-{target}", sites[source], sites[target], capacity, cost, srlg, "subsea"
        )
    )
    return Topology(_SITES, tuple(links))


def demo_demands(topology: Topology | None = None) -> tuple[Demand, ...]:
    """Return directed service flows in Gbps at the shared starting timestamp in the Pacific study."""
    ids = {site.id for site in _SITES} if topology is None else {site.id for site in topology.sites}
    pairs = (
        ("SEA", "NRT", 96.0),
        ("SJC", "ICN", 126.0),
        ("SEA", "SIN", 53.0),
        ("SJC", "SYD", 49.0),
        ("NRT", "SEA", 52.0),
        ("ICN", "SJC", 64.0),
        ("IAD", "LHR", 77.0),
        ("ORD", "DUB", 49.0),
        ("FRA", "SIN", 70.0),
        ("AMS", "SYD", 45.0),
        ("SIN", "FRA", 39.0),
        ("LHR", "IAD", 51.0),
        ("SEA", "ORD", 45.0),
        ("SJC", "IAD", 39.0),
        ("DUB", "FRA", 42.0),
        ("LHR", "AMS", 36.0),
        ("NRT", "SIN", 45.0),
        ("ICN", "SYD", 35.0),
        ("IAD", "SEA", 27.0),
        ("FRA", "DUB", 21.0),
        ("SYD", "NRT", 24.0),
    )
    mix = (0.16, 0.55, 0.10, 0.14, 0.05)
    return tuple(
        Demand(source=source, target=target, service=service, gbps=round(total * fraction, 3))
        for source, target, total in pairs
        if source in ids and target in ids
        for service, fraction in zip(SERVICES, mix, strict=True)
    )


def demo_policy() -> Policy:
    """Use unpinned ECMP on the main planning fixture."""
    return Policy()


def build_demo() -> tuple[Topology, tuple[Demand, ...]]:
    topology = demo_topology()
    return topology, demo_demands(topology)


def generate_backbone(node_count: int, seed: int = 42) -> Topology:
    """Build a sparse three-region benchmark graph with independent inter-region cables."""
    if node_count < 12:
        raise ValueError("A generated backbone needs at least 12 sites.")
    rng = Random(seed)
    sites: list[Site] = []
    groups: dict[str, list[Site]] = {}
    offsets = {"US": (39, -100), "EU": (49, 12), "APAC": (32, 128)}
    for index, (region, (lat, lon)) in enumerate(offsets.items()):
        count = node_count // 3 + int(index < node_count % 3)
        groups[region] = [
            Site(
                id=f"{region}-{number:04}",
                name=f"{region} site {number:04}",
                region=region,
                lat=round(lat + rng.uniform(-10, 10), 3),
                lon=round(lon + rng.uniform(-16, 16), 3),
                role="core" if number % 6 == 0 else "edge",
            )
            for number in range(count)
        ]
        sites.extend(groups[region])

    links: list[Link] = []
    for region, members in groups.items():
        seen: set[tuple[int, int]] = set()
        for source_index, source in enumerate(members):
            # The ring connects each region. Chords spanning three ring positions add alternate paths.
            for stride in (1, 3):
                target_index = (source_index + stride) % len(members)
                edge = min(source_index, target_index), max(source_index, target_index)
                if edge in seen:
                    continue
                seen.add(edge)
                target = members[target_index]
                cost = max(1, round(_latency(source, target) / 4)) + stride
                group = f"{region}-conduit-{len(seen) // 3:04}"
                links.extend(_circuit(f"{source.id}-{target.id}", source, target, 400, cost, group))
    regions = tuple(groups)
    for index, region in enumerate(regions):
        peer = regions[(index + 1) % len(regions)]
        for cable in range(2):
            source = groups[region][cable * (len(groups[region]) // 2)]
            target = groups[peer][cable * (len(groups[peer]) // 2)]
            group = f"{region}-{peer}-cable-{cable + 1}"
            links.extend(_circuit(group, source, target, 400, 40, group, "subsea"))
    return Topology(tuple(sites), tuple(links))


def benchmark_demands(topology: Topology, pairs: int, seed: int = 42) -> tuple[Demand, ...]:
    """Sample ordered pairs; expose the requested density as a benchmark parameter."""
    rng = Random(seed)
    ids = [site.id for site in topology.sites]
    if not 1 <= pairs <= len(ids) * (len(ids) - 1):
        raise ValueError("Pair count must fit the number of distinct ordered site pairs.")
    count = len(ids) - 1
    sampled = rng.sample(range(len(ids) * count), pairs)
    result = []
    for number, pair in enumerate(sampled):
        source, target = divmod(pair, count)
        if target >= source:
            target += 1
        result.append(
            Demand(
                source=ids[source],
                target=ids[target],
                service=SERVICES[number % len(SERVICES)],
                gbps=float(rng.randint(1, 10)),
            )
        )
    return tuple(result)
