from datetime import UTC, date, datetime, timedelta
from gzip import open as open_gzip
from io import StringIO
from pathlib import Path

import pytest

from planner.data.counters import CounterPoll, clean_counters
from planner.data.parquet import query_weekly_peaks, write_hourly_snapshot
from planner.data.traffic import (
    TrafficSample,
    aligned_rates,
    hourly_mean_rates,
    read_abilene_week,
    read_geant_matrix,
    read_normalized_csv,
    weekly_busy_hour_p95,
)
from planner.forecast import case_growth, demo_forecast
from planner.forecast.models import rolling_origins
from planner.monitor import demo_calibration, demo_telemetry
from planner.monitor.detector import Event, score_events


def _noncoincident_peaks() -> list[TrafficSample]:
    start = datetime(2026, 11, 30, tzinfo=UTC)
    samples: list[TrafficSample] = []
    for hour in range(7 * 24):
        timestamp = start + timedelta(hours=hour)
        samples.append(TrafficSample(timestamp, "A", "B", "backup", 80 if hour % 24 == 2 else 10))
        samples.append(TrafficSample(timestamp, "A", "B", "media", 90 if hour % 24 == 20 else 5))
    return samples


def test_peak_uses_concurrent_service_rates_and_complete_weeks() -> None:
    samples = _noncoincident_peaks()
    assert weekly_busy_hour_p95(samples, timezone="UTC") == {("A", "B", date(2026, 11, 30)): 100}
    assert weekly_busy_hour_p95(samples[2:], timezone="UTC") == {}
    with pytest.raises(ValueError, match="Duplicate"):
        aligned_rates([samples[0], samples[0]])


@pytest.mark.parametrize(
    ("day", "length"),
    ((datetime(2026, 3, 2, 6, tzinfo=UTC), 167), (datetime(2026, 10, 26, 5, tzinfo=UTC), 169)),
)
def test_busy_hour_preserves_daylight_saving_transitions(day: datetime, length: int) -> None:
    hourly = [
        TrafficSample(day + timedelta(hours=offset), "A", "B", "media", 12) for offset in range(length)
    ]
    assert tuple(weekly_busy_hour_p95(hourly, timezone="America/Chicago").values()) == (12,)


def test_parquet_busy_hour_matches_python(tmp_path: Path) -> None:
    pytest.importorskip("duckdb")
    root = tmp_path / "hourly"
    samples = _noncoincident_peaks()
    write_hourly_snapshot(root, samples)
    assert (root / "sample_date=2026-11-30" / "metric=hourly-demand").is_dir()
    assert query_weekly_peaks(root, timezone="UTC") == weekly_busy_hour_p95(samples, timezone="UTC")
    with pytest.raises(FileExistsError):
        write_hourly_snapshot(root, samples)


def test_subhourly_import_drops_incomplete_hour() -> None:
    stream = StringIO(
        "timestamp,source,destination,service,gbps\n"
        "2026-01-01T00:00:00Z,A,B,media,10\n"
        "2026-01-01T00:30:00Z,A,B,media,20\n"
        "2026-01-01T01:00:00Z,A,B,media,90\n"
    )
    hourly = list(hourly_mean_rates(read_normalized_csv(stream), interval_minutes=30, timezone="UTC"))
    assert [sample.gbps for sample in hourly] == [15]


def test_public_dataset_format_conversion_on_invented_values(tmp_path: Path) -> None:
    pairs = [(f"N{source}", f"N{target}") for source in range(12) for target in range(12)]
    gzip = tmp_path / "X01.gz"
    with open_gzip(gzip, "wt", encoding="ascii") as stream:
        stream.write(" ".join(["375000000", "1", "1", "1", "1"] * len(pairs)) + "\n")
    rates = list(read_abilene_week(gzip, datetime(2004, 3, 1, tzinfo=UTC), pairs))
    assert len(rates) == 144
    assert rates[0].gbps == 1.0
    assert rates[-1].destination == "N11"

    xml = tmp_path / "matrix.xml"
    xml.write_text(
        "<TrafficMatrixFile><info><date>2005-01-01T00:00:00</date><units>"
        '<unit type="bandwidth" value="kbps"/></units></info><IntraTM ASID="1">'
        '<src id="A"><dst id="B">3000000</dst></src></IntraTM></TrafficMatrixFile>',
        encoding="utf-8",
    )
    [sample] = read_geant_matrix(xml, source_timezone="UTC")
    assert sample == TrafficSample(datetime(2005, 1, 1, tzinfo=UTC), "A", "B", "aggregate", 3)


def test_counter_rates_track_duplicate_wrap_gap_and_reset() -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    polls = [
        CounterPoll(start, 2**32 - 5000),
        CounterPoll(start + timedelta(minutes=5), 5000),
        CounterPoll(start + timedelta(minutes=5), 5000),
        CounterPoll(start + timedelta(minutes=15), 35_000),
        CounterPoll(start + timedelta(minutes=20), 50_000, True),
    ]
    result = clean_counters(polls, width_bits=32)
    assert result.quality == {
        "conflicts": 0,
        "duplicates": 1,
        "invalid_rates": 0,
        "missing_polls": 1,
        "resets": 1,
        "wraps": 1,
    }
    assert [rate for _, rate in result.rates] == pytest.approx([10_000 * 8 / 300e9, 30_000 * 8 / 600e9])


def test_forecast_origins_include_only_values_before_target() -> None:
    history = list(range(30))

    def last(known: object, horizon: int) -> float:
        assert isinstance(known, list)
        return float(known[-1])

    results = rolling_origins(history, last, horizon=4)
    assert results[0] == (19, 15, 19)
    assert results[-1] == (29, 25, 29)


def test_demo_forecast_bounds_and_growth() -> None:
    report = demo_forecast(horizon_weeks=26)
    assert len(report["history"]) == 96
    assert len(report["forecast"]) == 26
    assert all(0 <= point["p50_gbps"] <= point["p90_gbps"] for point in report["forecast"])
    assert {row["horizon_weeks"] for row in report["backtests"]} == {1, 4, 12}
    assert case_growth(100, 0.40, 24) == pytest.approx(196)


def test_pair_histories_are_independently_seeded_and_reproducible() -> None:
    first = demo_forecast(series_key="SJC:ICN")
    second = demo_forecast(series_key="SEA:NRT")
    assert first["history"] != second["history"]
    assert first == demo_forecast(series_key="SJC:ICN")


def test_advanced_models_use_equal_backtest_origins() -> None:
    pytest.importorskip("statsmodels")
    pytest.importorskip("sklearn")
    report = demo_forecast(advanced=True)
    models = {row["model"] for row in report["backtests"]}
    assert models == {
        "Recent median",
        "Damped Holt trend",
        "Seasonal Holt-Winters",
        "Histogram gradient boosting",
    }
    assert {row["samples"] for row in report["backtests"] if row["horizon_weeks"] == 12} == {41}


def test_calibration_and_outage_replay() -> None:
    report = demo_calibration()
    assert report["median_error"] > 0.40
    assert report["calibrated_median_error"] < 0.05
    assert [row["modeled_gbps"] for row in report["outage_replay"]] == [0, 0, 160, 160]


def test_telemetry_detector_scores_true_predicted_and_missed_incidents() -> None:
    from gen.demo import demo_topology

    report = demo_telemetry(rows=100)
    topology = demo_topology()
    links = {link.id: link for link in topology.links}
    site_regions = {site.id: site.region for site in topology.sites}
    assert len(report["series"]) == len(links) == len({item["id"] for item in report["series"]})
    for series in report["series"]:
        link = links[series["id"]]
        assert series["label"] == f"{link.source} → {link.target}"
        assert site_regions[link.source] == series["region"]
    score = report["scoring"]
    assert score["precision"] == score["recall"] == 0.75
    assert score["median_detection_minutes"] == 10
    assert (score["true_positives"], score["false_positives"], score["false_negatives"]) == (3, 1, 1)
    empty = score_events([], [Event("A", 0, 5, 0, "truth")], 5)
    assert empty["precision"] is None
    assert empty["recall"] == 0
