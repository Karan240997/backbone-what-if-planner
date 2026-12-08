"""Turn saved directional calculations into physical-circuit orders and auditable failure counts."""

from collections import defaultdict
from collections.abc import Iterable

from planner.engine import Link, RoutingPlan, Topology


def circuit_procurement(topology: Topology, link_rows: list[dict]) -> dict:
    """Schedule one horizon-sized full-duplex order at the earliest directional deadline."""
    rows = {row["link_id"]: row for row in link_rows}
    inventory: defaultdict[tuple[str | None, str], list[Link]] = defaultdict(list)
    for link in topology.links:
        # Keep unassigned IDs in a separate namespace from real physical circuit IDs.
        inventory[(link.physical_id, "" if link.physical_id else link.id)].append(link)

    orders, review = [], []
    for (physical_id, _), links in inventory.items():
        demand = [rows[link.id] for link in links if rows[link.id]["add_gbps"] > 0]
        if not demand:
            continue
        members = sorted(links, key=lambda link: link.id)
        ids = [link.id for link in members]
        if physical_id is None or len(members) != 2:
            review.append(
                {"physical_id": physical_id, "link_ids": ids, "reason": "Missing unique duplex pair"}
            )
            continue
        first, second = members
        if (first.source, first.target) != (second.target, second.source):
            review.append(
                {"physical_id": physical_id, "link_ids": ids, "reason": "Missing reverse direction"}
            )
            continue
        if (first.capacity_gbps, first.kind, first.enabled) != (
            second.capacity_gbps,
            second.kind,
            second.enabled,
        ):
            review.append(
                {"physical_id": physical_id, "link_ids": ids, "reason": "Asymmetric circuit inventory"}
            )
            continue
        # Both directions use the same purchase increment. The larger rounded deficit
        # covers both requirements with one purchase, even when both directions breach.
        add = max(row["add_gbps"] for row in demand)
        required = max(row["required_gbps"] for row in demand)
        orders.append(
            {
                "physical_id": physical_id,
                "link_ids": ids,
                "order_by": min(row["order_by"] for row in demand),
                "capacity_gbps_each_way": first.capacity_gbps,
                "add_gbps_each_way": add,
                "target_gbps_each_way": first.capacity_gbps + add,
                "sizing_link_ids": sorted(
                    row["link_id"] for row in demand if row["required_gbps"] == required
                ),
            }
        )
    return {
        "orders": sorted(orders, key=lambda row: (row["order_by"], row["physical_id"])),
        "inventory_review": sorted(review, key=lambda row: row["link_ids"]),
    }


def group_outages(plans: Iterable[RoutingPlan]) -> list[list[RoutingPlan]]:
    """Group names by forwarding graph and offline endpoints, preserving catalogue order."""
    groups: defaultdict[tuple[frozenset[str], frozenset[str]], list[RoutingPlan]] = defaultdict(list)
    for plan in plans:
        groups[(plan.active_links, plan.failure.disabled_sites)].append(plan)
    return list(groups.values())


def failure_equivalence(groups: list[list[RoutingPlan]]) -> dict:
    return {
        "distinct_count": len(groups),
        "alias_groups": [[plan.failure.id for plan in group] for group in groups if len(group) > 1],
    }
