"""Normalize traffic rates before computing concurrent planning peaks."""

from __future__ import annotations

import csv
import gzip
from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from math import isfinite
from pathlib import Path
from typing import Iterable, Iterator, TextIO
from xml.etree import ElementTree
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class TrafficSample:
    timestamp: datetime
    source: str
    destination: str
    service: str
    gbps: float

    def __post_init__(self) -> None:
        if self.timestamp.utcoffset() is None:
            raise ValueError("Traffic timestamps require a timezone")
        if not self.source or not self.destination or not self.service:
            raise ValueError("Source, destination and service are required")
        if not isfinite(self.gbps) or self.gbps < 0:
            raise ValueError("Gbps must be finite and nonnegative")


def read_normalized_csv(stream: TextIO) -> Iterator[TrafficSample]:
    """Read timestamp, source, destination, service and gbps from a CSV."""
    reader = csv.DictReader(stream)
    required = {"timestamp", "source", "destination", "service", "gbps"}
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError(f"Expected CSV columns: {', '.join(sorted(required))}")
    for line, row in enumerate(reader, start=2):
        try:
            timestamp = datetime.fromisoformat(row["timestamp"])
            yield TrafficSample(
                timestamp,
                row["source"].strip(),
                row["destination"].strip(),
                row["service"].strip(),
                float(row["gbps"]),
            )
        except (TypeError, ValueError, AttributeError) as error:
            raise ValueError(f"Traffic CSV line {line}: {error}") from error


def read_abilene_week(
    path: Path,
    week_start: datetime,
    pairs_in_file_order: Iterable[tuple[str, str]],
) -> Iterator[TrafficSample]:
    """Read a caller-supplied Abilene X*.gz week in documented demand order.

    The original format contains five estimates for each of 144 pairs per row.
    The first field of each group is the measured volume in 100-byte units per
    five-minute interval. The caller provides the dated archive's clock basis.
    """
    pairs = tuple(pairs_in_file_order)
    if len(pairs) != 144 or len(set(pairs)) != 144:
        raise ValueError("Supply all 144 distinct Abilene pairs in file order")
    if week_start.utcoffset() is None:
        raise ValueError("Supply a timezone-aware Abilene week start")
    with gzip.open(path, "rt", encoding="ascii") as stream:
        for interval, line in enumerate(stream):
            fields = line.split()
            if len(fields) != 720:
                raise ValueError(f"Abilene row {interval + 1}: expected 720 fields")
            timestamp = week_start.astimezone(UTC) + timedelta(minutes=5 * interval)
            for pair, field in zip(pairs, fields[::5], strict=True):
                source, destination = pair
                gbps = float(field) * 800 / (300 * 1e9)
                yield TrafficSample(timestamp, source, destination, "aggregate", gbps)


def read_geant_matrix(path: Path, *, source_timezone: str) -> Iterator[TrafficSample]:
    """Read one caller-supplied GÉANT TOTEM XML matrix with rates in Gbps."""
    root = ElementTree.parse(path).getroot()
    metadata = root.find("info")
    matrix = root.find("IntraTM")
    if root.tag != "TrafficMatrixFile" or metadata is None or matrix is None:
        raise ValueError("Expected a TOTEM intradomain traffic matrix")
    unit = metadata.find("units/unit")
    units = {"bps": 1e-9, "kbps": 1e-6, "mbps": 1e-3, "gbps": 1.0, "tbps": 1e3}
    bandwidth = unit.get("value", "").lower() if unit is not None else ""
    if unit is None or unit.get("type") != "bandwidth" or bandwidth not in units:
        raise ValueError("Expected a known TOTEM bandwidth unit")
    timestamp = datetime.fromisoformat(metadata.findtext("date", ""))
    if timestamp.utcoffset() is None:
        timestamp = timestamp.replace(tzinfo=ZoneInfo(source_timezone))
    for source in matrix.findall("src"):
        for target in source.findall("dst"):
            yield TrafficSample(
                timestamp.astimezone(UTC),
                source.get("id", ""),
                target.get("id", ""),
                "aggregate",
                float(target.text or "") * units[bandwidth],
            )


def hourly_mean_rates(
    samples: Iterable[TrafficSample], *, interval_minutes: int, timezone: str
) -> Iterator[TrafficSample]:
    """Average frequent, regular rate samples into complete hours per service."""
    if interval_minutes <= 0 or 60 % interval_minutes:
        raise ValueError("Sample cadence must divide one hour")
    zone = ZoneInfo(timezone)
    groups: dict[tuple[datetime, str, str, str], dict[datetime, float]] = defaultdict(dict)
    for sample in samples:
        real_time = sample.timestamp.astimezone(UTC)
        local = real_time.astimezone(zone)
        if local.minute % interval_minutes or local.second or local.microsecond:
            raise ValueError("Traffic sample deviates from the declared interval grid")
        hour = local.replace(minute=0).astimezone(UTC)
        key = hour, sample.source, sample.destination, sample.service
        if real_time in groups[key]:
            raise ValueError(f"Duplicate traffic sample: {key}")
        groups[key][real_time] = sample.gbps
    count = 60 // interval_minutes
    for (hour, source, destination, service), intervals in sorted(groups.items()):
        if len(intervals) == count:
            yield TrafficSample(hour, source, destination, service, sum(intervals.values()) / count)


def aligned_rates(
    samples: Iterable[TrafficSample],
) -> dict[tuple[str, str, datetime], float]:
    """Sum services within a pair and UTC interval, rejecting duplicate samples."""
    seen: set[tuple[str, str, str, datetime]] = set()
    totals: dict[tuple[str, str, datetime], float] = defaultdict(float)
    for sample in samples:
        timestamp = sample.timestamp.astimezone(UTC)
        identity = sample.source, sample.destination, sample.service, timestamp
        if identity in seen:
            raise ValueError(f"Duplicate traffic sample: {identity}")
        seen.add(identity)
        totals[sample.source, sample.destination, timestamp] += sample.gbps
    return dict(totals)


def quantile(values: Iterable[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered or not 0 <= probability <= 1:
        raise ValueError("A quantile requires data and a probability in [0, 1]")
    rank = (len(ordered) - 1) * probability
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (rank - lower) * (ordered[upper] - ordered[lower])


def daily_busy_hours(
    samples: Iterable[TrafficSample], *, timezone: str
) -> dict[tuple[str, str, date], float]:
    """Return each complete local day's busiest observed hourly mean rate."""
    zone = ZoneInfo(timezone)
    daily: dict[tuple[str, str, date], list[float]] = defaultdict(list)
    for (source, destination, timestamp), gbps in aligned_rates(samples).items():
        local = timestamp.astimezone(zone)
        if local.minute or local.second or local.microsecond:
            raise ValueError("Busy hours require hourly observations on the local hour")
        daily[source, destination, local.date()].append(gbps)

    peaks = {}
    for (source, destination, local_day), intervals in daily.items():
        midnight = datetime.combine(local_day, datetime.min.time(), tzinfo=zone)
        next_midnight = midnight + timedelta(days=1)
        # Local midnight boundaries can be 23 or 25 actual hours apart.
        elapsed = next_midnight.astimezone(UTC) - midnight.astimezone(UTC)
        if len(intervals) != elapsed // timedelta(hours=1):
            continue
        peaks[source, destination, local_day] = max(intervals)
    return peaks


def weekly_busy_hour_p95(
    samples: Iterable[TrafficSample], *, timezone: str
) -> dict[tuple[str, str, date], float]:
    """Return the P95 of daily busy hours for complete local ISO weeks."""
    weekly: dict[tuple[str, str, date], list[float]] = defaultdict(list)
    for (source, destination, local_day), rate in daily_busy_hours(samples, timezone=timezone).items():
        week = local_day - timedelta(days=local_day.weekday())
        weekly[source, destination, week].append(rate)
    return {key: quantile(values, 0.95) for key, values in weekly.items() if len(values) == 7}


def monthly_busy_hour_p95(
    samples: Iterable[TrafficSample], *, timezone: str
) -> dict[tuple[str, str, date], float]:
    """Return the P95 of daily busy hours for complete local calendar months."""
    monthly: dict[tuple[str, str, date], list[float]] = defaultdict(list)
    for (source, destination, local_day), rate in daily_busy_hours(samples, timezone=timezone).items():
        monthly[source, destination, local_day.replace(day=1)].append(rate)
    return {
        key: quantile(values, 0.95)
        for key, values in monthly.items()
        if len(values) == monthrange(key[2].year, key[2].month)[1]
    }
