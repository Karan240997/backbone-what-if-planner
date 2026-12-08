"""Long-horizon growth assumptions and temporary demand events."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from math import isfinite, prod

from planner.engine import Demand


@dataclass(frozen=True, slots=True)
class LaunchWindow:
    id: str
    label: str
    service: str
    multiplier: float
    start_at: datetime
    end_at: datetime

    def overlap(self, first_day: date, next_first_day: date) -> tuple[datetime, datetime] | None:
        start = max(self.start_at, datetime.combine(first_day, datetime.min.time(), tzinfo=UTC))
        end = min(self.end_at, datetime.combine(next_first_day, datetime.min.time(), tzinfo=UTC))
        return (start, end) if start < end else None


def launch_window(spec: dict, month: date, known_services: Mapping[str, float]) -> LaunchWindow:
    service = spec["service"]
    multiplier = spec["multiplier"]
    duration = spec["duration_hours"]
    if service not in known_services or not isfinite(multiplier) or multiplier <= 1:
        raise ValueError("A launch needs a configured service and a multiplier greater than 1.")
    if type(duration) is not int or duration < 1:
        raise ValueError("A launch duration must be a positive whole number of hours.")
    start = datetime(month.year, month.month, spec["start_day"], spec["start_hour_utc"], tzinfo=UTC)
    return LaunchWindow(
        spec["id"], spec["label"], service, multiplier, start, start + timedelta(hours=duration)
    )


def project_demands(
    demands: tuple[Demand, ...],
    service_rates: Mapping[str, float],
    region_rates: Mapping[str, float],
    site_regions: Mapping[str, str],
    months_elapsed: int,
    launch: LaunchWindow | None = None,
) -> tuple[Demand, ...]:
    """Apply annual rates by service and distinct endpoint region to a snapshot."""
    years = months_elapsed / 12
    for rate in (*service_rates.values(), *region_rates.values()):
        if not isfinite(rate) or rate <= -1:
            raise ValueError("Growth rates must be finite and greater than -100%.")
    by_service = {key: (1 + rate) ** years for key, rate in service_rates.items()}
    by_region = {key: (1 + rate) ** years for key, rate in region_rates.items()}
    projected = []
    for demand in demands:
        # A route inside one region receives its regional factor once.
        endpoint_regions = sorted({site_regions[demand.source], site_regions[demand.target]})
        regional = prod(by_region.get(region, 1.0) for region in endpoint_regions)
        launch_multiplier = (
            launch.multiplier if launch is not None and demand.service == launch.service else 1.0
        )
        projected.append(
            replace(demand, gbps=demand.gbps * by_service[demand.service] * regional * launch_multiplier)
        )
    return tuple(projected)
