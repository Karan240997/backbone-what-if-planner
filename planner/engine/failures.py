"""Expand engineer-authored failure definitions against an immutable topology."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from .models import Failure, Topology


@dataclass(frozen=True, slots=True)
class FailureIndex:
    link_ids: frozenset[str]
    physical_ids: frozenset[str]
    directed_only_ids: frozenset[str]
    srlgs: frozenset[str]
    site_ids: frozenset[str]
    link_regions: dict[str, frozenset[str]]
    regions: frozenset[str]

    @classmethod
    def from_topology(cls, topology: Topology) -> "FailureIndex":
        site_regions = {site.id: site.region for site in topology.sites}
        return cls(
            frozenset(link.id for link in topology.links),
            frozenset(link.physical_id for link in topology.links if link.physical_id is not None),
            frozenset(link.id for link in topology.links if link.physical_id is None),
            frozenset(group for link in topology.links for group in link.srlgs),
            frozenset(site_regions),
            {
                link.id: frozenset((site_regions[link.source], site_regions[link.target]))
                for link in topology.links
            },
            frozenset(site_regions.values()),
        )


def _sequence(value: object, field: str) -> Sequence[object]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise ValueError(f"Failure field {field!r} must be a list")
    return value


def _names(value: object, field: str) -> frozenset[str]:
    names = set()
    for name in _sequence(value, field):
        if not isinstance(name, str) or not name:
            raise ValueError(f"Failure field {field!r} must contain nonempty names")
        names.add(name)
    return frozenset(names)


def _block(index: FailureIndex, failure_id: str, block: object) -> Failure:
    if not isinstance(block, Mapping):
        raise ValueError(f"Failure {failure_id!r} must provide a mapping of disabled assets")
    unknown_fields = block.keys() - {
        "links",
        "directed_links",
        "physical_links",
        "srlg",
        "sites",
        "region_pairs",
    }
    if unknown_fields:
        raise ValueError(f"Failure {failure_id!r} has unknown fields: {sorted(unknown_fields)}")
    links = _names(block.get("links", ()), "links")
    # Prefer the physical circuit when a shorthand ID matches both kinds of asset.
    physical = (links & index.physical_ids) | _names(block.get("physical_links", ()), "physical_links")
    directed = (links - index.physical_ids) | _names(block.get("directed_links", ()), "directed_links")
    srlgs = _names(block.get("srlg", ()), "srlg")
    sites = _names(block.get("sites", ()), "sites")
    region_pairs = set()
    for entry in _sequence(block.get("region_pairs", ()), "region_pairs"):
        pair = _names(entry, "region_pairs")
        if len(pair) != 2 or pair - index.regions:
            raise ValueError("Each failed region pair must contain two distinct known regions")
        region_pairs.add(pair)
    directed |= frozenset(link_id for link_id, pair in index.link_regions.items() if pair in region_pairs)
    for label, unknown in (
        ("links", directed - index.link_ids),
        ("physical links", physical - index.physical_ids),
        ("fiber groups", srlgs - index.srlgs),
        ("sites", sites - index.site_ids),
    ):
        if unknown:
            raise ValueError(f"Failure {failure_id!r} refers to unknown {label}: {sorted(unknown)}")
    return Failure(failure_id, directed, srlgs, sites, physical)


def _sweep(index: FailureIndex, kind: object, base: Failure) -> Iterable[Failure]:
    if kind == "each_link":
        # Sweep one outage per circuit, with standalone directed edges as separate cases.
        for link_id in sorted(index.physical_ids):
            yield replace(
                base,
                id=f"{base.id}:{link_id}",
                disabled_physical_ids=base.disabled_physical_ids | {link_id},
            )
        for link_id in sorted(index.directed_only_ids):
            suffix = f"directed:{link_id}" if link_id in index.physical_ids else link_id
            yield replace(base, id=f"{base.id}:{suffix}", disabled_links=base.disabled_links | {link_id})
    elif kind == "each_srlg":
        for group in sorted(index.srlgs):
            yield replace(base, id=f"{base.id}:{group}", disabled_srlgs=base.disabled_srlgs | {group})
    elif kind in ("each_site", "each_node"):
        for site in sorted(index.site_ids):
            yield replace(base, id=f"{base.id}:{site}", disabled_sites=base.disabled_sites | {site})
    else:
        raise ValueError(f"Unsupported failure sweep {kind!r}")


def expand_failures(topology: Topology, specs: Iterable[Mapping[str, object]]) -> tuple[Failure, ...]:
    """Expand each catalogue entry into named, validated failure cases.

    ``links`` accepts physical IDs and directed edge IDs. Use ``directed_links`` to
    select a single edge when its ID is also a physical ID. A ``region_pairs`` list
    selects direct links between the named regions, including both directions.
    """
    index = FailureIndex.from_topology(topology)
    failures = []
    for spec in specs:
        name = spec.get("name")
        if not isinstance(name, str) or not name or name == "normal":
            raise ValueError("Each failure-set name must be nonempty and distinct from 'normal'")
        kind = spec.get("kind")
        if kind == "explicit":
            failures.append(_block(index, name, spec.get("fail")))
        elif kind == "combo":
            failures.extend(_sweep(index, spec.get("each"), _block(index, name, spec.get("base"))))
        else:
            failures.extend(_sweep(index, kind, Failure(name)))
    if len({failure.id for failure in failures}) != len(failures):
        raise ValueError("Expanded failure IDs must be unique")
    return tuple(failures)
