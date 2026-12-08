"""Compare repeated routing with cached fractions and measure the full failure sweep."""

from __future__ import annotations

import argparse
import json
import os
import platform
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from math import isclose
from pathlib import Path
from time import perf_counter

from gen.demo import benchmark_demands, generate_backbone
from planner.engine import Demand, Failure, RoutingPlan, Topology, expand_failures

_worker_topology: Topology
_worker_demands: tuple[Demand, ...]
_worker_baseline: RoutingPlan | None
SWEEP_SPECS = (
    {"name": "links", "kind": "each_link"},
    {"name": "fiber", "kind": "each_srlg"},
)


def _initialize(topology: Topology, demands: tuple[Demand, ...], reuse_destinations: bool) -> None:
    global _worker_topology, _worker_demands, _worker_baseline
    _worker_topology = topology
    _worker_demands = demands
    _worker_baseline = RoutingPlan(topology) if reuse_destinations else None
    if _worker_baseline is not None:
        # Include the initial route build in the timed sweep and reuse its cache within this worker.
        _worker_baseline.simulate(demands)


def _route_failure(failure: Failure) -> tuple[float, float, float]:
    if _worker_baseline is None:
        plan = RoutingPlan(_worker_topology, failure)
    else:
        plan = _worker_baseline.with_failure(failure)
    result = plan.simulate(_worker_demands)
    if not isclose(result.delivered_gbps + result.stranded_gbps, result.total_gbps, abs_tol=1e-9):
        raise ValueError(f"Conservation failed for {failure.id}.")
    return (
        result.stranded_gbps,
        sum(link.load_gbps for link in result.links.values()),
        max((link.utilization or 0) for link in result.links.values()),
    )


def _sweep(
    topology: Topology,
    demands: tuple[Demand, ...],
    failures: tuple[Failure, ...],
    workers: int,
    reuse_destinations: bool,
) -> tuple[float, list[tuple[float, float, float]]]:
    start = perf_counter()
    if workers == 1:
        _initialize(topology, demands, reuse_destinations)
        results = [_route_failure(failure) for failure in failures]
    else:
        with ProcessPoolExecutor(
            max_workers=workers,
            initializer=_initialize,
            initargs=(topology, demands, reuse_destinations),
        ) as pool:
            results = list(pool.map(_route_failure, failures, chunksize=8))
    return perf_counter() - start, results


def benchmark(size: int, pair_count: int, workers: int, snapshots: int) -> dict[str, int | float]:
    topology = generate_backbone(size)
    demands = benchmark_demands(topology, pair_count)
    horizon = [
        tuple(replace(demand, gbps=demand.gbps * (1 + step / 10)) for demand in demands)
        for step in range(snapshots)
    ]

    start = perf_counter()
    cold = [RoutingPlan(topology).simulate(snapshot) for snapshot in horizon]
    cold_seconds = perf_counter() - start

    start = perf_counter()
    plan = RoutingPlan(topology)
    warm = [plan.simulate(snapshot) for snapshot in horizon]
    warm_seconds = perf_counter() - start
    if cold != warm:
        raise ValueError(f"Cached result diverged at {size} sites.")

    failures = expand_failures(topology, SWEEP_SPECS)
    sweep_seconds, original = _sweep(topology, demands, failures, workers, False)
    reuse_seconds, reused = _sweep(topology, demands, failures, workers, True)
    if original != reused:
        raise ValueError(f"Failure-sweep results diverged at {size} sites.")
    return {
        "sites": size,
        "directed_links": len(topology.links),
        "demand_pairs": pair_count,
        "snapshots": snapshots,
        "failure_cases": len(failures),
        "workers": workers,
        "fresh_plan_seconds": round(cold_seconds, 4),
        "cached_plan_seconds": round(warm_seconds, 4),
        "cached_speedup": round(cold_seconds / warm_seconds, 2),
        "fresh_full_sweep_seconds": round(sweep_seconds, 3),
        "reused_full_sweep_seconds": round(reuse_seconds, 3),
        "failure_sweep_speedup": round(sweep_seconds / reuse_seconds, 2),
    }


def _cpu_name() -> str:
    path = Path("/proc/cpuinfo")
    if path.exists():
        for line in path.read_text().splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.processor() or "Unavailable"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[50, 250, 1000])
    parser.add_argument("--pairs", type=int, default=12)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--snapshots", type=int, default=12)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.workers < 1 or args.snapshots < 1:
        parser.error("workers and snapshots must be positive")
    rows = []
    for size in args.sizes:
        row = benchmark(size, args.pairs, args.workers, args.snapshots)
        rows.append(row)
        print(json.dumps(row), flush=True)
    if args.output:
        report = {
            "os": platform.platform(),
            "python": platform.python_version(),
            "cpu": _cpu_name(),
            "visible_cpu_count": os.cpu_count(),
            "seed": 42,
            "failure_scope": "Every physical circuit plus every fiber group at one demand timestamp.",
            "cache_scope": "Demand snapshots with identical origin–destination pairs on an unchanged graph.",
            "runs": rows,
        }
        args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
