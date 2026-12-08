# Weekly forecast backtest across the demo topology

The design calls for beating the baseline across most traffic pairs at both four and twelve weeks. This comparison uses the recent-four-week median as the implemented baseline and fixes damped Holt as the challenger before scoring. Each series uses a deterministic synthetic profile with independently varied growth, seasonality, noise, and occasional regime shifts. Backtests score the same chronological forecast origins for both methods and calibrate using only residuals available at each origin.

| Horizon | Service and OD series won | OD pairs won across at least 3 of 5 services | Median WAPE, baseline | Median WAPE, damped Holt |
| --- | ---: | ---: | ---: | ---: |
| 4 weeks | 81/105 | 21/21 | 4.22% | 3.39% |
| 12 weeks | 40/105 | 4/21 | 10.18% | 10.26% |

The four-week target is met in this synthetic check. The twelve-week target is missed. A single service's favorable comparison on the forecast screen can coexist with the baseline winning most longer-horizon series. For production model selection, compare seasonally aligned baselines and candidate models against a separate set of historical windows. This benchmark measures weekly synthetic series. The Abilene archive replay separately validates routing on real measured demand.

```bash
uv run python -m bench.forecast_win_rate
```
