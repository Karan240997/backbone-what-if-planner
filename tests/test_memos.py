from fastapi.testclient import TestClient

from api.main import create_app


def test_memo_rows_are_grounded_in_same_saved_run_and_alert_records(tmp_path):
    with TestClient(create_app(tmp_path / "db")) as client:
        run = client.get("/api/baseline/run", params={"horizon_months": 36}).json()
        memo = client.get(f"/api/runs/{run['id']}/memo").json()
        assert memo["input_hash"] == run["provenance"]["input_hash"]
        assert memo["source_run"] == run["id"]
        by_link = {row["link_id"]: row for row in run["links"]}
        for record in memo["records"]:
            assert all(by_link[record["link_id"]][k] == v for k, v in record.items())
            assert record["link_id"] in memo["text"] and record["order_by"] in memo["text"]
        assert len(memo["records"]) == 3 and "900 Gbps" in memo["text"]
        incidents = client.get("/api/alerts/memo").json()
        assert incidents["records"] == client.get("/api/alerts").json()
        assert incidents["text"].startswith(f"{len(incidents['records'])} alerts")
        tcp = client.get("/api/evidence/tcp-replay").json()
        assert tcp["cases"][2]["explicit_failover"]["median_absolute_pct_error"] == 0
