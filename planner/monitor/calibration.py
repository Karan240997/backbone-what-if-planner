"""Replay a synthetic holdout hour before and after routing calibration."""

from statistics import median
from typing import TypedDict

from planner.engine.models import Demand, Failure, Link, Policy, Site, Topology
from planner.engine.routing import simulate


class CalibrationRow(TypedDict):
    link_id: str
    modeled_gbps: float
    measured_gbps: float
    calibrated_gbps: float
    error: float
    calibrated_error: float
    flagged: bool


class ReplayRow(TypedDict):
    link_id: str
    modeled_gbps: float
    measured_gbps: float
    active: bool


class Calibration(TypedDict):
    source: str
    rows: list[CalibrationRow]
    median_error: float
    calibrated_median_error: float
    outage_replay: list[ReplayRow]
    flow_samples: dict[str, int]
    outage_failure: str


def _relative_error(modeled: float, measured: float) -> float:
    return abs(modeled - measured) / measured


def demo_calibration() -> Calibration:
    """Fit a split from sampled flows and score it using a separate counter hour."""
    topology = Topology(
        tuple(Site(name, name, "APAC") for name in ("SIN", "NRT", "ICN", "HKG")),
        (
            Link("SIN-NRT", "SIN", "NRT", 200, 1, srlgs=("east",)),
            Link("NRT-HKG", "NRT", "HKG", 200, 1, srlgs=("east",)),
            Link("SIN-ICN", "SIN", "ICN", 200, 1, srlgs=("west",)),
            Link("ICN-HKG", "ICN", "HKG", 200, 1, srlgs=("west",)),
        ),
    )
    source, target, service, demand = "SIN", "HKG", "media-streaming", 160.0
    flows = {"east": 364, "west": 136}
    observed_east_share = flows["east"] / sum(flows.values())
    split = Policy(
        pinned_paths={
            (source, target, "east"): ("SIN-NRT", "NRT-HKG"),
            (source, target, "west"): ("SIN-ICN", "ICN-HKG"),
        }
    )
    unmatched = [Demand(source, target, service, demand)]
    calibrated_demands = [
        Demand(source, target, service, demand * observed_east_share, traffic_class="east"),
        Demand(source, target, service, demand * (1 - observed_east_share), traffic_class="west"),
    ]
    before = simulate(topology, unmatched)
    after = simulate(topology, calibrated_demands, policy=split)
    measurements = {"SIN-NRT": 115.7, "NRT-HKG": 114.6, "SIN-ICN": 44.8, "ICN-HKG": 45.4}

    rows: list[CalibrationRow] = []
    for link_id, measured in measurements.items():
        modeled = before.links[link_id].load_gbps
        calibrated = after.links[link_id].load_gbps
        error = _relative_error(modeled, measured)
        rows.append(
            {
                "link_id": link_id,
                "modeled_gbps": modeled,
                "measured_gbps": measured,
                "calibrated_gbps": calibrated,
                "error": error,
                "calibrated_error": _relative_error(calibrated, measured),
                "flagged": error > 0.10,
            }
        )

    # The fixture's forwarding policy falls back to the surviving branch on a cut.
    # Scored outage counters are again independent of the inputs to the solver.
    failure = Failure("east-fiber-cut", disabled_srlgs=frozenset(("east",)))
    replay = simulate(topology, unmatched, failure)
    outage_measurements = {"SIN-NRT": 0.0, "NRT-HKG": 0.0, "SIN-ICN": 159.4, "ICN-HKG": 160.6}
    return {
        "source": "synthetic-ecmp-replay-holdout-v1",
        "rows": rows,
        "median_error": median(row["error"] for row in rows),
        "calibrated_median_error": median(row["calibrated_error"] for row in rows),
        "outage_replay": [
            {
                "link_id": link_id,
                "modeled_gbps": replay.links[link_id].load_gbps,
                "measured_gbps": measurement,
                "active": replay.links[link_id].active,
            }
            for link_id, measurement in outage_measurements.items()
        ],
        "flow_samples": flows,
        "outage_failure": failure.id,
    }
