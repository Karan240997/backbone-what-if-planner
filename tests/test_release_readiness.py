"""Regression cases for container readiness and release verification receipts."""

from email.message import Message
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts.verification_api import Planner
from scripts.verification_compare import recorded_checks


def test_readiness_recovers_from_published_port_reset(monkeypatch):
    planner = Planner("http://127.0.0.1:8000")
    health = {"status": "ok", "database": "postgresql"}
    probe = Mock(side_effect=[ConnectionResetError(104, "connection reset"), health])
    monkeypatch.setattr(planner, "json", probe)
    monkeypatch.setattr("scripts.verification_api.time.sleep", lambda _: None)
    response = BytesIO(b'<main id="root"></main>')
    response.headers = Message()
    response.headers["Content-Type"] = "text/html"
    monkeypatch.setattr(planner.opener, "open", Mock(return_value=response))
    assert planner.ready("postgresql") == health
    assert probe.call_count == 2


@pytest.mark.parametrize(
    ("summary", "passed", "skipped"),
    [
        ("=== 84 passed, 9 warnings in 71.82s (0:01:11) ===", 84, 0),
        ("=== 81 passed, 3 skipped, 8 warnings in 11.65s ===", 81, 3),
    ],
)
def test_release_receipt_reads_pytest_duration(tmp_path: Path, summary: str, passed: int, skipped: int):
    log = "\n".join(
        ("All checks passed!", summary, "Total coverage: 95.50%", "Success: no issues found", "built in 4s")
    )
    (tmp_path / "checks.log").write_text(log, encoding="utf-8")
    assert recorded_checks(tmp_path) == {"passed": passed, "skipped": skipped, "engine_coverage_pct": 95.50}
