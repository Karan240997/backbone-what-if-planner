from __future__ import annotations

import random
import unittest
from collections import defaultdict
from datetime import date
from math import isclose

from hypothesis import given, settings
from hypothesis import strategies as st

from planner.engine import (
    Demand,
    Failure,
    Link,
    Policy,
    RoutingPlan,
    Site,
    Topology,
    expand_failures,
    plan_capacity,
    simulate,
)


def make_topology(site_ids: str, *links: Link) -> Topology:
    return Topology(tuple(Site(site, site, "US") for site in site_ids), links)


def five_node_topology() -> Topology:
    return make_topology(
        "SABCT",
        Link("sa", "S", "A", 100, 1, latency_ms=2),
        Link("sb", "S", "B", 100, 1, latency_ms=4),
        Link("at", "A", "T", 100, 2, latency_ms=8),
        Link("bt", "B", "T", 100, 2, latency_ms=16),
        Link("bc", "B", "C", 100, 1, latency_ms=10),
        Link("ct", "C", "T", 100, 1, latency_ms=26),
    )


def reference_routes(
    topology: Topology, source: str, target: str, down: frozenset[str]
) -> tuple[list[tuple[Link, ...]], dict[str, float]]:
    """Find simple paths exhaustively, then split by the next edge in each prefix."""
    outgoing: dict[str, list[Link]] = defaultdict(list)
    for link in topology.links:
        if link.id not in down and link.enabled:
            outgoing[link.source].append(link)

    def simple_paths(site: str, visited: set[str]) -> list[tuple[Link, ...]]:
        if site == target:
            return [()]
        return [
            (link, *suffix)
            for link in outgoing[site]
            if link.target not in visited
            for suffix in simple_paths(link.target, visited | {link.target})
        ]

    paths = simple_paths(source, {source})
    shortest_cost = min((sum(link.cost for link in path) for path in paths), default=0)
    shortest = [path for path in paths if sum(link.cost for link in path) == shortest_cost]
    fractions: dict[str, float] = defaultdict(float)

    def split(suffixes: list[tuple[Link, ...]], share: float) -> None:
        by_hop: dict[str, list[tuple[Link, ...]]] = defaultdict(list)
        for path in suffixes:
            if path:
                by_hop[path[0].id].append(path[1:])
        for link_id, tails in by_hop.items():
            fractions[link_id] += share / len(by_hop)
            split(tails, share / len(by_hop))

    split(shortest, 1)
    return shortest, dict(fractions)


@settings(derandomize=True, max_examples=32)
@given(
    media=st.integers(min_value=0, max_value=100_000),
    sync=st.integers(min_value=0, max_value=100_000),
    down=st.frozensets(st.sampled_from(("sa", "sb", "at", "bt", "bc", "ct"))),
)
def test_independent_service_loads_add_under_arbitrary_link_cuts(
    media: int, sync: int, down: frozenset[str]
) -> None:
    plan = RoutingPlan(five_node_topology(), Failure("cut", disabled_links=down))
    media_demand = Demand("S", "T", "media", media)
    sync_demand = Demand("S", "T", "sync", sync)
    media_only = plan.simulate((media_demand,))
    sync_only = plan.simulate((sync_demand,))
    together = plan.simulate((media_demand, sync_demand))

    assert together.delivered_gbps + together.stranded_gbps == media + sync
    assert together.delivered_gbps == media_only.delivered_gbps + sync_only.delivered_gbps
    assert together.stranded_gbps == media_only.stranded_gbps + sync_only.stranded_gbps
    for link_id, combined in together.links.items():
        assert isclose(
            combined.load_gbps, media_only.links[link_id].load_gbps + sync_only.links[link_id].load_gbps
        )


class RoutingTests(unittest.TestCase):
    def test_hop_by_hop_split_uses_half_quarter_quarter(self) -> None:
        result = simulate(five_node_topology(), (Demand("S", "T", "media", 120),))

        self.assertEqual(
            {link_id: record.load_gbps for link_id, record in result.links.items()},
            {"sa": 60, "sb": 60, "at": 60, "bt": 30, "bc": 30, "ct": 30},
        )
        self.assertAlmostEqual(result.pairs[0].latency_ms, 20)
        self.assertEqual((result.total_gbps, result.delivered_gbps, result.stranded_gbps), (120, 120, 0))

    def test_direction_parallel_adjacencies_and_service_load(self) -> None:
        topology = make_topology(
            "ST",
            Link("a", "S", "T", 10, 1),
            Link("b", "S", "T", 10, 1),
            Link("backup", "S", "T", 10, 2),
        )
        demands = (
            Demand("S", "T", "media", 24),
            Demand("S", "T", "sync", 8),
            Demand("T", "S", "media", 12),
        )
        result = simulate(topology, demands)

        self.assertEqual(result.links["a"].service_loads, {"media": 12, "sync": 4})
        self.assertEqual(result.links["b"].service_loads, {"media": 12, "sync": 4})
        self.assertAlmostEqual(result.links["a"].utilization, 1.6)
        self.assertEqual(result.links["backup"].load_gbps, 0)
        self.assertEqual((result.total_gbps, result.delivered_gbps, result.stranded_gbps), (44, 32, 12))
        self.assertIsNone(next(pair for pair in result.pairs if pair.source == "T").latency_ms)

    def test_equal_decimal_path_costs_split_despite_binary_roundoff(self) -> None:
        topology = make_topology(
            "SAT",
            Link("st", "S", "T", 100, 0.3),
            Link("sa", "S", "A", 100, 0.1),
            Link("at", "A", "T", 100, 0.2),
            Link("higher", "S", "T", 100, 0.300000000000001),
        )
        result = simulate(topology, (Demand("S", "T", "media", 40),))

        self.assertEqual(
            {link_id: record.load_gbps for link_id, record in result.links.items()},
            {"st": 20, "sa": 20, "at": 20, "higher": 0},
        )

    def test_small_positive_cost_remains_a_valid_dag_edge(self) -> None:
        topology = make_topology(
            "SAT",
            Link("sa", "S", "A", 100, 1e-16),
            Link("at", "A", "T", 100, 1.0),
        )
        result = simulate(topology, (Demand("S", "T", "media", 40),))

        self.assertEqual(result.delivered_gbps, 40)
        self.assertEqual(result.links["sa"].load_gbps, 40)
        self.assertEqual(result.links["at"].load_gbps, 40)

    def test_unused_link_failure_changes_activity_only(self) -> None:
        topology = make_topology("ST", Link("used", "S", "T", 100, 1), Link("idle", "S", "T", 100, 2))
        demands = (Demand("S", "T", "media", 50),)
        normal = simulate(topology, demands)
        cut = simulate(topology, demands, Failure("idle-cut", disabled_links=frozenset({"idle"})))

        self.assertEqual(normal.pairs, cut.pairs)
        self.assertEqual(normal.links["used"], cut.links["used"])
        self.assertFalse(cut.links["idle"].active)
        self.assertEqual(cut.links["idle"].load_gbps, 0)

    def test_failure_plan_requires_a_normal_cache_source(self) -> None:
        topology = make_topology("ST", Link("st", "S", "T", 100, 1))
        normal = RoutingPlan(topology)
        failed = normal.with_failure(Failure("cut", disabled_links=frozenset({"st"})))

        with self.assertRaises(ValueError):
            failed.with_failure(Failure("recovered"))

    def test_site_failure_strands_and_disables_incident_links(self) -> None:
        topology = five_node_topology()
        result = simulate(
            topology,
            (Demand("S", "T", "media", 100),),
            Failure("T-out", disabled_sites=frozenset({"T"})),
        )

        self.assertEqual(result.delivered_gbps, 0)
        self.assertEqual(result.stranded_gbps, 100)
        self.assertEqual(result.pairs[0].stranded_gbps, 100)
        for link_id in ("at", "bt", "ct"):
            self.assertFalse(result.links[link_id].active)
        for record in result.links.values():
            self.assertEqual(record.load_gbps, 0)

    def test_random_small_graphs_match_path_enumeration_and_conserve_flow(self) -> None:
        rng = random.Random(281)
        sites = "ABCDE"
        for trial in range(25):
            links = tuple(
                Link(f"{source}{target}-{index}", source, target, 100, rng.randint(1, 5))
                for source in sites
                for target in sites
                if source != target
                for index in range(rng.choices((0, 1, 2), weights=(5, 4, 1))[0])
            )
            topology = make_topology(sites, *links)
            down = frozenset(link.id for link in links if rng.random() < 0.2)
            demands = tuple(
                Demand(source, target, "media", rng.randint(1, 120))
                for source in sites
                for target in sites
                if source != target
            )
            failure = Failure("trial", disabled_links=down)
            result = simulate(topology, demands, failure)
            normal_plan = RoutingPlan(topology)
            normal_plan.simulate(demands)
            optimized = normal_plan.with_failure(failure).simulate(demands)
            expected_loads: dict[str, float] = defaultdict(float)
            expected_site_balance: dict[str, float] = defaultdict(float)
            expected_stranded = 0
            for demand in demands:
                paths, fractions = reference_routes(topology, demand.source, demand.target, down)
                if paths:
                    for link_id, fraction in fractions.items():
                        expected_loads[link_id] += demand.gbps * fraction
                    expected_site_balance[demand.source] += demand.gbps
                    expected_site_balance[demand.target] -= demand.gbps
                else:
                    expected_stranded += demand.gbps

            with self.subTest(trial=trial):
                self.assertEqual(optimized, result)
                actual_site_balance: dict[str, float] = defaultdict(float)
                for link in links:
                    load = result.links[link.id].load_gbps
                    self.assertAlmostEqual(load, expected_loads[link.id])
                    actual_site_balance[link.source] += load
                    actual_site_balance[link.target] -= load
                for site in sites:
                    self.assertAlmostEqual(actual_site_balance[site], expected_site_balance[site])
                self.assertAlmostEqual(result.stranded_gbps, expected_stranded)
                self.assertAlmostEqual(result.delivered_gbps + result.stranded_gbps, result.total_gbps)

    def test_class_avoidance_and_pinned_route(self) -> None:
        topology = make_topology(
            "SAT",
            Link("direct", "S", "T", 100, 1, kind="subsea"),
            Link("sa", "S", "A", 100, 2),
            Link("at", "A", "T", 100, 2),
        )
        policy = Policy(
            avoid_kinds={"local": frozenset({"subsea"})},
            pinned_paths={("S", "T", "pinned"): ("sa", "at")},
        )
        demands = (
            Demand("S", "T", "media", 10),
            Demand("S", "T", "sync", 20, "local"),
            Demand("S", "T", "messages", 30, "pinned"),
        )
        result = simulate(topology, demands, policy=policy)

        self.assertEqual(result.links["direct"].service_loads, {"media": 10})
        self.assertEqual(result.links["sa"].service_loads, {"sync": 20, "messages": 30})
        self.assertEqual(result.links["at"].service_loads, {"sync": 20, "messages": 30})

        failure = Failure("sa-cut", disabled_links=frozenset({"sa"}))
        cut = simulate(topology, demands, failure, policy)
        cached_plan = RoutingPlan(topology, policy=policy)
        cached_plan.simulate(demands)
        self.assertEqual(cached_plan.with_failure(failure).simulate(demands), cut)
        self.assertEqual(cut.links["direct"].load_gbps, 10)
        self.assertEqual(cut.stranded_gbps, 50)

    def test_pin_with_a_cycle_is_rejected(self) -> None:
        topology = make_topology(
            "SAT",
            Link("sa", "S", "A", 100, 1),
            Link("as", "A", "S", 100, 1),
            Link("st", "S", "T", 100, 1),
        )
        policy = Policy(pinned_paths={("S", "T", "default"): ("sa", "as", "st")})
        with self.assertRaises(ValueError):
            RoutingPlan(topology, policy=policy)

    def test_routing_plan_can_be_reused_across_demand_snapshots(self) -> None:
        topology = five_node_topology()
        plan = RoutingPlan(topology)
        initial = plan.simulate((Demand("S", "T", "media", 120),))
        grown = plan.simulate((Demand("S", "T", "media", 240),))
        self.assertEqual(initial.links["sa"].load_gbps, 60)
        self.assertEqual(grown.links["sa"].load_gbps, 120)
        self.assertEqual(grown.links["sa"].service_loads, {"media": 120})

    def test_local_demand_uses_zero_network_capacity_and_obeys_site_availability(self) -> None:
        topology = make_topology("ST", Link("st", "S", "T", 100, 1))
        demand = (Demand("S", "S", "sync", 15),)
        normal = simulate(topology, demand)
        failed = simulate(topology, demand, Failure("site-down", disabled_sites=frozenset({"S"})))

        self.assertEqual(normal.delivered_gbps, 15)
        self.assertEqual(normal.pairs[0].latency_ms, 0)
        self.assertEqual(normal.links["st"].load_gbps, 0)
        self.assertEqual(failed.delivered_gbps, 0)
        self.assertEqual(failed.stranded_gbps, 15)

    def test_unknown_demand_endpoint_and_failure_selector_are_rejected(self) -> None:
        topology = make_topology("ST", Link("st", "S", "T", 100, 1))
        with self.assertRaises(ValueError):
            simulate(topology, (Demand("S", "X", "sync", 15),))
        with self.assertRaises(ValueError):
            simulate(topology, (), Failure("invalid-cut", disabled_srlgs=frozenset({"missing"})))


class ModelValidationTests(unittest.TestCase):
    def test_negative_nonfinite_and_self_loop_inputs_are_rejected(self) -> None:
        for cost in (0.0, -1.0, float("nan"), float("inf")):
            with self.subTest(cost=cost), self.assertRaises(ValueError):
                Link("st", "S", "T", 100, cost)
        with self.assertRaises(ValueError):
            Link("st", "S", "T", 0, 1)
        with self.assertRaises(ValueError):
            Link("loop", "S", "S", 100, 1)
        with self.assertRaises(ValueError):
            Demand("S", "T", "media", -1)

    def test_inconsistent_topology_identifiers_are_rejected(self) -> None:
        st = Link("st", "S", "T", 100, 1, physical_id="fiber")
        with self.assertRaises(ValueError):
            make_topology("SST", st)
        with self.assertRaises(ValueError):
            make_topology("ST", st, st)
        with self.assertRaises(ValueError):
            make_topology("S", st)
        with self.assertRaises(ValueError):
            make_topology("SAT", st, Link("sa", "S", "A", 100, 1, physical_id="fiber"))


class FailureAndSizingTests(unittest.TestCase):
    def test_physical_fiber_and_maintenance_failure_sets(self) -> None:
        topology = make_topology(
            "SAT",
            Link("st", "S", "T", 100, 1, physical_id="long", srlgs=("shared",)),
            Link("ts", "T", "S", 100, 1, physical_id="long", srlgs=("shared",)),
            Link("sa", "S", "A", 100, 1, srlgs=("shared",)),
            Link("at", "A", "T", 100, 1),
        )
        cases = {
            failure.id: failure
            for failure in expand_failures(
                topology,
                [
                    {"name": "n1", "kind": "each_link"},
                    {"name": "fibers", "kind": "each_srlg"},
                    {"name": "site", "kind": "explicit", "fail": {"sites": ["A"]}},
                    {
                        "name": "maintenance",
                        "kind": "combo",
                        "base": {"links": ["at"]},
                        "each": "each_srlg",
                    },
                ],
            )
        }

        demands = (Demand("S", "T", "media", 100),)
        normal_plan = RoutingPlan(topology)
        normal_plan.simulate(demands)
        expected_down = {
            "n1:long": {"st", "ts"},
            "fibers:shared": {"st", "ts", "sa"},
            "site": {"sa", "at"},
            "maintenance:shared": {"st", "ts", "sa", "at"},
        }
        for case_id, expected in expected_down.items():
            with self.subTest(case=case_id):
                failure = cases[case_id]
                result = simulate(topology, demands, failure)
                self.assertEqual(normal_plan.with_failure(failure).simulate(demands), result)
                inactive = {link_id for link_id, link in result.links.items() if not link.active}
                self.assertEqual(inactive, expected)
        physical_cut = simulate(topology, demands, cases["n1:long"])
        maintenance_cut = simulate(topology, demands, cases["maintenance:shared"])
        self.assertEqual(physical_cut.links["at"].load_gbps, 100)
        self.assertEqual(maintenance_cut.stranded_gbps, 100)

    def test_region_pair_failure_removes_direct_links_but_preserves_a_transit_region(self) -> None:
        topology = Topology(
            (Site("S", "S", "US"), Site("E", "E", "EU"), Site("P", "P", "APAC")),
            (
                Link("sp", "S", "P", 100, 1),
                Link("ps", "P", "S", 100, 1),
                Link("se", "S", "E", 100, 1),
                Link("ep", "E", "P", 100, 1),
            ),
        )
        (failure,) = expand_failures(
            topology,
            [{"name": "pacific-cut", "kind": "explicit", "fail": {"region_pairs": [["US", "APAC"]]}}],
        )
        result = simulate(topology, (Demand("S", "P", "media", 90),), failure)

        self.assertFalse(result.links["sp"].active)
        self.assertFalse(result.links["ps"].active)
        self.assertEqual(result.links["se"].load_gbps, 90)
        self.assertEqual(result.links["ep"].load_gbps, 90)
        self.assertEqual(result.stranded_gbps, 0)

    def test_bad_failure_catalogs_do_not_turn_into_healthy_simulations(self) -> None:
        topology = make_topology("ST", Link("st", "S", "T", 100, 1))
        definitions = (
            [{"name": "invalid", "kind": "explicit", "fail": {"links": "st"}}],
            [{"name": "invalid", "kind": "explicit", "fail": {"links": ["unknown"]}}],
            [{"name": "invalid", "kind": "explicit", "fail": {"sites": [""]}}],
            [{"name": "invalid", "kind": "explicit", "fail": {"region_pairs": [["US", "US"]]}}],
            [{"name": "invalid", "kind": "unknown"}],
            [{"name": "normal", "kind": "each_link"}],
            [{"name": "duplicate", "kind": "each_link"}] * 2,
        )
        for specs in definitions:
            with self.subTest(specs=specs), self.assertRaises(ValueError):
                expand_failures(topology, specs)

    def test_sizing_applies_case_limits_months_and_upgrade_steps(self) -> None:
        topology = make_topology(
            "ST",
            Link("a", "S", "T", 100, 1, kind="subsea"),
            Link("b", "S", "T", 100, 1),
        )
        monthly = []
        for demand_gbps in (80, 120, 220):
            demands = (Demand("S", "T", "media", demand_gbps),)
            cut = Failure("b-cut", disabled_links=frozenset({"b"}))
            monthly.append((simulate(topology, demands), simulate(topology, demands, cut)))
        plans = {
            result.link_id: result
            for result in plan_capacity(topology, monthly, start_month=date(2026, 12, 1))
        }

        self.assertAlmostEqual(plans["a"].required_gbps, 220 / 0.9)
        self.assertEqual(plans["a"].add_gbps, 400)
        self.assertEqual(plans["a"].driving_failure_id, "b-cut")
        self.assertEqual(plans["a"].driving_month, date(2027, 2, 1))
        self.assertEqual(plans["a"].driving_service, "media")
        self.assertEqual(plans["a"].exhaustion_month, date(2027, 1, 1))
        self.assertEqual(plans["a"].order_by, date(2026, 1, 1))
        self.assertAlmostEqual(plans["a"].normal_peak_utilization, 1.1)
        self.assertAlmostEqual(plans["a"].failure_peak_utilization, 2.2)
        self.assertAlmostEqual(plans["b"].required_gbps, 110 / 0.7)
        self.assertEqual(plans["b"].add_gbps, 100)
        self.assertEqual(plans["b"].driving_failure_id, "normal")
        self.assertEqual(plans["b"].order_by, date(2026, 11, 1))
        self.assertIsNone(plans["b"].failure_peak_utilization)

    def test_capacity_at_limit_is_not_a_breach_and_under_limit_cannot_remove_capacity(self) -> None:
        topology = make_topology("ST", Link("st", "S", "T", 100, 1))
        equal = simulate(topology, (Demand("S", "T", "media", 70),))
        lower = simulate(topology, (Demand("S", "T", "media", 35),))
        (result,) = plan_capacity(topology, ((equal,), (lower,)), start_month=date(2026, 12, 1))
        self.assertEqual(result.add_gbps, 0)
        self.assertIsNone(result.exhaustion_month)
        self.assertIsNone(result.order_by)
        self.assertEqual(result.traffic_at_risk_gbps, 0)
