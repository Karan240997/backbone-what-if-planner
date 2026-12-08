"""Build the portable Pacific capacity walkthrough using snapshots from the shared engine."""

import argparse
import json
from collections import Counter
from pathlib import Path

from api.planning import demo_config, demo_data, failure_snapshot, run_inputs
from api.schemas import RunInput

ROOT = Path(__file__).resolve().parents[1]
# The first case is the baseline for the browser’s load-shift calculation.
CASES = [
    ("normal", "Normal operation", "See the traffic each cable carries before a failure."),
    (
        "trans-pacific-single",
        "One Pacific cable cut",
        "The Seattle–Tokyo cable is unavailable. Follow its traffic to San Jose.",
    ),
    (
        "trans-pacific-double",
        "Both Pacific cables cut",
        "Watch the detour through Europe. A disabled cable cannot use an upgrade.",
    ),
    (
        "n1-sites:ICN",
        "Seoul site offline",
        "Check which demand loses its destination even when surviving links have capacity.",
    ),
]
FORWARD = "PAC-SJC-ICN-F"
REVERSE = "PAC-SJC-ICN-R"


def records() -> list[dict]:
    topology, demand = demo_data()
    config = demo_config()
    inputs = run_inputs(
        RunInput(failure_sets=["trans-pacific-single", "trans-pacific-double", "n1-sites"]), config
    )
    names = {site.id: site.name for site in topology.sites}
    endpoints = {link.id: f"{names[link.source]} → {names[link.target]}" for link in topology.links}
    result = []
    for case, label, description in CASES:
        frames = []
        for offset in range(36):
            snap = failure_snapshot(topology, demand, config, inputs, case, offset)
            assert snap is not None
            focus = snap["links"][FORWARD]
            reverse = snap["links"][REVERSE]
            active = [v for v in snap["links"].values() if v["active"]]
            busiest = sorted(active, key=lambda v: -v["load_gbps"])[:3]
            # The API reports one demand row per service. The walkthrough groups those rows by site pair.
            stranded: Counter[tuple[str, str]] = Counter()
            for pair in snap["pairs"]:
                stranded[(pair["source"], pair["target"])] += pair["stranded_gbps"]
            frames.append(
                {
                    "month": snap["month"][:7],
                    "load": focus["load_gbps"],
                    "active": focus["active"],
                    "reverse_load": reverse["load_gbps"],
                    "reverse_active": reverse["active"],
                    "stranded": snap["stranded_gbps"],
                    "total": snap["total_gbps"],
                    "services": focus["service_loads"],
                    "top": [[endpoints[v["link_id"]], v["load_gbps"]] for v in busiest],
                    "lost": [[f"{a} → {b}", n] for (a, b), n in stranded.most_common(3) if n > 0],
                }
            )
        assert snap is not None
        result.append(
            {
                "name": label,
                "description": description,
                "limit": snap["utilization_limit"],
                "frames": frames,
            }
        )
    return result


def build(target: Path) -> None:
    data = {
        "cases": records(),
        "tcp": json.loads((ROOT / "bench/tcp-replay.json").read_text()),
        "subsea_lead_months": demo_config()["policy"]["lead_months"]["subsea"],
    }
    source = (
        (ROOT / "docs/briefing-template.html")
        .read_text()
        .replace("/*BRIEFING_JSON*/null", json.dumps(data, separators=(",", ":")).replace("<", r"\u003c"))
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
