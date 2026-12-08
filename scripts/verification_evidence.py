"""Re-run the recorded loopback TCP experiment and seeded routing benchmark."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def reproduce(module: str, output: Path, *args: str) -> dict:
    subprocess.run([sys.executable, "-m", module, *args, "--output", str(output)], cwd=ROOT, check=True)
    return json.loads(output.read_text(encoding="utf-8"))


def validate_tcp(report: dict) -> dict:
    cases = {row["case"]: row for row in report["cases"]}
    assert set(cases) == {"setup", "holdout", "cut"}
    assert cases["setup"]["seed"] != cases["holdout"]["seed"]
    holdout = cases["holdout"]
    cut = cases["cut"]
    assert holdout["seed"] == cut["seed"] and holdout["sent_bytes"] == cut["sent_bytes"]
    for case in cases.values():
        actual = case["received_bytes"]
        assert actual["SA"] == actual["AT"] and actual["SB"] == actual["BT"]
        assert actual["AT"] + actual["BT"] == case["sent_bytes"]
    before_error = holdout["uniform"]["median_absolute_pct_error"]
    after_error = holdout["explicit_failover"]["median_absolute_pct_error"]
    assert after_error < before_error
    assert cut["received_bytes"]["SA"] == cut["received_bytes"]["AT"] == 0
    assert cut["received_bytes"]["BT"] == cut["sent_bytes"]
    assert cut["explicit_failover"]["median_absolute_pct_error"] == 0
    return {
        "held_out_uniform_median_error_pct": before_error,
        "held_out_calibrated_median_error_pct": after_error,
        "cut_static_pin_median_error_pct": cut["static_pin"]["median_absolute_pct_error"],
        "cut_payload_received_on_survivor_bytes": cut["received_bytes"]["BT"],
        "cut_calibrated_median_error_pct": cut["explicit_failover"]["median_absolute_pct_error"],
        "reproduced_packaged_tcp_record": True,
    }


def validate_benchmarks(recorded: dict, independent: dict) -> list[dict]:
    workload = ("sites", "directed_links", "demand_pairs", "snapshots", "failure_cases", "workers")
    assert len(recorded["runs"]) == len(independent["runs"]) == 3
    assert recorded["seed"] == independent["seed"]
    for report, checked in zip(recorded["runs"], independent["runs"], strict=True):
        assert all(report[field] == checked[field] for field in workload)
        assert checked["fresh_full_sweep_seconds"] > 0 and checked["reused_full_sweep_seconds"] > 0
    return independent["runs"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmark", action="store_true", help="Also time all three full failure sweeps")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()

    with TemporaryDirectory() as directory:
        scratch = Path(directory)
        replay = reproduce("bench.tcp_replay", scratch / "tcp-replay.json")
        packed_replay = json.loads((ROOT / "bench" / "tcp-replay.json").read_text(encoding="utf-8"))
        assert replay == packed_replay, "The live TCP experiments differ from the packaged report."
        evidence = {"tcp": validate_tcp(replay)}
        if args.benchmark:
            packed = json.loads((ROOT / "bench" / "results.json").read_text(encoding="utf-8"))
            sample = packed["runs"][0]
            independent = reproduce(
                "bench.run",
                scratch / "benchmark.json",
                "--sizes",
                *(str(run["sites"]) for run in packed["runs"]),
                "--pairs",
                str(sample["demand_pairs"]),
                "--workers",
                str(sample["workers"]),
                "--snapshots",
                str(sample["snapshots"]),
            )
            evidence["benchmark"] = validate_benchmarks(packed, independent)
    encoded = json.dumps(evidence, indent=2)
    print(encoded)
    if args.report is not None:
        args.report.write_text(encoded + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
