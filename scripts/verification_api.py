"""Verify the built portal and a reproducible planning decision via live HTTP."""

from __future__ import annotations

import argparse
import json
import time
from math import isclose
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener

SURVIVOR = "PAC-SJC-ICN-F"
CUT = "trans-pacific-single"
OPTIONS = {"horizon_months": 36, "growth_case": "expected", "failure_sets": [CUT]}
REQUEST_SENTENCE = "Add 400 Gbps of media streaming from Seattle to Tokyo starting July 2027."


class Planner:
    """A loopback client that bypasses environment proxies during verification."""

    def __init__(self, base: str):
        self.base = base.rstrip("/")
        self.opener = build_opener(ProxyHandler({}))

    def json(self, path: str, method: str = "GET", payload: dict | None = None):
        request = Request(
            self.base + path,
            method=method,
            data=None if payload is None else json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with self.opener.open(request, timeout=45) as response:
                return json.load(response)
        except HTTPError as error:
            raise RuntimeError(f"{method} {path} returned {error.code}: {error.read().decode()}") from error

    def ready(self, database: str | None) -> dict:
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                health = self.json("/api/health")
                if health["status"] == "ok":
                    break
            except (OSError, RuntimeError):
                # Docker can accept the connection and reset it while the API is starting.
                pass
            time.sleep(0.3)
        else:
            raise RuntimeError("Planner did not become healthy within 60 seconds.")
        if database is not None:
            assert health["database"] == database, health
        with self.opener.open(self.base + "/", timeout=20) as response:
            assert response.headers.get_content_type() == "text/html"
            assert b'id="root"' in response.read()
        return health

    def branch(self) -> str:
        return self.json("/api/scenarios", "POST", {"name": "Release verification"})["id"]

    def job(self, scenario: str, options: dict) -> dict:
        return self.json(f"/api/scenarios/{scenario}/jobs", "POST", options)

    def completed_job(self, job_id: str) -> tuple[dict, dict]:
        deadline = time.monotonic() + 80
        while time.monotonic() < deadline:
            job = self.json(f"/api/jobs/{job_id}")
            if job["state"] == "succeeded":
                assert job["run_id"], job
                return job, self.json(f"/api/runs/{job['run_id']}")
            if job["state"] == "failed":
                raise AssertionError(job)
            time.sleep(0.2)
        raise RuntimeError(f"Job {job_id} did not complete within 80 seconds.")

    def run(self, scenario: str, options: dict, *, queued: bool) -> dict:
        if queued:
            _, run = self.completed_job(self.job(scenario, options)["id"])
            return run
        return self.json(f"/api/scenarios/{scenario}/runs", "POST", options)

    def snapshot(self, run_id: str, case: str, month: int) -> dict:
        encoded = quote(case, safe="")
        return self.json(f"/api/runs/{run_id}/failures/{encoded}?month_offset={month}")


def _link(links: list[dict], key: str = SURVIVOR) -> dict:
    return next(link for link in links if link.get("id", link.get("link_id")) == key)


def _failure_check(client: Planner, run: dict, expected_capacity: float) -> dict:
    snapshot = client.snapshot(run["id"], CUT, 0)
    for direction in ("F", "R"):
        dead = snapshot["links"][f"PAC-SEA-NRT-{direction}"]
        assert dead["active"] is False and dead["load_gbps"] == 0, dead
    survivor = snapshot["links"][SURVIVOR]
    assert survivor["active"] is True, survivor
    assert isclose(survivor["capacity_gbps"], expected_capacity), survivor
    assert isclose(survivor["load_gbps"], 324.0), survivor
    assert isclose(survivor["utilization"], 324.0 / expected_capacity), survivor
    return survivor


def _contrast_routing_and_reachability(client: Planner, before: dict, *, queued: bool) -> dict:
    option = client.branch()
    client.json(f"/api/scenarios/{option}/edits", "PATCH", {"links": [{"id": SURVIVOR, "cost": 22}]})
    rerouted = client.run(option, OPTIONS, queued=queued)
    initial = client.snapshot(before["id"], "normal", 35)["links"][SURVIVOR]
    changed = client.snapshot(rerouted["id"], "normal", 35)["links"][SURVIVOR]
    assert initial["capacity_gbps"] == changed["capacity_gbps"] == 400, (initial, changed)
    assert changed["load_gbps"] > initial["load_gbps"], (initial, changed)
    assert isclose(_failure_check(client, rerouted, 400)["load_gbps"], 324.0)

    options = {"horizon_months": 1, "failure_sets": ["n1-sites"]}
    site_loss = client.run(option, options, queued=queued)
    case = "n1-sites:SEA"
    unreachable = client.snapshot(site_loss["id"], case, 0)["stranded_gbps"]
    assert unreachable > 0, site_loss
    client.json(
        f"/api/scenarios/{option}/edits", "PATCH", {"links": [{"id": SURVIVOR, "capacity_gbps": 800}]}
    )
    expanded = client.run(option, options, queued=queued)
    assert isclose(client.snapshot(expanded["id"], case, 0)["stranded_gbps"], unreachable)
    return {
        "routing_cost_test_normal_load_before_gbps": initial["load_gbps"],
        "routing_cost_test_normal_load_after_gbps": changed["load_gbps"],
        "seattle_site_outage_stranded_gbps_before_and_after_capacity_edit": unreachable,
    }


def verify_extended(client: Planner) -> dict:
    scenario = client.branch()
    options = {**OPTIONS, "horizon_months": 12}
    override = {"media-streaming": 0.56}
    query = urlencode(
        {
            "growth_case": "expected",
            "horizon_months": 12,
            "failure_sets": [CUT],
            "service_growth": json.dumps(override),
        },
        doseq=True,
    )
    arm = client.run(scenario, {**options, "service_growth": override}, queued=True)
    matched = client.json("/api/baseline/run?" + query)
    assert arm["inputs"]["service_growth"] == matched["inputs"]["service_growth"] == override
    assert arm["links"] == matched["links"]
    empty_diff = client.json(f"/api/runs/{arm['id']}/diff?against={matched['id']}")
    assert not empty_diff["links"] and not any(empty_diff["summary"].values())

    run_p50 = client.run(scenario, {**options, "growth_case": "fitted-p50"}, queued=True)
    run_p90 = client.run(scenario, {**options, "growth_case": "fitted-p90"}, queued=True)
    for result, percentile in ((run_p50, "P50"), (run_p90, "P90")):
        forecast = result["demand_forecast"]
        assert forecast["percentile"] == percentile and forecast["groups"] > 0, forecast
        assert "synthetic" in forecast["source"].lower(), forecast
    median = _link(run_p50["links"])["required_gbps"]
    stress = _link(run_p90["links"])["required_gbps"]
    assert stress > median > 0, (median, stress)

    audit_path = f"/api/scenarios/{scenario}/audit"
    before = client.json(audit_path)
    base_phrase = {"scenario_id": scenario, "horizon_months": 12, "run_start_month": "2027-01"}
    preview = client.json("/api/requests/parse", "POST", {**base_phrase, "text": REQUEST_SENTENCE})
    fields = preview["proposal"]
    assert preview["status"] == "ready" and preview["issues"] == [], preview
    assert (fields["source"], fields["target"], fields["service"]) == ("SEA", "NRT", "media-streaming")
    assert fields["extra_gbps"] == 400 and fields["start_month"] == "2027-07"
    ambiguous = client.json(
        "/api/requests/parse",
        "POST",
        {
            **base_phrase,
            "text": REQUEST_SENTENCE.replace("Tokyo", "Atlantis"),
        },
    )
    assert ambiguous["status"] == "clarification_needed" and ambiguous["proposal"] is None, ambiguous
    assert before == client.json(audit_path)
    replay = client.json("/api/evidence/public-replay")["modeled_outage"]
    assert replay["changed_routes"] == 40 and replay["compared_routes"] == 132
    assert len(replay["failed_directions"]) == 2 and replay["stranded_gbps"] == 0
    operations = client.json("/api/evidence/operations")
    incident = next(group for group in operations["incidents"] if group["group"] == "PAC-2")
    assert incident["severity"] == "high"
    assert set(incident["link_ids"]) == {"PAC-SJC-ICN-F", "PAC-SJC-ICN-R"}
    assert len(incident["correlated_probe_ids"]) == 2
    unrelated = next(
        probe for probe in operations["probes"] if (probe["source"], probe["target"]) == ("NRT", "SIN")
    )
    assert unrelated["id"] not in incident["correlated_probe_ids"] and unrelated["peak_change"] > 0.30
    scheduled = operations["suppressed"]
    assert any(
        item["group"] == "EU-WEST" and set(item["link_ids"]) == {"DUB-LHR-F", "DUB-LHR-R"}
        for item in scheduled
    )
    signals = operations["signals"]
    assert isclose(signals["failure_exposure"]["utilization"], 1.36)
    assert signals["failure_exposure"]["stranded_gbps"] == 0
    assert any(item["link_id"] == "NRT-SIN-F" and item["age_minutes"] == 20 for item in signals["stale"])
    assert signals["runway"]["exhaustion_month"] == "2027-05-01"

    return {
        "override_baseline_matches": True,
        "fitted_p50_required_gbps": median,
        "fitted_p90_stress_required_gbps": stress,
        "parsed_demand_gbps": fields["extra_gbps"],
        "parser_preview_wrote_no_audit_events": True,
        "modeled_archive_cut_rerouted_site_pairs": replay["changed_routes"],
        "routed_probes_correlated_to_pac2_incident": len(incident["correlated_probe_ids"]),
        "pac2_incident_peak_utilization": incident["peak_utilization"],
    }


def verify_planning(client: Planner, *, queued: bool) -> dict:
    began = time.monotonic()
    baseline_topology = client.json("/api/topologies/baseline")
    assert len(baseline_topology["sites"]) == 12 and len(baseline_topology["links"]) == 48
    scenario = client.branch()
    path = f"/api/scenarios/{scenario}"
    before = client.run(scenario, OPTIONS, queued=queued)
    first = _failure_check(client, before, 400.0)
    client.json(path + "/edits", "PATCH", {"links": [{"id": SURVIVOR, "capacity_gbps": 800}]})
    after = client.run(scenario, OPTIONS, queued=queued)
    second = _failure_check(client, after, 800.0)
    assert before["id"] != after["id"]
    assert before["provenance"]["demand_snapshot"] == after["provenance"]["demand_snapshot"]
    assert before["provenance"]["topology_hash"] != after["provenance"]["topology_hash"]
    assert client.json("/api/topologies/baseline") == baseline_topology
    assert client.json(f"/api/runs/{after['id']}") == after
    difference = client.json(f"/api/runs/{after['id']}/diff?against={before['id']}")
    diff_row = _link(difference["links"])
    assert isclose(diff_row["capacity_gbps"], 400.0), diff_row
    assert diff_row["peak_utilization"] < 0, diff_row
    earlier, later = _link(before["links"]), _link(after["links"])
    assert isclose(earlier["required_gbps"], later["required_gbps"]), (earlier, later)
    assert isclose(earlier["peak_utilization"] / 2, later["peak_utilization"]), (earlier, later)
    assert isclose(earlier["required_gbps"], 749.2135562808897), earlier
    assert earlier["exhaustion_month"] == "2027-07-01" and earlier["order_by"] == "2026-07-01"
    assert earlier["add_gbps"] == 400 and later["add_gbps"] == 0
    run_topology = client.json(f"/api/runs/{before['id']}/topology")
    assert _link(run_topology["links"])["capacity_gbps"] == 400
    result = client.json(
        "/api/requests",
        "POST",
        {
            **OPTIONS,
            "scenario_id": scenario,
            "source": "SEA",
            "target": "NRT",
            "service": "media-streaming",
            "start_month": "2027-07",
            "extra_gbps": 400,
        },
    )
    assert result["fits"] is False and result["affected_links"], result
    assert isclose(result["additional_stranded_gbps"], 0.0), result
    scale = client.json("/api/topologies/scale-1000")
    assert len(scale["sites"]) == 1000 and len(scale["links"]) == 4012
    return {
        "before_run": before["id"],
        "after_run": after["id"],
        "january_load_before_gbps": first["load_gbps"],
        "january_load_after_gbps": second["load_gbps"],
        "capacity_before_gbps": earlier["capacity_gbps"],
        "capacity_after_gbps": later["capacity_gbps"],
        "peak_before": earlier["peak_utilization"],
        "peak_after": later["peak_utilization"],
        "required_capacity_gbps": earlier["required_gbps"],
        "baseline_exhaustion": earlier["exhaustion_month"],
        "baseline_order_by": earlier["order_by"],
        "request_affected_links": len(result["affected_links"]),
        "request_stranded_gbps": result["additional_stranded_gbps"],
        **_contrast_routing_and_reachability(client, before, queued=queued),
        "scale_sites": len(scale["sites"]),
        "scale_links": len(scale["links"]),
        **(verify_extended(client) if queued else {}),
        "runtime_seconds": round(time.monotonic() - began, 3),
    }


def verify_durability(client: Planner, phase: str, receipt_path: Path) -> dict:
    if phase == "enqueue":
        job = client.job(client.branch(), {"horizon_months": 1, "failure_sets": [CUT]})
        assert job["state"] == "queued", job
        receipt = {"job_id": job["id"]}
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        return receipt

    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    job = client.json(f"/api/jobs/{receipt['job_id']}")
    if phase == "assert-queued":
        assert job["state"] == "queued" and job["run_id"] is None, job
        return {"job_id": job["id"], "state": job["state"]}
    if phase == "assert-complete":
        job, run = client.completed_job(receipt["job_id"])
        survivor = _failure_check(client, run, 400.0)
        receipt["saved_run"] = run
        receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
        return {"job_id": job["id"], "state": job["state"], "surviving_gbps": survivor["load_gbps"]}

    assert job["state"] == "succeeded", job
    original = receipt["saved_run"]
    assert client.json(f"/api/runs/{original['id']}") == original
    return {"job_id": job["id"], "run_id": original["id"], "full_run_reloaded": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--database", choices=("sqlite", "postgresql"))
    parser.add_argument("--jobs", action="store_true")
    parser.add_argument("--report", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument(
        "--phase",
        choices=("verify", "enqueue", "assert-queued", "assert-complete", "after-restart"),
        default="verify",
    )
    args = parser.parse_args()
    client = Planner(args.base)
    health = client.ready(args.database)
    if args.phase == "verify":
        evidence = verify_planning(client, queued=args.jobs)
    else:
        if args.receipt is None:
            parser.error("--receipt is required for a durability phase")
        evidence = verify_durability(client, args.phase, args.receipt)
    serialized = json.dumps({"phase": args.phase, "database": health["database"], **evidence}, indent=2)
    print(serialized)
    if args.report:
        args.report.write_text(serialized + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
