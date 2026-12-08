# Monthly busy-hour forecast and capacity inputs

The forecast explorer fits an annualized growth rate by service and origin region. It produces monthly demand estimates for 1 to 60 months. The planner can also size links with configured growth scenarios.

## Build the demand target

Sum concurrent service rates for the same origin and destination, then find the largest hourly mean within each local day. For example, backups and streaming peak at different times.

| Local time | Backups | Streaming | Total |
| --- | ---: | ---: | ---: |
| 02:00 | 80 Gbps | 5 Gbps | 85 Gbps |
| 20:00 | 10 Gbps | 90 Gbps | 100 Gbps |

The day's busy hour is 100 Gbps when all other hours are lower. Adding the two individual service peaks would give 170 Gbps, a load that never occurred in this example. Compute the P95 of those daily busy-hour rates across a complete month. The ingestion functions check the hourly grid and account for 23- and 25-hour days when clocks change. Check coverage of expected service feeds upstream, since the presence of an hourly aggregate alone cannot prove all its services were reported. [Aligned rates](../planner/data/traffic.py) · [Monthly completeness](../planner/data/traffic.py) · [Weekly DuckDB equivalent](../planner/data/busy_hour.sql)

The demo generates daily busy-hour rates directly for each service and origin region, using the same service and regional scales as the planning topology. The generator combines drift, seasonality and seeded noise into 59 monthly P95 observations ending in November 2026. [Demo history](../planner/forecast/long_horizon.py)

### Across regions

The calculation above aligns services **within a pair**. Taking a P95 busy hour separately for each pair or region loses the timestamp of its peak. The Pacific planning scenario assumes its configured starting rates occur together, then grows that single vector once per month. Fitted sizing similarly applies each group estimate together in one monthly snapshot. Differences between US and APAC local peak hours are unmodeled. To estimate coincident link demand from actual observations, route all pairs at each common UTC interval first, then summarize each link's resulting time series. The Abilene replay uses this common-clock principle when selecting its network busy hour. [Worked peak example and input origins](data-sources.md#which-peaks-are-simultaneous)

## Fit the monthly trend

The model fits $\log y_t = \alpha + \beta t + \epsilon_t$, where $t$ counts calendar months. Annual growth is $e^{12\beta}-1$. A fitted 40% annual rate multiplies the trend by about 5.38 after five years.

P50 is the median demand estimate for a future month. P10 and P90 reflect residual variation and estimated trend uncertainty on the log scale. The annual growth interval is a separate approximate two-sided 90% confidence interval for the fitted rate. These estimates assume independent normal log residuals and a stable slope. Demand shifts such as a new application launch can be represented explicitly in a scenario. [Trend and interval calculation](../planner/forecast/long_horizon.py)

Rolling origins fit only the observations available at each cutoff and score 12 and 24 months ahead. The generated APAC streaming history estimates 40.1% annual growth. Its 12-month WAPE is 5.1%, with 95.8% of actuals at or below the P90 bound over 24 origins. Its 24-month WAPE is 6.4% and its observed upper-bound coverage is 100% over 12 origins. Treat the 24-month coverage as a result for a small generated sample. [Rolling backtest](../planner/forecast/long_horizon.py)

With fewer than 24 observations or a zero-valued target, the model projects the latest observed value at the declared rate. Its P10 and P90 are unavailable for that history. [Fit eligibility](../planner/forecast/long_horizon.py)

## Allocate projected demand to routes

Select **Fitted P50** or **Fitted P90 stress** in the workspace. For each month, the planner allocates the forecast total of each service and origin region across site pairs by their starting demand shares. For example, a regional service forecast of 300 Gbps and starting shares of 60% and 40% produce two demands of 180 and 120 Gbps. The group total is assigned once, including demand toward another region. The planner routes one combined demand vector through normal forwarding and each selected failure. [Group totals and allocation](../planner/forecast/sizing.py)

**Fitted P50** applies each group's median. **Fitted P90 stress** applies the upper bounds of all groups in the same month. Because cross-group dependence is unmodeled, the resulting link loads have no network-wide percentile. P95 describes the historical busy-hour target. P50 or P90 describes the future estimate of that target. [Sizing provenance](../planner/forecast/sizing.py)

The run records the model, source, archive cutoff, selected percentile and input hash. It lists any group using the declared-rate fallback. A 60-month run starting in January 2027 sizes January 2027 through December 2031, using the same fixed training history. [Projection construction](../planner/forecast/sizing.py)

### Why January starts at a different level

**Expected growth starts at 1,085.0 Gbps in January 2027. Fitted P50 starts at 1,200.5 Gbps.** Both totals measure offered demand across all pairs. Expected growth starts at the 105 declared service/pair rates with zero months of growth applied. Fitted P50 uses those rates to set the scale of 15 separate histories (five services × three origin regions). Each history includes trend, seasonality and seeded variation. The generator first takes a P95 across daily busy-hour rates within each month. The model fits a log-linear trend to those monthly values.

The last history month is **November 2026**. Its 15 monthly P95 values sum to **1,101.9 Gbps**. The fitted group medians sum to **1,177.4 Gbps in December** and **1,200.5 Gbps in January**. Each January group forecast is distributed across site pairs by their starting shares. The fit has its own level and slope, with no constraint that the sum must equal the declared January starting snapshot. The difference combines the busy-hour target, the fitted levels and the time from the history cutoff. It cannot be interpreted as a measured jump in January traffic. [History generation and trend fit](../planner/forecast/long_horizon.py) · [Group allocation](../planner/forecast/sizing.py)

## Reproduce a forecast

```text
GET /api/forecasts/long-horizon?service=media-streaming&region=APAC&horizon_months=60
GET /api/forecasts/long-horizon?service=media-streaming&region=APAC&start_month=2027-01&horizon_months=60
POST /api/scenarios/baseline/runs
Content-Type: application/json

{"growth_case":"fitted-p90","horizon_months":60}
```

To fit your own history, give `fit_long_forecast` one P95 demand observation per calendar month. [Forecast entry point](../planner/forecast/long_horizon.py)

### Why the January projections start at different levels

The declared January 2027 starting vector sums to **1,085.0 Gbps**. Across the 15 fitted histories, the last observed monthly P95s sum to **1,101.9 Gbps** in November 2026. The central projections sum to **1,177.4 Gbps** for December and **1,200.5 Gbps** for January. The generator uses the declared volumes as a scale for daily variation. The fitted model estimates a trend from those monthly percentiles; it does not force its January forecast back to the declared starting total.
