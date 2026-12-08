"""Write hourly snapshots as partitioned Parquet and query them with DuckDB."""

from datetime import UTC, date
from importlib import import_module
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterable

from .traffic import TrafficSample


def write_hourly_snapshot(path: Path, samples: Iterable[TrafficSample]) -> None:
    """Write a new snapshot partitioned by date and metric for analytical queries."""
    duckdb = import_module("duckdb")
    if path.exists():
        raise FileExistsError(f"Snapshot already exists: {path}")
    rows = [
        (sample.timestamp.astimezone(UTC), sample.source, sample.destination, sample.service, sample.gbps)
        for sample in samples
    ]
    if not rows:
        raise ValueError("A Parquet snapshot requires hourly observations")
    for timestamp, *_ in rows:
        if timestamp.second or timestamp.microsecond or timestamp.minute not in (0, 15, 30, 45):
            raise ValueError("Hourly rates must align to a supported timezone offset")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish the snapshot directory only after every partition has finished writing.
    with TemporaryDirectory(dir=path.parent) as workspace, duckdb.connect() as db:
        db.execute("SET timezone = 'UTC'")
        staged_path = Path(workspace) / "snapshot"
        db.execute(
            """
            CREATE TEMP TABLE observations (
                timestamp_utc TIMESTAMPTZ, source VARCHAR, destination VARCHAR,
                service VARCHAR, gbps DOUBLE, PRIMARY KEY (timestamp_utc, source, destination, service)
            )
            """
        )
        db.executemany("INSERT INTO observations VALUES (?, ?, ?, ?, ?)", rows)
        db.execute(
            """
            COPY (
                SELECT *, timestamp_utc::date AS sample_date, 'hourly-demand' AS metric
                FROM observations
            ) TO ? (FORMAT PARQUET, PARTITION_BY (sample_date, metric))
            """,
            [str(staged_path)],
        )
        if path.exists():
            raise FileExistsError(f"Snapshot already exists: {path}")
        staged_path.rename(path)


def query_weekly_peaks(path: Path, *, timezone: str) -> dict[tuple[str, str, date], float]:
    """Aggregate concurrent service rates, then rank busy hours in local time."""
    duckdb = import_module("duckdb")
    sql = files("planner.data").joinpath("busy_hour.sql").read_text(encoding="utf-8")
    with duckdb.connect() as db:
        matches = db.execute(
            sql, {"files": str(path / "**" / "*.parquet"), "timezone": timezone}
        ).fetchall()
    return {(source, destination, week): peak for source, destination, week, peak in matches}
