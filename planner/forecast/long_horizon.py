"""Fit an inspectable growth trend to monthly busy-hour demand."""

from calendar import monthrange
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from math import exp, expm1, fsum, isfinite, log, pi, sin, sqrt
from random import Random
from statistics import NormalDist, mean
from typing import TypedDict

from planner.data.traffic import quantile

from .models import Point, case_growth

MIN_FIT_MONTHS = 24
ARCHIVE_END = date(2026, 11, 1)
DEMO_HISTORY_SOURCE = "synthetic-monthly-busy-hours-v1"
LONG_FORECAST_MODEL_VERSION = "regional-log-linear-v1"
Z_P90 = NormalDist().inv_cdf(0.90)
Z_TWO_SIDED_90 = NormalDist().inv_cdf(0.95)


class LongPoint(TypedDict):
    date: str
    p10_gbps: float | None
    p50_gbps: float
    p90_gbps: float | None


class LongBacktest(TypedDict):
    horizon_months: int
    observations: int
    wape: float | None
    p90_coverage: float


class LongForecast(TypedDict):
    source: str
    service: str
    region: str
    unit: str
    target: str
    model: str
    annual_growth_rate: float
    annual_growth_interval: list[float] | None
    interval_assumption: str
    history: list[Point]
    forecast: list[LongPoint]
    backtests: list[LongBacktest]


def _month_index(month: date) -> int:
    return month.year * 12 + month.month - 1


def _month_add(month: date, delta: int) -> date:
    year, month_index = divmod(_month_index(month) + delta, 12)
    return date(year, month_index + 1, 1)


@dataclass(frozen=True)
class _LogLinear:
    origin: date
    center: float
    level: float
    slope: float
    residual_variance: float
    spread: float
    size: int

    def predict(self, month: date) -> LongPoint:
        offset = _month_index(month) - _month_index(self.origin) - self.center
        log_fit = self.level + offset * self.slope
        # A future observation carries residual noise and uncertainty in the fitted trend.
        margin = Z_P90 * sqrt(self.residual_variance * (1 + 1 / self.size + offset**2 / self.spread))
        return {
            "date": month.isoformat(),
            "p10_gbps": exp(log_fit - margin),
            "p50_gbps": exp(log_fit),
            "p90_gbps": exp(log_fit + margin),
        }

    def annual_interval(self) -> list[float]:
        margin = Z_TWO_SIDED_90 * sqrt(self.residual_variance / self.spread)
        return [expm1(12 * (self.slope - margin)), expm1(12 * (self.slope + margin))]


def _fit(history: Sequence[tuple[date, float]]) -> _LogLinear | None:
    if len(history) < MIN_FIT_MONTHS or any(value <= 0 for _, value in history):
        return None
    origin = history[0][0]
    offsets = [_month_index(month) - _month_index(origin) for month, _ in history]
    response = [log(value) for _, value in history]
    center, level = mean(offsets), mean(response)
    spread = fsum((offset - center) ** 2 for offset in offsets)
    slope = (
        fsum((offset - center) * (value - level) for offset, value in zip(offsets, response, strict=True))
        / spread
    )
    residual = fsum(
        (value - level - slope * (offset - center)) ** 2
        for offset, value in zip(offsets, response, strict=True)
    )
    return _LogLinear(origin, center, level, slope, residual / (len(history) - 2), spread, len(history))


def _backtests(history: Sequence[tuple[date, float]]) -> list[LongBacktest]:
    observations = dict(history)
    results: list[LongBacktest] = []
    for horizon in (12, 24):
        errors, actuals, within = [], [], []
        for end in range(MIN_FIT_MONTHS, len(history)):
            origin = history[end - 1][0]
            month = _month_add(origin, horizon)
            if month not in observations:
                continue
            fit = _fit(history[:end])
            if fit is None:
                continue
            values = fit.predict(month)
            upper = values["p90_gbps"]
            actual = observations[month]
            errors.append(abs(values["p50_gbps"] - actual))
            actuals.append(actual)
            within.append(upper is not None and actual <= upper)
        if actuals:
            reference = fsum(actuals)
            results.append(
                {
                    "horizon_months": horizon,
                    "observations": len(actuals),
                    "wape": fsum(errors) / reference if reference else None,
                    "p90_coverage": mean(within),
                }
            )
    return results


def fit_long_forecast(
    observations: Sequence[tuple[date, float]],
    *,
    service: str,
    region: str,
    source: str,
    horizon_months: int,
    fallback_annual_growth: float,
    forecast_start: date | None = None,
    include_backtests: bool = True,
) -> LongForecast:
    """Fit stationary log growth with explicit fallback and empirical checks."""
    if not 1 <= horizon_months <= 60:
        raise ValueError("Long forecasts support 1 to 60 months")
    if not isfinite(fallback_annual_growth) or fallback_annual_growth < -1:
        raise ValueError("Declared annual fallback growth must be finite and at least -100%")
    history = sorted(observations)
    if not history or any(month.day != 1 or not isfinite(value) or value < 0 for month, value in history):
        raise ValueError("Provide nonnegative monthly targets dated on the first of each month")
    if len({month for month, _ in history}) != len(history):
        raise ValueError("Provide a single observation per calendar month")

    fitted = _fit(history)
    last, rate = history[-1]
    first = forecast_start or _month_add(last, 1)
    if first.day != 1 or first <= last:
        raise ValueError("Forecast start must be the first day of a month after the final observation")
    future: list[LongPoint] = []
    for offset in range(horizon_months):
        month = _month_add(first, offset)
        if fitted is not None:
            future.append(fitted.predict(month))
        else:
            future.append(
                {
                    "date": month.isoformat(),
                    "p10_gbps": None,
                    "p50_gbps": case_growth(
                        rate, fallback_annual_growth, _month_index(month) - _month_index(last)
                    ),
                    "p90_gbps": None,
                }
            )
    return {
        "source": source,
        "service": service,
        "region": region,
        "unit": "Gbps",
        "target": "Monthly P95 of daily busy-hour demand",
        "model": "Log-linear growth" if fitted is not None else "Declared growth fallback",
        "annual_growth_rate": expm1(12 * fitted.slope) if fitted is not None else fallback_annual_growth,
        "annual_growth_interval": fitted.annual_interval() if fitted is not None else None,
        "interval_assumption": (
            "P10/P90 assume independent normal log residuals and a stable growth slope. "
            "Bounds are conditional on the model and exclude structural changes."
            if fitted is not None
            else "The latest observed level grows at the declared rate. Statistical bounds require "
            "24 positive monthly observations."
        ),
        "history": [{"date": month.isoformat(), "gbps": value} for month, value in history],
        "forecast": future,
        "backtests": _backtests(history) if include_backtests else [],
    }


def demo_long_forecast(
    service: str,
    region: str,
    base_gbps: float,
    annual_growth: float,
    horizon_months: int,
    *,
    forecast_start: date | None = None,
    include_backtests: bool = True,
) -> LongForecast:
    """Create repeatable synthetic daily busy hours and fit their monthly P95 targets."""
    rng = Random(f"synthetic-long-v1:{service}:{region}")
    series = []
    region_factor = {"US": 0.92, "EU": 0.83, "APAC": 1.14}
    for offset in range(-58, 1):
        month = _month_add(ARCHIVE_END, offset)
        trend = (1 + annual_growth * region_factor.get(region, 1.0)) ** (offset / 12)
        seasonal = 0.045 * sin(2 * pi * (month.month - 1) / 12)
        month_regime = rng.gauss(0, 0.035)
        daily_busy_hours = [
            base_gbps * trend * exp(seasonal + month_regime + rng.gauss(0, 0.045))
            for _ in range(monthrange(month.year, month.month)[1])
        ]
        series.append((month, quantile(daily_busy_hours, 0.95)))
    return fit_long_forecast(
        series,
        service=service,
        region=region,
        source=DEMO_HISTORY_SOURCE,
        horizon_months=horizon_months,
        fallback_annual_growth=annual_growth,
        forecast_start=forecast_start,
        include_backtests=include_backtests,
    )
