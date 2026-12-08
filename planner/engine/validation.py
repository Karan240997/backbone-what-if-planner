"""Validate traffic and flow balances on results used for planning decisions."""

from collections import defaultdict
from math import fsum, isclose, isfinite

from .models import Simulation, Topology


def validate_simulation(topology: Topology, simulation: Simulation) -> None:
    """Raise when a simulation contains nonfinite output or loses traffic in transit."""
    total, delivered, stranded = simulation.total_gbps, simulation.delivered_gbps, simulation.stranded_gbps
    if not all(isfinite(amount) and amount >= 0 for amount in (total, delivered, stranded)):
        raise ValueError(f"Invalid traffic totals for {simulation.failure_id!r}.")
    if not isclose(delivered + stranded, total, rel_tol=1e-12, abs_tol=1e-9):
        raise ValueError(f"Traffic totals failed conservation for {simulation.failure_id!r}.")

    limit = max(1e-9, total * 1e-12)
    expected: defaultdict[str, float] = defaultdict(float)
    for pair in simulation.pairs:
        volumes = (pair.demand_gbps, pair.delivered_gbps, pair.stranded_gbps)
        if not all(isfinite(amount) and amount >= 0 for amount in volumes):
            raise ValueError(f"Invalid pair demand from {pair.source!r} to {pair.target!r}.")
        if not isclose(
            pair.delivered_gbps + pair.stranded_gbps, pair.demand_gbps, rel_tol=1e-12, abs_tol=1e-9
        ):
            raise ValueError(f"Pair demand failed conservation from {pair.source!r} to {pair.target!r}.")
        if pair.delivered_gbps:
            expected[pair.source] += pair.delivered_gbps
            expected[pair.target] -= pair.delivered_gbps
    actual: defaultdict[str, float] = defaultdict(float)
    for link in topology.links:
        result = simulation.links[link.id]
        load = result.load_gbps
        if not isfinite(load) or load < 0 or (load and not result.active):
            raise ValueError(f"Invalid load on {link.id!r} in {simulation.failure_id!r}.")
        if result.utilization is not None and not isfinite(result.utilization):
            raise ValueError(f"Invalid utilization on {link.id!r} in {simulation.failure_id!r}.")
        by_service = result.service_loads.values()
        if any(not isfinite(amount) or amount < 0 for amount in by_service) or not isclose(
            load, fsum(by_service), rel_tol=1e-12, abs_tol=1e-9
        ):
            raise ValueError(f"Service loads differ from the modeled total on {link.id!r}.")
        if load:
            actual[link.source] += load
            actual[link.target] -= load
    # A per-site check catches missing transit load even when the pair totals still balance.
    for site in actual.keys() | expected.keys():
        if not isclose(actual[site], expected[site], rel_tol=1e-12, abs_tol=limit):
            raise ValueError(f"Flow conservation failed at {site!r} in {simulation.failure_id!r}.")
