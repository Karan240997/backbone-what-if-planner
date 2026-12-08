"""Detect seasonal deviations and score them against labeled incidents."""

from dataclasses import dataclass
from statistics import median
from typing import Sequence, TypedDict


@dataclass(frozen=True)
class Event:
    series_id: str
    start_index: int
    end_index: int
    detected_index: int
    label: str


class DetectionScore(TypedDict):
    precision: float | None
    recall: float | None
    median_detection_minutes: float | None
    true_positives: int
    false_positives: int
    false_negatives: int


def detect_seasonal(
    series_id: str,
    values: Sequence[float],
    reference_days: Sequence[Sequence[float]],
    *,
    min_intervals: int = 3,
) -> list[Event]:
    """Flag persistent deviations from a median for the same clock slot."""
    if min_intervals <= 0 or len(reference_days) < 3:
        raise ValueError("Require positive event duration and at least three reference days")
    if any(len(day) != len(values) for day in reference_days):
        raise ValueError("Reference days must align with observation slots")

    flagged: list[bool] = []
    for value, references in zip(values, zip(*reference_days, strict=True), strict=True):
        typical = median(references)
        mad = median(abs(reference - typical) for reference in references)
        flagged.append(abs(value - typical) > max(0.065, 5 * 1.4826 * mad))
    return _contiguous_events(series_id, flagged, min_intervals, "Seasonal deviation")


def detect_hot(series_id: str, values: Sequence[float], *, threshold: float = 0.80) -> list[Event]:
    return _contiguous_events(series_id, [value > threshold for value in values], 3, "Hot link")


def _contiguous_events(series_id: str, flags: list[bool], min_intervals: int, label: str) -> list[Event]:
    result: list[Event] = []
    start = 0
    for end, flagged in enumerate([*flags, False]):
        if flagged:
            continue
        if end - start >= min_intervals:
            result.append(Event(series_id, start, end - 1, start + min_intervals - 1, label))
        start = end + 1
    return result


def score_events(
    detections: Sequence[Event], labels: Sequence[Event], period_minutes: int
) -> DetectionScore:
    """Match same-series detections to labeled windows once per incident."""
    remaining = list(sorted(labels, key=lambda event: event.start_index))
    delays: list[int] = []
    for detection in sorted(detections, key=lambda event: event.detected_index):
        for truth in remaining:
            if (
                detection.series_id == truth.series_id
                and detection.start_index <= truth.end_index
                and truth.start_index <= detection.detected_index <= truth.end_index
            ):
                delays.append((detection.detected_index - truth.start_index) * period_minutes)
                remaining.remove(truth)
                break
    matches = len(delays)
    return {
        "precision": matches / len(detections) if detections else None,
        "recall": matches / len(labels) if labels else None,
        "median_detection_minutes": float(median(delays)) if delays else None,
        "true_positives": matches,
        "false_positives": len(detections) - matches,
        "false_negatives": len(remaining),
    }
