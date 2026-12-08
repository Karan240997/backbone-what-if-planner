from collections import Counter

from gen.demo import SERVICES, benchmark_demands, build_demo, generate_backbone
from planner.engine import Failure, RoutingPlan


def test_demo_has_directional_circuits_and_shared_groups() -> None:
    topology, demands = build_demo()
    assert {site.region for site in topology.sites} == {"US", "EU", "APAC"}
    assert len(topology.sites) == 12
    assert set(Counter(link.physical_id for link in topology.links).values()) == {2}
    assert {demand.service for demand in demands} == set(SERVICES)
    case = Failure("pac-1", disabled_srlgs=frozenset({"PAC-1"}))
    plan = RoutingPlan(topology, case)
    assert {"PAC-SEA-NRT-F", "PAC-SEA-NRT-R"}.isdisjoint(plan.active_links)
    result = plan.simulate(demands)
    assert abs(result.total_gbps - result.delivered_gbps - result.stranded_gbps) < 1e-8


def test_scale_topology_is_reproducible_and_routable() -> None:
    topology = generate_backbone(50, 17)
    assert topology == generate_backbone(50, 17)
    assert len(topology.sites) == 50
    demands = benchmark_demands(topology, 12, 17)
    assert len({(demand.source, demand.target) for demand in demands}) == 12
    assert RoutingPlan(topology).simulate(demands).stranded_gbps == 0
