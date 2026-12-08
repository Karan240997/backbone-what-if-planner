"""Build a local Parquet demand snapshot and inspect its busy-hour targets."""

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from .parquet import query_weekly_peaks, write_hourly_snapshot
from .traffic import (
    TrafficSample,
    hourly_mean_rates,
    read_abilene_week,
    read_geant_matrix,
    read_normalized_csv,
)


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(required=True, dest="command")

    snapshot = commands.add_parser("snapshot", help="Normalize a local input and write hourly Parquet")
    snapshot.add_argument("output", type=Path)
    snapshot.add_argument("input", type=Path, nargs="+")
    snapshot.add_argument("--format", choices=("csv", "abilene", "geant"), default="csv")
    snapshot.add_argument("--timezone", default="UTC", help="Timezone defining the hourly grid")
    snapshot.add_argument("--source-timezone", help="Clock basis for timezone-free GÉANT timestamps")
    snapshot.add_argument("--interval", type=int, help="Input minutes between CSV observations")
    snapshot.add_argument("--week-start", help="Abilene week start as an ISO datetime with offset")
    snapshot.add_argument(
        "--pairs", type=Path, help="Abilene pair order CSV with source,destination columns"
    )

    peaks = commands.add_parser("peaks", help="Query weekly P95 of daily busy hours from a snapshot")
    peaks.add_argument("input", type=Path)
    peaks.add_argument("--timezone", default="UTC", help="Local calendar for computing daily busy hours")
    return result


def _read_input(args: argparse.Namespace) -> Iterable[TrafficSample]:
    match args.format:
        case "csv":
            for path in args.input:
                with path.open(encoding="utf-8", newline="") as stream:
                    yield from read_normalized_csv(stream)
        case "abilene":
            with args.pairs.open(encoding="utf-8", newline="") as stream:
                pair_order = [(row["source"], row["destination"]) for row in csv.DictReader(stream)]
            yield from read_abilene_week(args.input[0], datetime.fromisoformat(args.week_start), pair_order)
        case "geant":
            for path in args.input:
                yield from read_geant_matrix(path, source_timezone=args.source_timezone)


def main() -> None:
    cli = parser()
    args = cli.parse_args()
    try:
        if args.command == "peaks":
            summary = query_weekly_peaks(args.input, timezone=args.timezone)
            print(
                json.dumps(
                    [
                        {
                            "source": source,
                            "destination": target,
                            "week_start": week.isoformat(),
                            "gbps": value,
                        }
                        for (source, target, week), value in summary.items()
                    ],
                    indent=2,
                )
            )
            return

        if args.format == "abilene" and (not args.pairs or not args.week_start or len(args.input) != 1):
            cli.error("Abilene snapshots require one gzip file, --pairs and --week-start")
        if args.format == "geant" and not args.source_timezone:
            cli.error("GÉANT snapshots require --source-timezone for anonymized archival timestamps")
        default_interval = {"csv": 60, "abilene": 5, "geant": 15}[args.format]
        interval = args.interval if args.interval is not None else default_interval
        hourly = hourly_mean_rates(_read_input(args), interval_minutes=interval, timezone=args.timezone)
        write_hourly_snapshot(args.output, hourly)
        print(args.output)
    except ModuleNotFoundError as error:
        if error.name == "duckdb":
            cli.error("Install the analytics extra to use Parquet commands")
        raise
    except (OSError, ValueError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    main()
