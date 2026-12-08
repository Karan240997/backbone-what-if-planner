"""Compare three independent stack, browser and experiment receipts."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

VARIABLE_WORKFLOW_FIELDS = {"before_run", "after_run", "runtime_seconds"}
BENCHMARK_WORKLOAD_FIELDS = (
    "sites",
    "directed_links",
    "failure_cases",
    "demand_pairs",
    "snapshots",
    "workers",
)


SOURCE_DIRECTORIES = {".github", "api", "bench", "gen", "planner", "scenarios", "scripts", "tests", "web"}
SOURCE_ROOT_FILES = {
    "Dockerfile",
    "Makefile",
    "docker-compose.yml",
    "pyproject.toml",
    "uv.lock",
    ".dockerignore",
}
GENERATED_DIRECTORIES = {"__pycache__", ".pytest_cache", "dist", "node_modules", ".mypy_cache"}


def source_receipt(root: Path) -> dict:
    manifest: dict[str, str] = {}
    for directory, folders, files in os.walk(root):
        current = Path(directory)
        relative = current.relative_to(root)
        allowed = SOURCE_DIRECTORIES if not relative.parts else set(folders) - GENERATED_DIRECTORIES
        folders[:] = [folder for folder in folders if folder in allowed]
        for filename in files:
            if not relative.parts and filename not in SOURCE_ROOT_FILES:
                continue
            if filename.endswith((".pyc", ".tsbuildinfo", ".sqlite3")):
                continue
            path = current / filename
            manifest[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert "api/main.py" in manifest and "web/package-lock.json" in manifest and "uv.lock" in manifest
    canonical = json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
    return {"source_sha256": hashlib.sha256(canonical).hexdigest(), "source_file_count": len(manifest)}


def load(directory: Path, basename: str) -> dict:
    return json.loads((directory / basename).read_text(encoding="utf-8"))


def recorded_checks(directory: Path) -> dict:
    text = (directory / "checks.log").read_text(encoding="utf-8")
    # For long runs pytest adds a clock duration, e.g. "71.82s (0:01:11)".
    counts = re.search(r"\b(\d+) passed(?:, (\d+) skipped)?[^\n]* in [\d.]+s(?: \([^()\n]+\))? =", text)
    coverage = re.search(r"Total coverage: ([\d.]+)%", text)
    assert counts is not None and coverage is not None, f"No completed test report in {directory}"
    assert "All checks passed!" in text and "Success: no issues found" in text and "built in" in text
    passed, skipped = counts.groups()
    return {"passed": int(passed), "skipped": int(skipped or 0), "engine_coverage_pct": float(coverage[1])}


def compare(directories: list[Path]) -> dict:
    traces: list[dict] = []
    rollout: list[dict] = []
    sources = [load(directory, "source.json") for directory in directories]
    assert all(source == sources[0] for source in sources[1:]), "The source trees differ between passes."
    for index, directory in enumerate(directories, start=1):
        stack = load(directory, "stack.json")
        browser = load(directory, "browser.json")
        evidence = load(directory, "evidence.json")
        measured = evidence["benchmark"][-1]
        parser_score = load(directory, "parser.log")
        assert parser_score["exact"] == parser_score["total"] == 52
        forecast_score = (directory / "forecast.log").read_text(encoding="utf-8").splitlines()
        assert any("4 weeks | 81/105 series wins" in row for row in forecast_score)
        assert any("12 weeks | 40/105 series wins" in row for row in forecast_score)
        assert stack["durability"]["after_api_recreation"]["state"] == "queued"
        assert stack["durability"]["external_worker_completion"]["state"] == "succeeded"
        assert stack["durability"]["external_worker_completion"]["surviving_gbps"] == 324
        assert stack["durability"]["after_full_recreation"]["full_run_reloaded"] is True
        assert (
            browser["historical_run_immutable"]
            and browser["mobile_navigation"]
            and browser["expanded_features"]
        )
        traces.append(
            {
                "http": {
                    key: value
                    for key, value in stack["workflow"].items()
                    if key not in VARIABLE_WORKFLOW_FIELDS
                },
                "browser": browser,
                "tcp": evidence["tcp"],
                "request_parser": parser_score,
                "forecast_backtest": forecast_score,
                "benchmark_workload": {key: measured[key] for key in BENCHMARK_WORKLOAD_FIELDS},
            }
        )
        rollout.append(
            {
                "pass": index,
                "native_database": stack["database"],
                **recorded_checks(directory),
                "workflow_seconds": stack["workflow"]["runtime_seconds"],
                "full_sweep_fresh_seconds": measured["fresh_full_sweep_seconds"],
                "full_sweep_reuse_seconds": measured["reused_full_sweep_seconds"],
            }
        )
    assert all(trace == traces[0] for trace in traces[1:]), (
        "A stable workflow result diverged between passes."
    )
    return {**sources[0], "passes": rollout, "stable_results_equal": True, "stable_results": traces[0]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("passes", type=Path, nargs="*")
    parser.add_argument("--source", type=Path, help="Fingerprint one source tree")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.source is None and len(args.passes) != 3:
        parser.error("Provide three pass report directories or --source.")
    result = source_receipt(args.source) if args.source is not None else compare(args.passes)
    evidence = json.dumps(result, indent=2)
    print(evidence)
    if args.output:
        args.output.write_text(evidence + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
