"""Optional model implementations used in the extended backtest."""

from importlib import import_module
from math import cos, pi, sin
from statistics import median
from typing import Sequence


def seasonal_holt_winters(history: Sequence[float], horizon: int) -> list[float]:
    smoothing = import_module("statsmodels.tsa.holtwinters")
    model = smoothing.ExponentialSmoothing(
        list(history),
        trend="add",
        damped_trend=True,
        seasonal="add",
        seasonal_periods=52,
        initialization_method="heuristic",
    )
    fitted = model.fit(
        smoothing_level=0.35,
        smoothing_trend=0.10,
        smoothing_seasonal=0.20,
        damping_trend=0.96,
        optimized=False,
    )
    return [max(0.0, float(value)) for value in fitted.forecast(horizon)]


def _features(history: Sequence[float]) -> list[float]:
    radians = 2 * pi * len(history) / 52
    return [
        history[-1] - history[-2],
        history[-1] - history[-4],
        history[-1] - history[-13],
        history[-1] - history[-52],
        sin(radians),
        cos(radians),
    ]


def gradient_boosting(history: Sequence[float], horizon: int) -> list[float]:
    ensemble = import_module("sklearn.ensemble")
    threading = import_module("threadpoolctl")
    # Learn deviations around a moving demand level so the tree's output stays on a local scale.
    remainders = [history[index] - median(history[index - 4 : index]) for index in range(52, len(history))]
    features = [_features(history[:index]) for index in range(52, len(history))]
    model = ensemble.HistGradientBoostingRegressor(
        max_iter=48,
        max_leaf_nodes=8,
        min_samples_leaf=8,
        l2_regularization=0.8,
        early_stopping=False,
        random_state=7,
    )
    past = list(history)
    with threading.threadpool_limits(limits=1):
        model.fit(features, remainders)
        for _ in range(horizon):
            continuation = median(past[-4:]) + float(model.predict([_features(past)])[0])
            past.append(max(0.0, continuation))
    return past[len(history) :]
