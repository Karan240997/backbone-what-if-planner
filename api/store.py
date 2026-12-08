"""Transactional persistence for topologies, scenarios, results, and audit history."""

import json
import os
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, cast
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

Backend = Literal["sqlite", "postgresql"]
Row = dict[str, Any]

SCHEMA = """
CREATE TABLE IF NOT EXISTS topology_versions (
    id TEXT PRIMARY KEY,
    parent_id TEXT REFERENCES topology_versions(id),
    topology {json_type} NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scenarios (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    base_version TEXT NOT NULL REFERENCES topology_versions(id),
    edits {json_type} NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS run_cache (
    input_hash TEXT PRIMARY KEY,
    result {json_type} NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    scenario_id TEXT NOT NULL REFERENCES scenarios(id),
    input_hash TEXT NOT NULL REFERENCES run_cache(input_hash),
    created_at TEXT NOT NULL,
    UNIQUE(scenario_id, input_hash)
);
CREATE TABLE IF NOT EXISTS audit_log (
    sequence {sequence_type},
    scenario_id TEXT NOT NULL REFERENCES scenarios(id),
    action TEXT NOT NULL,
    detail {json_type} NOT NULL,
    created_at TEXT NOT NULL
);
"""

EMPTY_EDITS: dict = {"links": [], "add_sites": [], "add_links": []}


def utc_timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _json(value: object) -> str:
    return json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True)


class Cursor(Protocol):
    @property
    def rowcount(self) -> int: ...

    def fetchone(self) -> Row | None: ...

    def __iter__(self) -> Iterator[Row]: ...


def _sqlite_row(cursor: sqlite3.Cursor, record: tuple) -> Row:
    return dict(zip((column[0] for column in cursor.description), record, strict=True))


def _read_json(value: str | dict) -> dict:
    return json.loads(value) if isinstance(value, str) else value


class Connection:
    """Use the same DML and dictionary rows across the supported databases."""

    def __init__(self, raw: sqlite3.Connection | psycopg.Connection[Row], backend: Backend) -> None:
        self._raw = raw
        self.backend = backend

    def execute(self, query: str, values: Sequence[Any] = ()) -> Cursor:
        if self.backend == "postgresql":
            query = query.replace("?", "%s")
        return cast(Cursor, self._raw.execute(query, values))

    def executescript(self, schema: str) -> None:
        # These scripts are fixed DDL without delimiters inside strings or blocks.
        # Avoid sqlite3.executescript(), which would commit the outer transaction.
        for statement in schema.split(";"):
            if statement.strip():
                self.execute(statement)

    def json(self, value: object) -> str | Jsonb:
        return Jsonb(value, dumps=_json) if self.backend == "postgresql" else _json(value)

    def schema_lock(self) -> None:
        """Serialize schema setup by the API and worker in one database."""
        if self.backend == "postgresql":
            self.execute("SELECT pg_advisory_xact_lock(7393241765)")


class Store:
    """Use per-operation connections so processes and threads share durable state."""

    def __init__(self, path: Path, *, database_url: str | None = None):
        self.path = path
        self.database_url = database_url
        self.backend: Backend = "postgresql" if database_url else "sqlite"

    @classmethod
    def from_env(cls, path: Path | None = None) -> "Store":
        if path is not None:
            return cls(path)
        return cls(
            Path(os.environ.get("BACKBONE_DB_PATH", ".state/planner.sqlite3")),
            database_url=os.environ.get("BACKBONE_DATABASE_URL") or None,
        )

    @contextmanager
    def connect(self, *, write: bool = False) -> Iterator[Connection]:
        """Scope commit or rollback to the caller's database operation.

        SQLite reserves its writer slot before a read-modify-write sequence. PostgreSQL
        callers lock individual rows where they need exclusive ownership.
        """
        if self.database_url:
            with psycopg.connect(self.database_url, row_factory=dict_row, connect_timeout=5) as postgres:
                yield Connection(postgres, self.backend)
            return

        sqlite = sqlite3.connect(self.path, timeout=15)
        sqlite.row_factory = _sqlite_row
        try:
            sqlite.execute("PRAGMA foreign_keys = ON")
            if write:
                sqlite.execute("BEGIN IMMEDIATE")
            with sqlite:
                yield Connection(sqlite, self.backend)
        finally:
            sqlite.close()

    def initialize(self, version: str, topology: dict, *, update_baseline: bool = True) -> None:
        if self.backend == "sqlite":
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.connect() as conn:
                conn.execute("PRAGMA journal_mode = WAL")
        json_type = "JSONB" if self.backend == "postgresql" else "TEXT"
        sequence_type = (
            "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"
            if self.backend == "postgresql"
            else "INTEGER PRIMARY KEY AUTOINCREMENT"
        )
        with self.connect(write=True) as conn:
            conn.schema_lock()
            conn.executescript(SCHEMA.format(json_type=json_type, sequence_type=sequence_type))
            self.save_topology(conn, version, topology, parent_id=None)
            # A worker can bootstrap an empty database. Only API startup moves an
            # existing baseline to the topology shipped with this application version.
            on_conflict = (
                "DO UPDATE SET base_version=excluded.base_version "
                "WHERE scenarios.base_version<>excluded.base_version"
                if update_baseline
                else "DO NOTHING"
            )
            conn.execute(
                "INSERT INTO scenarios VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) " + on_conflict,
                ("baseline", "Baseline", version, conn.json(EMPTY_EDITS), utc_timestamp()),
            )

    def save_topology(self, conn: Connection, version: str, topology: dict, parent_id: str | None) -> None:
        conn.execute(
            "INSERT INTO topology_versions VALUES (?, ?, ?, ?) ON CONFLICT (id) DO NOTHING",
            (version, parent_id, conn.json(topology), utc_timestamp()),
        )

    def read_topology(self, conn: Connection, version: str) -> dict | None:
        row = conn.execute("SELECT topology FROM topology_versions WHERE id=?", (version,)).fetchone()
        return _read_json(row["topology"]) if row else None

    @staticmethod
    def _scenario(row: Row) -> dict:
        return {**dict(row), "edits": _read_json(row["edits"])}

    def create_scenario(self, conn: Connection, name: str, version: str) -> dict:
        scenario: dict = {
            "id": uuid4().hex,
            "name": name,
            "base_version": version,
            "edits": EMPTY_EDITS,
            "created_at": utc_timestamp(),
        }
        conn.execute(
            "INSERT INTO scenarios VALUES (?, ?, ?, ?, ?)",
            (
                scenario["id"],
                name,
                version,
                conn.json(EMPTY_EDITS),
                scenario["created_at"],
            ),
        )
        self.audit(conn, scenario["id"], "created", {"base_version": version})
        return scenario

    def read_scenario(self, conn: Connection, scenario_id: str, *, for_update: bool = False) -> dict | None:
        query = "SELECT * FROM scenarios WHERE id=?"
        if for_update and self.backend == "postgresql":
            query += " FOR UPDATE"
        row = conn.execute(query, (scenario_id,)).fetchone()
        return self._scenario(row) if row else None

    def list_scenarios(self, conn: Connection) -> list[dict]:
        rows = conn.execute(
            "SELECT * FROM scenarios WHERE id!='baseline' ORDER BY created_at DESC, id LIMIT 200"
        )
        return [self._scenario(row) for row in rows]

    def save_edits(self, conn: Connection, scenario_id: str, edits: dict, patch: dict) -> None:
        conn.execute("UPDATE scenarios SET edits=? WHERE id=?", (conn.json(edits), scenario_id))
        self.audit(conn, scenario_id, "edited", patch)

    def read_cached_result(self, conn: Connection, input_hash: str) -> dict | None:
        row = conn.execute("SELECT result FROM run_cache WHERE input_hash=?", (input_hash,)).fetchone()
        return _read_json(row["result"]) if row else None

    def save_run(self, conn: Connection, scenario_id: str, input_hash: str, result: dict) -> dict:
        """Share result content by fingerprint and keep a run ID for each scenario.

        Concurrent callers may finish the same calculation. The unique constraints
        select a single stored result and run reference, and only the first insertion
        records a run event in the scenario audit.
        """
        conn.execute(
            "INSERT INTO run_cache VALUES (?, ?) ON CONFLICT (input_hash) DO NOTHING",
            (input_hash, conn.json(result)),
        )
        run_id = uuid4().hex
        cursor = conn.execute(
            "INSERT INTO runs VALUES (?, ?, ?, ?) ON CONFLICT (scenario_id, input_hash) DO NOTHING",
            (run_id, scenario_id, input_hash, utc_timestamp()),
        )
        if cursor.rowcount:
            self.audit(conn, scenario_id, "run", {"run_id": run_id, "input_hash": input_hash})
        row = conn.execute(
            "SELECT id, scenario_id, input_hash, created_at FROM runs WHERE scenario_id=? AND input_hash=?",
            (scenario_id, input_hash),
        ).fetchone()
        if row is None:
            raise RuntimeError("A saved run could not be read.")
        return self._with_result(conn, row)

    def read_run(self, conn: Connection, run_id: str) -> dict | None:
        row = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return self._with_result(conn, row) if row else None

    def _with_result(self, conn: Connection, row: Row) -> dict:
        result = self.read_cached_result(conn, row["input_hash"])
        if result is None:
            raise RuntimeError("Run references a missing result.")
        return {
            **result,
            "id": row["id"],
            "scenario_id": row["scenario_id"],
            "created_at": row["created_at"],
        }

    def audit(self, conn: Connection, scenario_id: str, action: str, detail: dict) -> None:
        conn.execute(
            "INSERT INTO audit_log (scenario_id, action, detail, created_at) VALUES (?, ?, ?, ?)",
            (scenario_id, action, conn.json(detail), utc_timestamp()),
        )

    def read_audit(self, conn: Connection, scenario_id: str) -> list[dict]:
        rows = conn.execute(
            "SELECT sequence, action, detail, created_at FROM audit_log "
            "WHERE scenario_id=? ORDER BY sequence DESC LIMIT 200",
            (scenario_id,),
        )
        return [{**dict(row), "detail": _read_json(row["detail"])} for row in rows]
