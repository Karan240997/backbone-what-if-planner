"""Transparent weekly demand forecasts with rolling-origin evaluation."""

from __future__ import annotations

import random
from datetime import date, timedelta
from math import isfinite, pi, sin
from statistics import mean, median
from typing import Callable, Sequence, TypedDict

from planner.data.traffic import quantile
from .advanced import gradient_boosting, seasonal_holt_winters


class Point(TypedDict):
    date: str
    gbps: float


class ForecastPoint(TypedDict):
    date: str
    p50_gbps: float
    p90_gbps: float


class Backtest(TypedDict):
    model: str
    horizon_weeks: int
    wape: float
    bias: float
    peak_wape: float
    coverage_p90: float | None
    samples: int


class Forecast(TypedDict):
    source: str
    service: str
    unit: str
    selected_model: str
    target: str
    history: list[Point]
    forecast: list[ForecastPoint]
    backtests: list[Backtest]


def recent_median(history: Sequence[float], horizon_weeks: int) -> float:
    """Median of the previous four weekly targets."""
    return median(history[-4:])


def damped_holt(history: Sequence[float], horizon_weeks: int) -> float:
    """Update level and trend; shrink the trend's influence with lead time."""
    level = history[0]
    trend = (history[3] - history[0]) / 3
    damping = 0.96
    for observation in history[1:]:
        previous_level = level
        level = 0.45 * observation + 0.55 * (level + damping * trend)
        trend = 0.15 * (level - previous_level) + 0.85 * damping * trend
    multiplier = damping * (1 - damping**horizon_weeks) / (1 - damping)
    return max(0.0, level + multiplier * trend)


MODELS: dict[str, Callable[[Sequence[float], int], float]] = {
    "Recent median": recent_median,
    "Damped Holt trend": damped_holt,
}

ANNUAL_RATES = {
    "messaging": 0.25,
    "media-streaming": 0.35,
    "software-updates": 0.15,
    "backup-sync": 0.20,
    "internal": 0.10,
    "corporate": 0.10,
}


def case_growth(base_gbps: float, annual_rate: float, months: int) -> float:
    """Translate a declared annual growth assumption to a month offset."""
    if not isfinite(base_gbps) or base_gbps < 0:
        raise ValueError("Base demand must be finite and nonnegative")
    if not isfinite(annual_rate) or annual_rate < -1 or months < 0:
        raise ValueError("Invalid growth assumption")
    return base_gbps * (1 + annual_rate) ** (months / 12)


def rolling_origins(
    history: Sequence[float],
    predict: Callable[[Sequence[float], int], float],
    horizon: int,
    minimum_train: int = 16,
) -> list[tuple[int, float, float]]:
    """Return the target index, prediction and actual for each valid origin."""
    if horizon < 1 or minimum_train < 4:
        raise ValueError("Require a positive horizon and at least four training weeks")
    return [
        (cutoff + horizon - 1, predict(history[:cutoff], horizon), history[cutoff + horizon - 1])
        for cutoff in range(minimum_train, len(history) - horizon + 1)
    ]


def _score(
    history: Sequence[float], model: str, horizon: int, predictions: dict[int, Sequence[float]]
) -> Backtest:
    origins = [
        (cutoff + horizon - 1, values[horizon - 1], history[cutoff + horizon - 1])
        for cutoff, values in predictions.items()
        if cutoff + horizon <= len(history)
    ]
    totals = sum(actual for _, _, actual in origins)
    residuals: list[float] = []
    point_errors: list[float] = []
    coverage: list[bool] = []
    peaks: list[tuple[float, float]] = []
    for index, prediction, actual in origins:
        cutoff = index - horizon + 1
        # A 12-week forecast from last week still has 11 weeks before its residual is known.
        observed = residuals[: max(0, len(residuals) - horizon + 1)]
        point = prediction
        if len(observed) >= 8:
            point = max(0.0, prediction + median(observed))
            coverage.append(actual <= max(point, prediction + quantile(observed, 0.90)))
        if actual >= quantile(history[:cutoff], 0.90):
            peaks.append((point, actual))
        residuals.append(actual - prediction)
        point_errors.append(actual - point)
    peak_total = sum(actual for _, actual in peaks)
    return {
        "model": model,
        "horizon_weeks": horizon,
        "wape": sum(abs(error) for error in point_errors) / totals if totals else 0.0,
        "bias": -sum(point_errors) / totals if totals else 0.0,
        "peak_wape": sum(abs(actual - value) for value, actual in peaks) / peak_total
        if peak_total
        else 0.0,
        "coverage_p90": mean(coverage) if coverage else None,
        "samples": len(origins),
    }


def _synthetic_history(service: str, base_gbps: float, weeks: int, series_key: str = "") -> list[float]:
    rng = random.Random(f"forecast-v1:{service}")
    rate = ANNUAL_RATES.get(service, 0.20)
    if series_key:
        profile = random.Random(f"forecast-profile-v1:{service}:{series_key}")
        rate *= profile.uniform(0.35, 1.6)
        amplitude, phase = profile.uniform(0.015, 0.13), profile.uniform(-pi / 2, pi / 2)
        transition = profile.randint(-74, -19)
        level_shift = profile.uniform(-0.16, 0.18) if profile.random() < 0.4 else 0.0
        origin = base_gbps / (1 + level_shift)
        return [
            origin
            * (1 + rate) ** (offset / 52)
            * (1 + level_shift if offset >= transition else 1.0)
            * (
                1
                + amplitude * sin(2 * pi * offset / 52 + phase)
                + random.Random(f"forecast-noise-v1:{service}:{series_key}:{offset}").gauss(0, 0.021)
            )
            for offset in range(1 - weeks, 1)
        ]
    return [
        base_gbps
        * (1 + rate) ** ((week - weeks + 1) / 52)
        * (1 + 0.06 * sin(2 * pi * week / 52) + rng.gauss(0, 0.021))
        for week in range(weeks)
    ]


def _predict_vectors(
    weekly: Sequence[float],
    max_horizon: int,
    advanced: bool,
) -> dict[str, dict[int, Sequence[float]]]:
    first_cutoff = 104 if advanced else 16
    cutoffs = range(first_cutoff, len(weekly) + 1)
    predictions: dict[str, dict[int, Sequence[float]]] = {
        model_name: {
            cutoff: [model(weekly[:cutoff], horizon) for horizon in range(1, max_horizon + 1)]
            for cutoff in cutoffs
        }
        for model_name, model in MODELS.items()
    }
    if advanced:
        for label, runner in (
            ("Seasonal Holt-Winters", seasonal_holt_winters),
            ("Histogram gradient boosting", gradient_boosting),
        ):
            predictions[label] = {cutoff: runner(weekly[:cutoff], max_horizon) for cutoff in cutoffs}
    return predictions


def demo_forecast(
    service: str = "media-streaming",
    horizon_weeks: int = 12,
    base_gbps: float = 100.0,
    *,
    advanced: bool = False,
    series_key: str = "",
) -> Forecast:
    """Forecast a synthetic weekly busy-hour series with empirical bounds."""
    if not 1 <= horizon_weeks <= 26:
        raise ValueError("Demo forecasts support 1 to 26 weeks")
    if not isfinite(base_gbps) or base_gbps < 0:
        raise ValueError("Base demand must be finite and nonnegative")
    weekly = _synthetic_history(service, base_gbps, 156 if advanced else 96, series_key)
    predictions = _predict_vectors(weekly, max(horizon_weeks, 12), advanced)
    scores = [
        _score(weekly, model, horizon, cutoffs)
        for model, cutoffs in predictions.items()
        for horizon in (1, 4, 12)
    ]
    # Penalize systematic low estimates because they can delay a capacity order.
    selected = min(
        predictions,
        key=lambda model: sum(
            row["wape"] + 0.25 * row["peak_wape"] + 0.25 * max(-row["bias"], 0.0)
            for row in scores
            if row["model"] == model
        ),
    )
    end = date(2026, 11, 30)
    history: list[Point] = [
        {"date": (end - timedelta(weeks=len(weekly) - week - 1)).isoformat(), "gbps": value}
        for week, value in enumerate(weekly)
    ]
    prediction: list[ForecastPoint] = []
    for horizon in range(1, horizon_weeks + 1):
        value = predictions[selected][len(weekly)][horizon - 1]
        errors = [
            weekly[cutoff + horizon - 1] - values[horizon - 1]
            for cutoff, values in predictions[selected].items()
            if cutoff + horizon <= len(weekly)
        ]
        p50 = max(0.0, value + median(errors))
        p90 = max(p50, value + quantile(errors, 0.90))
        prediction.append(
            {
                "date": (end + timedelta(weeks=horizon)).isoformat(),
                "p50_gbps": p50,
                "p90_gbps": p90,
            }
        )
    return {
        "source": "synthetic-weekly-demand-v1",
        "service": service,
        "unit": "Gbps",
        "target": "Weekly P95 of daily busy-hour load",
        "selected_model": selected,
        "history": history,
        "forecast": prediction,
        "backtests": scores,
    }
