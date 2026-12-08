"""Translate dated regional demand forecasts into synchronized routing inputs."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from math import fsum

from planner.engine import Demand

from .long_horizon import ARCHIVE_END, DEMO_HISTORY_SOURCE, LONG_FORECAST_MODEL_VERSION, demo_long_forecast


@dataclass(frozen=True, slots=True)
class FittedDemandProjection:
    first_month: date
    horizon_months: int
    base_totals: Mapping[tuple[str, str], float]
    targets: Mapping[tuple[str, str], tuple[float, ...]]
    site_regions: Mapping[str, str]
    metadata: dict

    def distribute(self, demands: tuple[Demand, ...], month: date) -> tuple[Demand, ...]:
        offset = (month.year - self.first_month.year) * 12 + month.month - self.first_month.month
        if month.day != 1 or not 0 <= offset < self.horizon_months:
            raise ValueError("Choose a calendar month inside the fitted demand projection.")
        projected = []
        for demand in demands:
            key = (demand.service, self.site_regions[demand.source])
            if self.base_totals[key] == 0:
                projected.append(demand)
                continue
            # Assign each demand to its origin-region group once, including cross-region traffic.
            share = demand.gbps / self.base_totals[key]
            projected.append(replace(demand, gbps=share * self.targets[key][offset]))
        return tuple(projected)


def site_group_totals(
    demands: tuple[Demand, ...], site_regions: Mapping[str, str]
) -> dict[tuple[str, str], float]:
    volumes: defaultdict[tuple[str, str], list[float]] = defaultdict(list)
    for demand in demands:
        volumes[demand.service, site_regions[demand.source]].append(demand.gbps)
    return {key: fsum(group) for key, group in volumes.items()}


def fitted_source(percentile: str) -> dict:
    if percentile not in ("P50", "P90"):
        raise ValueError("Fitted sizing requires P50 or P90.")
    assumption = (
        "Each service and origin region uses its median forecast for the same calendar month. "
        "The routed total has no network-wide percentile."
        if percentile == "P50"
        else "All service and origin-region marginal P90 bounds are applied together as a stress case. "
        "Dependence across groups is unmodeled, so this gives no network-wide 90th percentile."
    )
    return {
        "source": DEMO_HISTORY_SOURCE,
        "model": "Log-linear growth",
        "model_version": LONG_FORECAST_MODEL_VERSION,
        "percentile": percentile,
        "archive_through": ARCHIVE_END.isoformat(),
        "target": "Monthly P95 of daily busy-hour demand",
        "grouping": "service × origin region",
        "assumption": assumption,
    }


def fitted_projection(
    demands: tuple[Demand, ...],
    site_regions: Mapping[str, str],
    service_rates: Mapping[str, float],
    percentile: str,
    *,
    start_month: date,
    horizon_months: int,
) -> FittedDemandProjection:
    """Fit once per group and allocate each dated group total to stable site-pair shares."""
    metadata = fitted_source(percentile)
    base_totals = site_group_totals(demands, site_regions)
    targets: dict[tuple[str, str], tuple[float, ...]] = {}
    fallback_groups = []
    for (service, region), base_gbps in sorted(base_totals.items()):
        if not base_gbps:
            continue
        series = demo_long_forecast(
            service,
            region,
            base_gbps,
            service_rates[service],
            horizon_months,
            forecast_start=start_month,
            include_backtests=False,
        )
        high = [point["p90_gbps"] for point in series["forecast"]]
        has_fit = all(value is not None for value in high)
        if not has_fit:
            fallback_groups.append(
                {"service": service, "region": region, "reason": series["interval_assumption"]}
            )
        targets[service, region] = tuple(
            upper if percentile == "P90" and upper is not None else point["p50_gbps"]
            for point, upper in zip(series["forecast"], high, strict=True)
        )
    return FittedDemandProjection(
        start_month,
        horizon_months,
        base_totals,
        targets,
        site_regions,
        {**metadata, "groups": len(targets), "fallback_groups": fallback_groups},
    )
