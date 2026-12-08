"""Check full-duplex purchasing, failure aliases, and retrieval of older directional studies."""

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import create_app
from api.reporting import circuit_procurement, failure_equivalence, group_outages
from planner.engine import Failure, Link, RoutingPlan, Site, Topology


def two_way_topology() -> Topology:
    return Topology(
        (Site("A", "Alpha", "US"), Site("B", "Beta", "US")),
        (Link("out", "A", "B", 100, 1, physical_id="AB"), Link("back", "B", "A", 100, 1, physical_id="AB")),
    )


def test_duplex_purchase_uses_larger_rounded_addition_and_earliest_order_date():
    # With 100G hardware steps, 101G of required capacity rounds to +100G;
    # 249G rounds to +200G. The smaller need arrives first.
    rows = [
        {"link_id": "out", "required_gbps": 249, "add_gbps": 200, "order_by": "2027-07-01"},
        {"link_id": "back", "required_gbps": 101, "add_gbps": 100, "order_by": "2027-04-01"},
    ]
    plan = circuit_procurement(two_way_topology(), rows)
    assert plan == {
        "orders": [
            {
                "physical_id": "AB",
                "link_ids": ["back", "out"],
                "sizing_link_ids": ["out"],
                "order_by": "2027-04-01",
                "capacity_gbps_each_way": 100,
                "add_gbps_each_way": 200,
                "target_gbps_each_way": 300,
            }
        ],
        "inventory_review": [],
    }


def test_asymmetric_and_unpaired_upgrades_require_inventory_confirmation():
    base = two_way_topology()
    fwd, rev = base.links
    one_way = replace(fwd, id="one", physical_id=None)
    parallel = replace(fwd, id="parallel", physical_id="AC")
    topo = replace(base, links=(fwd, replace(rev, capacity_gbps=200), one_way, parallel))
    rows = [{"link_id": link.id, "add_gbps": 100} for link in topo.links]
    result = circuit_procurement(topo, rows)
    assert result["orders"] == []
    assert {tuple(row["link_ids"]) for row in result["inventory_review"]} == {
        ("back", "out"),
        ("one",),
        ("parallel",),
    }


def test_site_loss_has_different_semantics_from_losing_all_its_links():
    topo = two_way_topology()
    normal = RoutingPlan(topo)
    groups = group_outages(
        normal.with_failure(failure)
        for failure in (
            Failure("cable", disabled_physical_ids=frozenset(["AB"])),
            Failure("both_directions", disabled_links=frozenset(["out", "back"])),
            Failure("site_A", disabled_sites=frozenset(["A"])),
        )
    )
    assert failure_equivalence(groups) == {
        "distinct_count": 2,
        "alias_groups": [["cable", "both_directions"]],
    }


def test_alias_replay_and_paired_upgrade_through_http(tmp_path: Path):
    with TestClient(create_app(tmp_path / "planner.sqlite3")) as client:
        baseline = client.get("/api/baseline/run").json()
        assert baseline["summary"]["failure_count"] == 39
        assert baseline["failure_equivalence"]["distinct_count"] == 33
        assert len(baseline["failure_equivalence"]["alias_groups"]) == 6
        first, alias = ("n1-links:PAC-SEA-NRT", "fiber-cuts:PAC-1")
        assert [first, alias] in baseline["failure_equivalence"]["alias_groups"]
        assert {first, alias} <= {f["id"] for f in baseline["failures"]}

        def replay(name):
            snap = client.get(f"/api/runs/{baseline['id']}/failures/{name}").json()
            assert snap.pop("failure_id") == name
            return snap

        assert replay(first) == replay(alias)
        order = next(
            o for o in baseline["circuit_procurement"]["orders"] if o["physical_id"] == "PAC-SJC-ICN"
        )
        assert order["order_by"] == "2026-07-01"
        assert order["target_gbps_each_way"] == 800
        assert order["sizing_link_ids"] == ["PAC-SJC-ICN-F"]
        branch = client.post("/api/scenarios", json={"name": "Procure PAC-2"}).json()["id"]
        edits = [{"id": id_, "capacity_gbps": order["target_gbps_each_way"]} for id_ in order["link_ids"]]
        assert client.patch(f"/api/scenarios/{branch}/edits", json={"links": edits}).status_code == 200
        after = client.post(f"/api/scenarios/{branch}/runs", json={}).json()
        assert all(o["physical_id"] != "PAC-SJC-ICN" for o in after["circuit_procurement"]["orders"])
        pair = [link for link in after["links"] if link["link_id"] in order["link_ids"]]
        assert len(pair) == 2 and all(
            link["capacity_gbps"] == 800 and link["add_gbps"] == 0 for link in pair
        )


def test_previous_saved_run_derives_orders_without_rewriting_result(tmp_path: Path):
    db = tmp_path / "planner.sqlite3"
    with TestClient(create_app(db)) as client:
        r = client.get("/api/baseline/run?failure_sets=trans-pacific-single").json()
        fingerprint = r["provenance"]["input_hash"]
        with sqlite3.connect(db) as conn:
            stored = json.loads(
                conn.execute("SELECT result FROM run_cache WHERE input_hash=?", (fingerprint,)).fetchone()[
                    0
                ]
            )
            del stored["circuit_procurement"], stored["failure_equivalence"]
            conn.execute(
                "UPDATE run_cache SET result=? WHERE input_hash=?", (json.dumps(stored), fingerprint)
            )
        assert client.get(f"/api/runs/{r['id']}").json() == r
        assert client.get("/api/baseline/run?failure_sets=trans-pacific-single").json() == r
        with sqlite3.connect(db) as conn:
            assert (
                json.loads(
                    conn.execute(
                        "SELECT result FROM run_cache WHERE input_hash=?", (fingerprint,)
                    ).fetchone()[0]
                )
                == stored
            )
