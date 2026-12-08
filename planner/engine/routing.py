"""Directed shortest-path routing and hop-by-hop equal-cost multipath."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from heapq import heappop, heappush
from math import fsum, lcm
from types import MappingProxyType

from .models import Demand, Failure, Link, LinkResult, PairResult, Policy, Simulation, Topology

NORMAL = Failure("normal")


@dataclass(frozen=True, slots=True)
class Route:
    fractions: Mapping[str, float]
    latency_ms: float


@dataclass(frozen=True, slots=True)
class DestinationRoutes:
    distances: dict[str, int]
    next_hops: dict[str, tuple[Link, ...]]


def _integer_costs(links: Iterable[Link]) -> dict[str, int]:
    """Preserve configured decimal ties, such as 0.1 plus 0.2 versus 0.3."""
    costs = {
        link.id: (int(link.cost), 1)
        if link.cost == int(link.cost)
        else Decimal(str(link.cost)).as_integer_ratio()
        for link in links
    }
    scale = lcm(*(denominator for _, denominator in costs.values()))
    return {
        link_id: numerator * (scale // denominator) for link_id, (numerator, denominator) in costs.items()
    }


class _RoutingGraph:
    """The enabled graph and asset indexes shared across a failure sweep."""

    def __init__(self, topology: Topology):
        self.links = {link.id: link for link in topology.links}
        self.sites = frozenset(site.id for site in topology.sites)
        self.active_links = frozenset(link.id for link in topology.links if link.enabled)
        self.incoming: defaultdict[str, list[Link]] = defaultdict(list)
        self.physical: defaultdict[str, set[str]] = defaultdict(set)
        self.fibers: defaultdict[str, set[str]] = defaultdict(set)
        self.incident: defaultdict[str, set[str]] = defaultdict(set)
        self.costs = _integer_costs(link for link in topology.links if link.enabled)
        for link in topology.links:
            if link.enabled:
                self.incoming[link.target].append(link)
            # Failure selectors still resolve circuits that are administratively down.
            if link.physical_id is not None:
                self.physical[link.physical_id].add(link.id)
            for group in link.srlgs:
                self.fibers[group].add(link.id)
            self.incident[link.source].add(link.id)
            self.incident[link.target].add(link.id)

    def removed_links(self, failure: Failure) -> frozenset[str]:
        fields = (
            ("links", failure.disabled_links - self.links.keys()),
            ("sites", failure.disabled_sites - self.sites),
            ("fiber groups", failure.disabled_srlgs - self.fibers.keys()),
            ("physical links", failure.disabled_physical_ids - self.physical.keys()),
        )
        for label, unknown in fields:
            if unknown:
                raise ValueError(f"Failure {failure.id!r} refers to unknown {label}: {sorted(unknown)}")
        removed = set(failure.disabled_links)
        for group in failure.disabled_srlgs:
            removed.update(self.fibers[group])
        for physical_id in failure.disabled_physical_ids:
            removed.update(self.physical[physical_id])
        for site in failure.disabled_sites:
            removed.update(self.incident.get(site, ()))
        return frozenset(removed)


class RoutingPlan:
    """Reuse destination DAGs and sparse route fractions across demand snapshots."""

    def __init__(
        self,
        topology: Topology,
        failure: Failure = NORMAL,
        policy: Policy | None = None,
        *,
        _baseline: "RoutingPlan | None" = None,
    ):
        self.topology = topology
        self.failure = failure
        self.policy = policy if policy is not None else Policy()
        self._baseline = _baseline
        self._graph: _RoutingGraph = _baseline._graph if _baseline is not None else _RoutingGraph(topology)
        self._removed_links = self._graph.removed_links(failure)
        self.active_links = self._graph.active_links - self._removed_links
        if _baseline is None:
            self._validate_pins()
        self._destinations: dict[tuple[str, frozenset[str]], DestinationRoutes] = {}
        self._routes: dict[tuple[str, str, str], Route | None] = {}

    def with_failure(self, failure: Failure) -> "RoutingPlan":
        """Derive a failure case that reuses unchanged routes from normal operation."""
        if self.failure != NORMAL:
            # Restoring an edge from an earlier failure could introduce another shortest route.
            raise ValueError("Failure cases must be derived from the normal routing plan")
        return RoutingPlan(self.topology, failure, self.policy, _baseline=self)

    def _validate_pins(self) -> None:
        for (source, target, traffic_class), link_ids in self.policy.pinned_paths.items():
            if source not in self._graph.sites or target not in self._graph.sites or not traffic_class:
                raise ValueError(f"Invalid pinned path endpoints or traffic class: {source!r}, {target!r}")
            previous = source
            visited = {source}
            for link_id in link_ids:
                link = self._graph.links.get(link_id)
                if link is None or link.source != previous or link.target in visited:
                    raise ValueError(
                        f"Invalid pinned path from {source!r} to {target!r} at link {link_id!r}"
                    )
                previous = link.target
                visited.add(previous)
            if previous != target:
                raise ValueError(f"Pinned path from {source!r} ends at {previous!r}, expected {target!r}")

    def _shortest_paths(self, target: str, avoid: frozenset[str]) -> DestinationRoutes:
        """Walk incoming edges from the destination and keep every tied outgoing adjacency."""
        distances = {target: 0}
        queue = [(0, target)]
        next_hops: dict[str, list[Link]] = {}
        while queue:
            distance, site = heappop(queue)
            if distance != distances[site]:
                continue
            for link in self._graph.incoming.get(site, ()):
                if link.kind in avoid or link.id in self._removed_links:
                    continue
                candidate = distance + self._graph.costs[link.id]
                previous = distances.get(link.source)
                if previous is None or candidate < previous:
                    distances[link.source] = candidate
                    next_hops[link.source] = [link]
                    heappush(queue, (candidate, link.source))
                elif candidate == previous:
                    next_hops[link.source].append(link)
        return DestinationRoutes(distances, {site: tuple(links) for site, links in next_hops.items()})

    def _split(self, source: str, target: str, routes: DestinationRoutes) -> Route | None:
        if source not in routes.distances:
            return None
        fractions: dict[str, float] = {}
        shares = {source: 1.0}
        # Positive edge costs make every eligible next hop closer to the destination.
        # Visiting in descending distance order combines upstream shares before splitting again.
        queue = [(-routes.distances[source], source)]
        while queue:
            _, site = heappop(queue)
            if site == target:
                continue
            hops = routes.next_hops[site]
            share = shares[site] / len(hops)
            for link in hops:
                fractions[link.id] = share
                if link.target not in shares:
                    shares[link.target] = 0.0
                    heappush(queue, (-routes.distances[link.target], link.target))
                shares[link.target] += share
        latency = fsum(
            self._graph.links[link_id].latency_ms * share for link_id, share in fractions.items()
        )
        return Route(MappingProxyType(fractions), latency)

    def route(self, source: str, target: str, traffic_class: str = "default") -> Route | None:
        """Return link fractions and expected propagation latency, or an unreachable result."""
        if source not in self._graph.sites or target not in self._graph.sites:
            raise ValueError(f"Demand has an unknown endpoint: {source!r} to {target!r}")
        if source in self.failure.disabled_sites or target in self.failure.disabled_sites:
            return None
        key = (source, target, traffic_class)
        if key not in self._routes:
            self._routes[key] = self._route_uncached(key)
        return self._routes[key]

    def _route_uncached(self, key: tuple[str, str, str]) -> Route | None:
        source, target, traffic_class = key
        if self._baseline is not None:
            # Deleting edges cannot create a shorter path. If every edge of
            # the normal route survives, its complete ECMP split still holds.
            normal = self._baseline.route(*key)
            if normal is None or not any(link_id in normal.fractions for link_id in self._removed_links):
                return normal
        avoid = self.policy.avoid_kinds.get(traffic_class, frozenset())
        pin = self.policy.pinned_paths.get(key)
        if pin is not None:
            # A hard pin strands the pair whenever one of its adjacencies is unavailable.
            if any(link not in self.active_links or self._graph.links[link].kind in avoid for link in pin):
                return None
            return Route(
                MappingProxyType(dict.fromkeys(pin, 1.0)),
                fsum(self._graph.links[k].latency_ms for k in pin),
            )
        if source == target:
            return Route(MappingProxyType({}), 0.0)
        target_key = (target, avoid)
        if target_key not in self._destinations:
            self._destinations[target_key] = self._shortest_paths(target, avoid)
        return self._split(source, target, self._destinations[target_key])

    def simulate(self, demands: Iterable[Demand]) -> Simulation:
        """Accumulate offered load. Delivered demand means reachable, even above line rate."""
        loads: defaultdict[str, defaultdict[str, float]] = defaultdict(lambda: defaultdict(float))
        pairs = []
        for demand in demands:
            route = self.route(demand.source, demand.target, demand.traffic_class)
            delivered = demand.gbps if route is not None else 0.0
            pairs.append(
                PairResult(
                    demand.source,
                    demand.target,
                    demand.service,
                    demand.traffic_class,
                    demand.gbps,
                    delivered,
                    demand.gbps - delivered,
                    route.latency_ms if route is not None else None,
                )
            )
            if route is not None and demand.gbps:
                for link_id, fraction in route.fractions.items():
                    loads[link_id][demand.service] += demand.gbps * fraction

        results = {}
        for link in self.topology.links:
            by_service = dict(loads[link.id]) if link.id in loads else {}
            load = fsum(by_service.values())
            active = link.id in self.active_links
            results[link.id] = LinkResult(
                link.id,
                load,
                link.capacity_gbps,
                load / link.capacity_gbps if active else None,
                active,
                by_service,
            )
        return Simulation(
            self.failure.id,
            results,
            tuple(pairs),
            fsum(pair.demand_gbps for pair in pairs),
            fsum(pair.delivered_gbps for pair in pairs),
            fsum(pair.stranded_gbps for pair in pairs),
        )


def simulate(
    topology: Topology,
    demands: Iterable[Demand],
    failure: Failure = NORMAL,
    policy: Policy | None = None,
) -> Simulation:
    """Simulate one demand snapshot. Use RoutingPlan for repeated snapshots."""
    return RoutingPlan(topology, failure, policy).simulate(demands)
