"""Serve the reproducible archive study without staging any raw data."""

import json
from functools import lru_cache
from importlib.resources import files

from fastapi import APIRouter

from planner.data.evidence import ReplayReport
from planner.monitor.operations import Operations, demo_operations

router = APIRouter(prefix="/api/evidence", tags=["evidence"])


@lru_cache(maxsize=1)
def _public_report() -> ReplayReport:
    result: ReplayReport = json.loads(
        files("planner.data").joinpath("abilene_x01_summary.json").read_text(encoding="utf-8")
    )
    return result


@router.get("/public-replay", response_model=None)
def public_replay() -> ReplayReport:
    return _public_report()


@router.get("/operations", response_model=None)
def operations() -> Operations:
    return demo_operations()


@router.get("/tcp-replay")
def tcp_replay() -> dict:
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "bench" / "tcp-replay.json"
    return json.loads(path.read_text(encoding="utf-8"))
