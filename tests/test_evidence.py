from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.evidence import router
from planner.data.evidence import LinkRate, Provenance, read_link_counter_csv, replay_independent
from planner.data.traffic import TrafficSample
from planner.engine.models import Link, Site, Topology

START = datetime(2026, 12, 8, tzinfo=UTC)
PROVENANCE: list[Provenance] = [
    {"label": "Fixture demand", "url": "https://example.test/demand", "role": "OD rates"},
    {"label": "Fixture counters", "url": "https://example.test/counter", "role": "Interface rates"},
]


def test_archive_endpoint_identifies_reference_and_reproduced_routes() -> None:
    application = FastAPI()
    application.include_router(router)
    with TestClient(application) as client:
        response = client.get("/api/evidence/public-replay")
    assert response.status_code == 200
    report = response.json()
    assert report["mode"] == "routing-reconstruction"
    assert report["independent_link_measurements"] is False
    assert report["metrics"]["matched_routes"] == report["metrics"]["compared_routes"] == 132
    assert report["metrics"]["wape"] == 0.0
    assert report["sample"]["archive_intervals"] == 2016
    assert report["sample"]["traffic_gbps"] == pytest.approx(4.260984352888888)
    assert len(report["rows"]) == 30
    assert len(report["inputs_sha256"]["X01.gz"]) == 64
    outage = report["modeled_outage"]
    assert outage["changed_routes"] == 40
    assert outage["stranded_gbps"] == 0
    assert [row["outage_gbps"] for row in outage["failed_directions"]] == [0, 0]
    biggest_shift = outage["shifted_links"][0]
    assert biggest_shift["link_id"] == "WASHng,ATLAng"
    assert biggest_shift["delta_gbps"] == pytest.approx(1.1058469573333334)
    assert biggest_shift["outage_gbps"] == pytest.approx(1.4975151497777777)
    assert outage["example"]["before_links"][0] == "CHINng,IPLSng"
    assert outage["example"]["after_links"][0] == "CHINng,NYCMng"


def _topology() -> Topology:
    return Topology((Site("A", "A", "US"), Site("B", "B", "US")), (Link("AB", "A", "B", 10, 1),))


def test_independent_counter_rows_align_to_interval_start(tmp_path: Path) -> None:
    path = tmp_path / "counter.csv"
    path.write_text(
        "timestamp,link_id,octets,discontinuity\n"
        "2026-12-08T00:00:00Z,AB,4,false\n"
        "2026-12-08T00:05:00Z,AB,18750000004,false\n"
        "2026-12-08T00:10:00Z,AB,56250000004,false\n",
        encoding="utf-8",
    )
    rates = list(read_link_counter_csv(path, interval_minutes=5))
    assert rates == [LinkRate(START, "AB", 0.5), LinkRate(START + timedelta(minutes=5), "AB", 1.0)]
    demand = [
        TrafficSample(START, "A", "B", "video", 0.6),
        TrafficSample(START + timedelta(minutes=5), "A", "B", "video", 1.2),
    ]
    report = replay_independent(
        _topology(), demand, rates, interval_minutes=5, source="test fixture", provenance=PROVENANCE
    )
    assert report["independent_link_measurements"] is True
    assert report["metrics"]["wape"] == pytest.approx(0.2)
    assert report["rows"][0]["modeled_gbps"] == pytest.approx(0.9)
    assert report["rows"][0]["reference_gbps"] == pytest.approx(0.75)


def test_independent_counter_replay_rejects_misaligned_link_measurements() -> None:
    demand = [TrafficSample(START, "A", "B", "video", 0.6)]
    shifted = [LinkRate(START + timedelta(minutes=5), "AB", 0.5)]
    with pytest.raises(ValueError, match="Missing aligned counter"):
        replay_independent(
            _topology(), demand, shifted, interval_minutes=5, source="test fixture", provenance=PROVENANCE
        )
