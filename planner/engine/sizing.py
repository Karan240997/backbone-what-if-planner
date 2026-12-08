"""Find capacity requirements and purchasing dates from routed demand snapshots."""

from calendar import monthrange
from collections.abc import Mapping, Sequence
from datetime import date
from math import ceil, isclose, isfinite

from .models import CapacityPlan, Link, LinkResult, Simulation, Topology
from .routing import NORMAL

DEFAULT_STEPS = {"terrestrial": 100.0, "subsea": 400.0, "peering": 100.0}
DEFAULT_LEAD_MONTHS = {"terrestrial": 3, "subsea": 12, "peering": 3}


def _shift_month(month: date, months: int, *, preserve_day: bool = False) -> date:
    """Shift by calendar month and clamp event dates to the destination month's last day."""
    year, month_index = divmod(month.year * 12 + month.month - 1 + months, 12)
    day = min(month.day, monthrange(year, month_index + 1)[1]) if preserve_day else 1
    return date(year, month_index + 1, day)


def _exceeds(value: float, ceiling: float) -> bool:
    return value > ceiling and not isclose(value, ceiling, rel_tol=1e-12)


def _limit_for_kind(limits: float | Mapping[str, float], kind: str) -> float:
    if isinstance(limits, Mapping):
        limit = limits.get(kind, limits.get("default"))
        if limit is None:
            raise ValueError(f"A utilization limit for link type {kind!r} is required")
    else:
        limit = limits
    if not 0 < limit <= 1:
        raise ValueError("Utilization limits must be fractions in (0, 1]")
    return limit


def _size_link(
    link: Link,
    months: Sequence[tuple[date, Sequence[Simulation]]],
    step: float,
    lead: int,
    normal_limit: float,
    failure_limit: float,
) -> CapacityPlan:
    required_capacity = 0.0
    risk = 0.0
    normal_peak = None
    failure_peak = None
    driving_failure = None
    driving_month = None
    driving_result: LinkResult | None = None
    exhaustion = None
    initial_by_failure: dict[str, LinkResult] = {}
    for month, current in months:
        for case in current:
            result = case.links[link.id]
            utilization = result.utilization
            if utilization is None:
                continue
            initial_by_failure.setdefault(case.failure_id, result)
            if case.failure_id == NORMAL.id:
                limit = normal_limit
                normal_peak = utilization if normal_peak is None else max(normal_peak, utilization)
            else:
                limit = failure_limit
                failure_peak = utilization if failure_peak is None else max(failure_peak, utilization)
            # Compare required capacity across cases. A lower load can drive sizing under a stricter limit.
            required = result.load_gbps / limit
            if _exceeds(required, required_capacity):
                required_capacity = required
                driving_failure = case.failure_id
                driving_month = month
                driving_result = result
            if _exceeds(required, link.capacity_gbps):
                exhaustion = exhaustion or month
                risk = max(risk, result.load_gbps - limit * link.capacity_gbps)

    growth_steps = 0
    if _exceeds(required_capacity, link.capacity_gbps):
        fractional_steps = (required_capacity - link.capacity_gbps) / step
        nearest_step = round(fractional_steps)
        # Preserve exact hardware increments when floating-point division lands just above an integer.
        growth_steps = (
            nearest_step
            if isclose(fractional_steps, nearest_step, rel_tol=1e-12)
            else ceil(fractional_steps)
        )
    driving_service = None
    if driving_result is not None and driving_failure is not None and driving_result.service_loads:
        # Compare within the same failure so rerouting alone cannot appear as monthly service growth.
        initial = initial_by_failure[driving_failure].service_loads
        driving_service = max(
            driving_result.service_loads.items(),
            key=lambda item: (max(0.0, item[1] - initial.get(item[0], 0.0)), item[1], item[0]),
        )[0]
    return CapacityPlan(
        link_id=link.id,
        capacity_gbps=link.capacity_gbps,
        required_gbps=required_capacity,
        add_gbps=growth_steps * step,
        driving_failure_id=driving_failure,
        driving_month=driving_month,
        driving_service=driving_service,
        exhaustion_month=exhaustion,
        order_by=_shift_month(exhaustion, -lead, preserve_day=True) if exhaustion is not None else None,
        traffic_at_risk_gbps=risk,
        peak_utilization=max(
            (peak for peak in (normal_peak, failure_peak) if peak is not None), default=None
        ),
        normal_peak_utilization=normal_peak,
        failure_peak_utilization=failure_peak,
    )


def plan_capacity(
    topology: Topology,
    cases: Sequence[Sequence[Simulation]],
    *,
    start_month: date,
    normal_limit: float | Mapping[str, float] = 0.70,
    failure_limit: float | Mapping[str, float] = 0.90,
    upgrade_steps: Mapping[str, float] | None = None,
    lead_months: Mapping[str, int] | None = None,
) -> tuple[CapacityPlan, ...]:
    """Size each direction for the strictest surviving month and failure combination.

    Risk is the largest observed load above a link's applicable utilization budget.
    Stranded traffic is a pair-level metric because it has no surviving route.
    The driving service contributes the most additional load between the first
    snapshot and the sizing snapshot under the same failure. Current load breaks ties.
    """
    months = [(_shift_month(start_month, offset), current) for offset, current in enumerate(cases)]
    return plan_capacity_snapshots(
        topology,
        months,
        normal_limit=normal_limit,
        failure_limit=failure_limit,
        upgrade_steps=upgrade_steps,
        lead_months=lead_months,
    )


def plan_capacity_snapshots(
    topology: Topology,
    snapshots: Sequence[tuple[date, Sequence[Simulation]]],
    *,
    normal_limit: float | Mapping[str, float] = 0.70,
    failure_limit: float | Mapping[str, float] = 0.90,
    upgrade_steps: Mapping[str, float] | None = None,
    lead_months: Mapping[str, int] | None = None,
) -> tuple[CapacityPlan, ...]:
    """Apply the same sizing rules to explicitly dated snapshots, including temporary events."""
    steps = DEFAULT_STEPS | (dict(upgrade_steps) if upgrade_steps is not None else {})
    leads = DEFAULT_LEAD_MONTHS | (dict(lead_months) if lead_months is not None else {})
    ordered = sorted(snapshots, key=lambda snapshot: snapshot[0])
    plans = []
    for link in topology.links:
        step = steps.get(link.kind, steps.get("default", 100.0))
        lead = leads.get(link.kind, leads.get("default", 3))
        if not isfinite(step) or step <= 0 or not isinstance(lead, int) or lead < 0:
            raise ValueError("Upgrade steps must be positive and lead months must be nonnegative integers")
        plans.append(
            _size_link(
                link,
                ordered,
                step,
                lead,
                _limit_for_kind(normal_limit, link.kind),
                _limit_for_kind(failure_limit, link.kind),
            )
        )
    return tuple(
        sorted(
            plans, key=lambda plan: (plan.order_by or date.max, -plan.traffic_at_risk_gbps, plan.link_id)
        )
    )
