"""Interface counter cleaning with explicit gaps, resets and wraps."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import Iterable


@dataclass(frozen=True)
class CounterPoll:
    timestamp: datetime
    octets: int
    discontinuity: bool = False


@dataclass(frozen=True)
class CleanCounters:
    rates: list[tuple[datetime, float]]
    quality: dict[str, int]


def clean_counters(
    polls: Iterable[CounterPoll],
    *,
    period_minutes: int = 5,
    width_bits: int = 64,
    max_gbps: float | None = None,
) -> CleanCounters:
    """Derive interface rates from cumulative octets and report rejected intervals."""
    if period_minutes <= 0 or width_bits not in (32, 64):
        raise ValueError("Counter width must be 32 or 64 bits and cadence must be positive")
    if max_gbps is not None and (not isfinite(max_gbps) or max_gbps <= 0):
        raise ValueError("Maximum physical rate must be finite and positive")

    modulus = 1 << width_bits
    period = timedelta(minutes=period_minutes)
    quality: dict[str, int] = defaultdict(
        int,
        {
            key: 0
            for key in ("duplicates", "conflicts", "missing_polls", "resets", "wraps", "invalid_rates")
        },
    )
    unique: dict[datetime, tuple[int, bool] | None] = {}
    for poll in polls:
        if poll.timestamp.utcoffset() is None:
            raise ValueError("Counter timestamps require a timezone")
        if not 0 <= poll.octets < modulus:
            raise ValueError("Octet counter exceeds its configured width")
        timestamp = poll.timestamp.astimezone(UTC)
        entry = (poll.octets, poll.discontinuity)
        if timestamp in unique:
            quality["duplicates"] += 1
            if unique[timestamp] is not None and unique[timestamp] != entry:
                quality["conflicts"] += 1
                # A conflicting reading invalidates both deltas adjacent to this poll.
                unique[timestamp] = None
        else:
            unique[timestamp] = entry

    previous_time: datetime | None = None
    previous_octets: int | None = None
    rates: list[tuple[datetime, float]] = []
    for timestamp, sample in sorted(unique.items()):
        elapsed = timestamp - previous_time if previous_time is not None else period
        if elapsed > period:
            quality["missing_polls"] += max(0, elapsed // period - 1)
        previous_time = timestamp

        if sample is None:
            previous_octets = None
            continue
        octets, discontinuity = sample
        prior_octets, previous_octets = previous_octets, octets
        if discontinuity:
            quality["resets"] += 1
            continue
        if prior_octets is None or elapsed > 2 * period:
            continue

        delta = octets - prior_octets
        # Only a near-boundary transition supports treating a decrease as a single wrap.
        wrapped = delta < 0 and prior_octets >= modulus * 9 // 10 and octets <= modulus // 10
        if wrapped:
            delta += modulus
        elif delta < 0:
            quality["resets"] += 1
            continue

        gbps = delta * 8 / elapsed.total_seconds() / 1e9
        if max_gbps is not None and gbps > max_gbps:
            quality["invalid_rates"] += 1
            continue
        if wrapped:
            quality["wraps"] += 1
        rates.append((timestamp, gbps))
    return CleanCounters(rates, dict(quality))
