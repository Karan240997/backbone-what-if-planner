# Weekly forecast backtest

The benchmark compares damped Holt with a recent-four-week median on 105 synthetic service and origin–destination series. Each of the 21 directed site pairs has five service series, seeded with different growth, seasonality, noise and occasional level shifts. Both methods use the same rolling forecast origins. For a four-week forecast made at the end of week 20, training ends at week 20 and scoring uses week 24. Error calibration at that origin can use only targets that have already arrived. [Synthetic series and scoring](../planner/forecast/models.py#L104) · [Benchmark](../bench/forecast_win_rate.py#L10)

| Horizon | Service and OD series won | OD pairs won on at least 3 of 5 services | Median baseline WAPE | Median damped Holt WAPE |
| --- | ---: | ---: | ---: | ---: |
| 4 weeks | 81/105 | 21/21 | 4.22% | 3.39% |
| 12 weeks | 40/105 | 4/21 | 10.18% | 10.26% |

Damped Holt beats the baseline across most pairs at four weeks. It misses the same target at twelve weeks. WAPE is total absolute error divided by total actual demand within a series, so each row reports the median of 105 series-level scores. These synthetic scores characterize performance under the supplied demand patterns. An operational forecast evaluation would use independently sourced traffic, seasonally aligned baselines, and a held-out time window reserved from model selection.

```bash
uv run --locked python -m bench.forecast_win_rate
```
