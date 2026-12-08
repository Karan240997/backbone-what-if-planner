"""Verify aligned fitted forecasts feed capacity sizing and saved failure views."""

from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from gen.demo import build_demo
from planner.engine import Demand
from planner.forecast import sizing
from planner.forecast.long_horizon import fit_long_forecast


def test_fitted_sizes_route_the_matching_group_forecast_and_keep_configured_cases(tmp_path: Path) -> None:
    topology, seed = build_demo()
    region_by_site = {site.id: site.region for site in topology.sites}
    with TestClient(create_app(db_path=tmp_path / "available.sqlite3")) as client:
        config = {case["id"]: case for case in client.get("/api/config").json()["growth_cases"]}
        assert config["fitted-p50"]["forecast_percentile"] == "P50"
        assert config["fitted-p90"]["forecast_percentile"] == "P90"
        assert "forecast_percentile" not in config["expected"]
        options = {"horizon_months": 60, "failure_sets": "none", "start_month": "2027-01"}
        center = client.get("/api/baseline/run", params={**options, "growth_case": "fitted-p50"}).json()
        stress = client.get("/api/baseline/run", params={**options, "growth_case": "fitted-p90"}).json()
        declared = client.get(
            "/api/baseline/run", params={"horizon_months": 1, "failure_sets": "none"}
        ).json()
        assert declared["summary"]["demand_gbps"] == pytest.approx(sum(row.gbps for row in seed))
        assert "demand_forecast" not in declared
        assert center["demand_forecast"]["groups"] == 15
        assert center["demand_forecast"]["percentile"] == "P50"
        assert stress["demand_forecast"]["percentile"] == "P90"
        assert not stress["demand_forecast"]["fallback_groups"]
        assert "no network-wide 90th percentile" in stress["demand_forecast"]["assumption"]
        assert stress["provenance"]["input_hash"] != center["provenance"]["input_hash"]
        assert stress["provenance"]["fitted_forecast"]["archive_through"] == "2026-11-01"
        assert stress["summary"]["demand_gbps"] > center["summary"]["demand_gbps"]
        p50_links = {link["link_id"]: link for link in center["links"]}
        assert all(
            link["required_gbps"] >= p50_links[link["link_id"]]["required_gbps"] for link in stress["links"]
        )
        forecast = client.get(
            "/api/forecasts/long-horizon",
            params={
                "service": "media-streaming",
                "region": "APAC",
                "horizon_months": 60,
                "start_month": "2027-01",
            },
        ).json()["forecast"]
        snapshots = [
            client.get(f"/api/runs/{stress['id']}/failures/normal", params={"month_offset": offset}).json()
            for offset in (0, 59)
        ]
        for snapshot, forecast_point in zip(snapshots, (forecast[0], forecast[-1]), strict=True):
            regional_group = [
                row
                for row in snapshot["pairs"]
                if row["service"] == "media-streaming" and region_by_site[row["source"]] == "APAC"
            ]
            assert snapshot["month"] == forecast_point["date"]
            assert sum(row["demand_gbps"] for row in regional_group) == pytest.approx(
                forecast_point["p90_gbps"]
            )
            assert snapshot["delivered_gbps"] + snapshot["stranded_gbps"] == pytest.approx(
                snapshot["total_gbps"]
            )
        assert snapshots[-1]["month"] == "2031-12-01"


def test_sparse_group_uses_declared_central_path_even_in_p90_and_shares_follow_od_weights(
    monkeypatch,
) -> None:
    def sparse_history(service, region, base_gbps, annual_growth, horizon_months, **kwargs):
        return fit_long_forecast(
            [(date(2026, 11, 1), base_gbps)],
            service=service,
            region=region,
            source="test sparse archive",
            fallback_annual_growth=annual_growth,
            horizon_months=horizon_months,
            **kwargs,
        )

    monkeypatch.setattr(sizing, "demo_long_forecast", sparse_history)
    demand = (Demand("a", "b", "media-streaming", 25), Demand("a", "c", "media-streaming", 75))
    month = date(2027, 11, 1)
    result = sizing.fitted_projection(
        demand,
        {"a": "US", "b": "EU", "c": "APAC"},
        {"media-streaming": 0.24},
        "P90",
        start_month=month,
        horizon_months=1,
    )
    first, second = result.distribute(demand, month)
    assert first.gbps == pytest.approx(31)
    assert second.gbps == pytest.approx(93)
    (fallback,) = result.metadata["fallback_groups"]
    assert fallback["region"] == "US"
    assert "Statistical bounds require" in fallback["reason"]
