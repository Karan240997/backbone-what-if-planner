"""Reproducible link and application telemetry for the planner demo."""

from datetime import UTC, datetime, timedelta
from itertools import zip_longest
from math import cos, pi
from random import Random
from statistics import median
from typing import TypedDict

from gen.demo import demo_topology
from planner.data.counters import CounterPoll, clean_counters

from .detector import DetectionScore, Event, detect_hot, detect_seasonal, score_events


class Series(TypedDict):
    id: str
    label: str
    region: str
    cluster: str
    values: list[float]
    scaled: list[float]
    anomaly_indices: list[int]


class Alert(TypedDict):
    id: str
    series_id: str
    label: str
    severity: str
    start_index: int
    end_index: int
    start: str
    detected_at: str


class ApplicationPoint(TypedDict):
    timestamp: str
    utilization: float
    requests_per_second: int
    p95_ms: float
    p99_ms: float
    error_rate: float


class ApplicationSeries(TypedDict):
    service: str
    region: str
    series_id: str
    values: list[ApplicationPoint]


class Telemetry(TypedDict):
    source: str
    timestamps: list[str]
    series: list[Series]
    alerts: list[Alert]
    scoring: DetectionScore
    health: dict[str, int]
    applications: list[ApplicationSeries]


REGIONS = ("US", "EU", "APAC")
PROFILE_NAMES = ("Evening peak", "Business hours", "Overnight")
PATTERN_HOURS = (20, 11, 3)
INTERVAL = timedelta(minutes=5)
# Include a weak incident and a benign shift to exercise misses and false alarms in the scoring.
EXAMPLE_EVENTS = (
    (0, 1 / 5, 0.25, "Rerouted traffic"),
    (1, 1 / 3, -0.25, "Fiber cut"),
    (3, 1 / 2, 0.20, "Launch spike"),
    (6, 2 / 3, 0.04, "Low-amplitude shift"),
    (7, 3 / 4, 0.20, None),
)


def _counter_quality(start: datetime) -> dict[str, int]:
    """Build a small poll fixture containing a wrap, gap, reset and duplicate."""
    modulus = 2**32
    timestamps = [start + index * INTERVAL for index in range(7)]
    polls = [
        CounterPoll(timestamps[0], modulus - 10_000_000),
        CounterPoll(timestamps[1], 15_000_000),
        CounterPoll(timestamps[1], 15_000_000),
        CounterPoll(timestamps[3], 38_000_000),
        CounterPoll(timestamps[4], 500_000, discontinuity=True),
        CounterPoll(timestamps[5], 11_000_000),
        CounterPoll(timestamps[6], 22_000_000),
    ]
    result = clean_counters(polls, width_bits=32)
    return {"valid_rates": len(result.rates), **result.quality}


def _reference(row: int, region: int, timestamp: datetime) -> float:
    cluster = row // len(REGIONS) % len(PROFILE_NAMES)
    hour = timestamp.hour + timestamp.minute / 60 + (-8, 1, 9)[region]
    amplitude = 0.11 + row % 5 * 0.012
    return 0.38 + row % 11 * 0.025 + amplitude * cos(2 * pi * (hour - PATTERN_HOURS[cluster]) / 24)


def demo_telemetry(rows: int = 100, periods: int = 48) -> Telemetry:
    """Generate up to one seeded interface profile per baseline link, limited by rows."""
    if not 1 <= rows <= 1000 or not 8 <= periods <= 288:
        raise ValueError("Telemetry supports 1 to 1,000 rows and 8 to 288 periods")
    start = datetime(2026, 12, 3, 15, tzinfo=UTC)
    times = [start + index * INTERVAL for index in range(periods)]
    timestamps = [timestamp.isoformat() for timestamp in times]
    result: list[Series] = []
    detections: list[Event] = []
    hot_links: list[Event] = []
    truth: list[Event] = []
    events = {row: (offset, delta, label) for row, offset, delta, label in EXAMPLE_EVENTS}
    applications: list[ApplicationSeries] = []

    topology = demo_topology()
    site_regions = {site.id: site.region for site in topology.sites}
    by_region = [
        [link for link in topology.links if site_regions[link.source] == region] for region in REGIONS
    ]
    # Interleave source regions, so a small row limit still exercises multiple load profiles.
    inventory = [link for group in zip_longest(*by_region) for link in group if link is not None]
    for row, link in enumerate(inventory[:rows]):
        rng = Random(f"telemetry-v1:{row}")
        region = REGIONS.index(site_regions[link.source])
        cluster = row // len(REGIONS) % len(PROFILE_NAMES)
        series_id = link.id
        label = f"{link.source} → {link.target}"
        reference = [_reference(row, region, timestamp) for timestamp in times]
        reference_days = [[level + rng.gauss(0, 0.010) for level in reference] for _ in range(7)]
        observed = [level + rng.gauss(0, 0.013) for level in reference]
        if row in events:
            offset, delta, event_label = events[row]
            first = int(periods * offset)
            after = min(periods, first + max(4, periods // 9))
            for index in range(first, after):
                observed[index] = max(0.0, observed[index] + delta)
            if event_label is not None:
                truth.append(Event(series_id, first, after - 1, first, event_label))

        flagged = detect_seasonal(series_id, observed, reference_days)
        detections.extend(flagged)
        hot_links.extend(detect_hot(series_id, observed))
        scale = median(observed)
        result.append(
            {
                "id": series_id,
                "label": label,
                "region": REGIONS[region],
                "cluster": PROFILE_NAMES[cluster],
                "values": [round(value, 5) for value in observed],
                "scaled": [round(value / scale, 5) for value in observed],
                "anomaly_indices": [
                    index for event in flagged for index in range(event.start_index, event.end_index + 1)
                ],
            }
        )
        if row < len(REGIONS):
            kpis: list[ApplicationPoint] = []
            for timestamp, utilization in zip(timestamps, observed, strict=True):
                congestion = max(utilization - 0.70, 0.0)
                p95 = 17 + 270 * congestion**1.4
                kpis.append(
                    {
                        "timestamp": timestamp,
                        "utilization": round(utilization, 5),
                        "requests_per_second": round(15_000 * utilization),
                        "p95_ms": round(p95, 2),
                        "p99_ms": round(1.38 * p95, 2),
                        "error_rate": round(0.004 + 0.15 * congestion**1.7, 5),
                    }
                )
            applications.append(
                {
                    "service": "media-streaming",
                    "region": REGIONS[region],
                    "series_id": series_id,
                    "values": kpis,
                }
            )

    alerts: list[Alert] = []
    for event in sorted([*detections, *hot_links], key=lambda item: (item.detected_index, item.series_id)):
        alerts.append(
            {
                "id": f"alert-{len(alerts) + 1:03d}",
                "series_id": event.series_id,
                "label": event.label,
                "severity": "warning" if event.label == "Hot link" else "info",
                "start_index": event.start_index,
                "end_index": event.end_index,
                "start": timestamps[event.start_index],
                "detected_at": timestamps[event.detected_index],
            }
        )
    return {
        "source": "baseline-interface-profiles-v2",
        "timestamps": timestamps,
        "series": sorted(result, key=lambda item: item["cluster"]),
        "alerts": alerts,
        "scoring": score_events(detections, truth, 5),
        "health": _counter_quality(start),
        "applications": applications,
    }
