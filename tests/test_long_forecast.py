from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from planner.data.traffic import TrafficSample, monthly_busy_hour_p95
from planner.forecast.long_horizon import demo_long_forecast, fit_long_forecast


def test_monthly_target_aggregates_concurrent_hours_first() -> None:
    month = datetime(2024, 2, 1, tzinfo=UTC)
    observations = []
    for step in range(29 * 24):
        timestamp = month + timedelta(hours=step)
        observations.extend(
            (
                TrafficSample(timestamp, "A", "B", "backup", 80 if step % 24 == 1 else 15),
                TrafficSample(timestamp, "A", "B", "streaming", 100 if step % 24 == 20 else 20),
            )
        )
    assert monthly_busy_hour_p95(observations, timezone="UTC") == {("A", "B", month.date()): 115}
    assert monthly_busy_hour_p95(observations[2:], timezone="UTC") == {}


def test_log_fit_recovers_known_growth_and_preserves_interval_order() -> None:
    observations = [
        (date(2023 + step // 12, step % 12 + 1, 1), 10 * 1.21 ** (step / 12)) for step in range(36)
    ]
    result = fit_long_forecast(
        observations,
        service="streaming",
        region="EU",
        source="closed-form case",
        horizon_months=12,
        fallback_annual_growth=0.10,
    )
    assert result["model"] == "Log-linear growth"
    assert result["annual_growth_rate"] == pytest.approx(0.21)
    point = result["forecast"][0]
    assert point["date"] == "2026-01-01"
    assert point["p50_gbps"] == pytest.approx(10 * 1.21**3)
    assert point["p10_gbps"] is not None and point["p90_gbps"] is not None
    assert point["p10_gbps"] <= point["p50_gbps"] <= point["p90_gbps"]


def test_sparse_history_uses_declared_growth_and_unavailable_percentiles() -> None:
    result = fit_long_forecast(
        [(date(2026, 1, 1), 100.0)],
        service="streaming",
        region="US",
        source="short case",
        horizon_months=12,
        fallback_annual_growth=0.18,
    )
    assert result["model"] == "Declared growth fallback"
    assert result["annual_growth_interval"] is None
    assert result["forecast"][-1]["p50_gbps"] == pytest.approx(118)
    assert result["forecast"][-1]["p90_gbps"] is None
    assert not result["backtests"]


def test_demo_reports_realized_coverage_and_per_region_growth() -> None:
    apac = demo_long_forecast("media-streaming", "APAC", 100, 0.35, 60)
    eu = demo_long_forecast("media-streaming", "EU", 100, 0.35, 60)
    assert [score["horizon_months"] for score in apac["backtests"]] == [12, 24]
    assert all(0 <= score["p90_coverage"] <= 1 for score in apac["backtests"])
    assert apac["annual_growth_rate"] > eu["annual_growth_rate"]
    assert len(apac["forecast"]) == 60


def test_api_returns_region_long_horizon_model(tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "planner.sqlite3")) as client:
        result = client.get("/api/forecasts/long-horizon?region=eu&horizon_months=36")
    assert result.status_code == 200
    assert result.json()["region"] == "EU"
    assert result.json()["source"] == "synthetic-monthly-busy-hours-v1"
    assert len(result.json()["forecast"]) == 36
