"""Reproduce the Abilene archive study or score an independent-counter replay."""

import argparse
import json
from pathlib import Path

from planner.engine.models import Link, Site, Topology

from .evidence import ReplayReport, read_link_counter_csv, replay_abilene, replay_independent
from .traffic import read_normalized_csv


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_subparsers(dest="command", required=True)
    archive = choices.add_parser("abilene", help="Replay the original Abilene X01 archive week")
    archive.add_argument("archive_dir", type=Path)
    archive.add_argument("--output", type=Path)
    independent = choices.add_parser("independent", help="Score manually supplied independent measurements")
    independent.add_argument("--topology", type=Path, required=True)
    independent.add_argument("--demand", type=Path, required=True)
    independent.add_argument("--counters", type=Path, required=True)
    independent.add_argument("--demand-source", required=True)
    independent.add_argument("--counter-source", required=True)
    independent.add_argument("--name", required=True)
    independent.add_argument("--interval", type=int, default=5)
    independent.add_argument("--counter-bits", type=int, choices=(32, 64), default=64)
    independent.add_argument("--output", type=Path)

    args = parser.parse_args()
    try:
        report: ReplayReport
        if args.command == "abilene":
            report = replay_abilene(args.archive_dir)
        else:
            topology_data = json.loads(args.topology.read_text())
            topology = Topology(
                tuple(Site(**site) for site in topology_data["sites"]),
                tuple(Link(**link) for link in topology_data["links"]),
            )
            with args.demand.open(encoding="utf-8", newline="") as stream:
                report = replay_independent(
                    topology,
                    read_normalized_csv(stream),
                    read_link_counter_csv(args.counters, args.interval, args.counter_bits),
                    interval_minutes=args.interval,
                    source=args.name,
                    provenance=[
                        {"label": "Demand source", "url": args.demand_source, "role": "OD demand rates"},
                        {
                            "label": "Counter source",
                            "url": args.counter_source,
                            "role": "Interface octet counts or rates",
                        },
                    ],
                )
        payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
        if args.output:
            args.output.write_text(payload, encoding="utf-8")
        else:
            print(payload, end="")
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
