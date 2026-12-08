# Fitting a monthly busy-hour forecast

The long-horizon forecast explorer fits an annualized growth rate by service and originating region. It exposes monthly central estimates and uncertainty bands for 1 to 60 months. The planner can size capacity with those fitted forecasts or with the configured low, expected, and high growth scenarios.

## From demand to a target

Aggregate service rates for a source–destination pair at the same timestamp before looking for a busy hour. Then find each local day's maximum hourly average and compute the 95th percentile of daily busy hours within a complete calendar month. The implementation in `planner/data/traffic.py` handles 23- and 25-hour daylight-saving days and drops incomplete months.

The demo synthesizes daily busy-hour rates for each service and originating region. Those generated daily peaks are aggregated into 59 monthly P95 observations ending in November 2026. The service and regional scales come from the same seeded topology demand used by the planner. The synthetic history includes known drift, seasonality, and noise. The history and backtest scores demonstrate how the workflow behaves under controlled assumptions.

## Fit and uncertainty

Fit (\log y_t = \alpha + \beta t + \epsilon_t), where (t) is a calendar month index. Convert the fitted monthly slope to annual growth with (e^{12\beta}-1). A fitted 40% yearly rate multiplies the trend by about 1.4 each year, so the year-five multiplier is about 5.38.

The P50 is the median of the fitted log-normal predictive distribution. P10 and P90 add log-scale residual uncertainty and uncertainty in the fitted slope. The annual growth interval is a separate approximate two-sided 90% interval for the slope. Both intervals assume independent, normal log residuals and a stable trend. Policy changes, rehoming, and new services are handled as explicit scenarios. They are outside the model's reported uncertainty.

The held-out rolling backtest fits only months observed by each forecast origin, then measures WAPE and upper-bound coverage 12 and 24 months ahead. The demo APAC streaming series yields estimated annual growth of 40.1% with 12- and 24-month WAPE of 5.1% and 6.4%. P90 coverage is 95.8% and 100%, respectively, across 24 and 12 forecast origins. These estimates vary by series and window, and the 24-month sample is small.

When there are fewer than 24 observations, or the input includes zero demand that cannot be logged, the forecast uses the last observed level and declared annual rate. P10 and P90 are unavailable in that case. Operators should treat statistics from sparse or structurally changed histories with care.

## Use the fitted forecasts for sizing

Select **Fitted P50** or **Fitted P90 stress** in the workspace demand growth control. Both cases use the synthetic monthly archive through November 2026. For each calendar month in a run, the planner allocates each service and origin-region forecast to its directed site pairs using their shares of the starting demand. It routes the resulting demand vector together through normal operation and each selected failure. Every group total is allocated once, including traffic that crosses into another region. Site-pair shares stay fixed through the forecast.

**Fitted P50** uses each group's forecast median. **Fitted P90 stress** applies all group P90 bounds together. The stress case assumes those modeled upper values occur simultaneously in the planning snapshot. The model does not estimate cross-group dependence or a percentile for total link load. A link that meets this stress test therefore has no claimed 90% coverage. The P95 busy-hour target describes how historical demand is summarized. P50 and P90 describe uncertainty when forecasting that monthly target.

A group with sparse or zero-containing history uses the declared-rate central fallback in either sizing case. The run response lists each fallback group. Traffic absent from the starting demand has no fitted site-pair allocation. The structured demand request can add that traffic explicitly. Use a configured growth scenario to apply custom annual service rates.

Run provenance records the model and source versions, archive cutoff, selected percentile, and input hash. The windows are calendar-aligned. A 60-month run starting in January 2027 sizes January 2027 through December 2031. Fitting uses only the fixed archive regardless of the selected planning start date.

## Reproduce a forecast

```text
GET /api/forecasts/long-horizon?service=media-streaming&region=APAC&horizon_months=60
GET /api/forecasts/long-horizon?service=media-streaming&region=APAC&start_month=2027-01&horizon_months=60
GET /api/baseline/run?growth_case=fitted-p90&horizon_months=60
```

The generic `fit_long_forecast` function also accepts caller-supplied monthly P95 observations. The traffic and Parquet ingestion paths can be used to construct observed targets when authorized archives are available.
