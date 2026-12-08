"""Inspect the demo engine from the terminal."""

import argparse
import json
from pathlib import Path

import yaml

from gen.demo import build_demo
from planner.engine import Failure, expand_failures, simulate


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m planner", description=__doc__)
    parser.add_argument("--failure-set", default="normal")
    parser.add_argument(
        "--top", type=int, default=5, help="Number of busiest active links to show per case"
    )
    args = parser.parse_args()
    if args.top < 1:
        parser.error("--top must be positive")
    topology, demands = build_demo()
    case = args.failure_set
    failures: tuple[Failure, ...]
    if case == "normal":
        failures = (Failure("normal"),)
    else:
        config_path = Path(__file__).resolve().parents[1] / "scenarios" / "demo.yaml"
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        selected = [spec for spec in config["failure_sets"] if spec["name"] == case]
        if not selected:
            parser.error(f"Unknown failure set {case!r}. Check scenarios/demo.yaml.")
        failures = expand_failures(topology, selected)
    report = []
    for failure in failures:
        result = simulate(topology, demands, failure)
        hot_links = sorted(
            (link for link in result.links.values() if link.active),
            key=lambda link: -(link.utilization or 0),
        )
        report.append(
            {
                "failure": failure.id,
                "demand_gbps": round(result.total_gbps, 3),
                "delivered_gbps": round(result.delivered_gbps, 3),
                "stranded_gbps": round(result.stranded_gbps, 3),
                "active_links": [
                    {
                        "id": link.link_id,
                        "load_gbps": round(link.load_gbps, 3),
                        "utilization": round(link.utilization or 0, 4),
                    }
                    for link in hot_links[: args.top]
                ],
            }
        )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
