"""A published Docker port can reset once before the serving process is ready."""

from email.message import Message
from io import BytesIO
from unittest.mock import Mock

from scripts.verification_api import Planner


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
