"""Types shared by the simulator, failure catalogue, and capacity planner."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from math import isfinite
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class Site:
    id: str
    name: str
    region: str
    lat: float = 0.0
    lon: float = 0.0
    timezone: str = "UTC"
    role: str = "core"

    def __post_init__(self) -> None:
        if not self.id or not self.name or not self.region:
            raise ValueError("Each site needs an ID, name, and region")
        if not (-90 <= self.lat <= 90 and -180 <= self.lon <= 180):
            raise ValueError(f"Site {self.id!r} has invalid geographic coordinates")


@dataclass(frozen=True, slots=True)
class Link:
    """One forwarding direction, with optional circuit and shared-risk membership."""

    id: str
    source: str
    target: str
    capacity_gbps: float
    cost: float
    kind: str = "terrestrial"
    physical_id: str | None = None
    srlgs: tuple[str, ...] = ()
    enabled: bool = True
    latency_ms: float = 1.0

    def __post_init__(self) -> None:
        if not self.id or not self.source or not self.target or not self.kind:
            raise ValueError("Each link needs an ID, endpoints, and link type")
        if self.source == self.target:
            raise ValueError(f"Link {self.id!r} must connect distinct sites")
        if not isfinite(self.capacity_gbps) or self.capacity_gbps <= 0:
            raise ValueError(f"Link {self.id!r} must have a positive finite capacity")
        if not isfinite(self.cost) or self.cost <= 0:
            raise ValueError(f"Link {self.id!r} must have a positive finite routing cost")
        if not isfinite(self.latency_ms) or self.latency_ms < 0:
            raise ValueError(f"Link {self.id!r} must have a finite, nonnegative latency")
        if self.physical_id == "" or any(not group for group in self.srlgs):
            raise ValueError(f"Link {self.id!r} has an empty physical or fiber group ID")
        object.__setattr__(self, "srlgs", tuple(self.srlgs))


@dataclass(frozen=True, slots=True)
class Demand:
    source: str
    target: str
    service: str
    gbps: float
    traffic_class: str = "default"

    def __post_init__(self) -> None:
        if not (self.source and self.target and self.service and self.traffic_class):
            raise ValueError("Each demand needs endpoints, a service, and a traffic class")
        if not isfinite(self.gbps) or self.gbps < 0:
            raise ValueError("Demand must be finite and nonnegative")


@dataclass(frozen=True, slots=True)
class Topology:
    """A snapshot with unique directed IDs and consistent physical circuit endpoints."""

    sites: tuple[Site, ...]
    links: tuple[Link, ...]

    def __post_init__(self) -> None:
        site_ids = {site.id for site in self.sites}
        if len(site_ids) != len(self.sites):
            raise ValueError("Site IDs must be unique")
        if len({link.id for link in self.links}) != len(self.links):
            raise ValueError("Link IDs must be unique")
        physical_endpoints: dict[str, frozenset[str]] = {}
        for link in self.links:
            endpoints = frozenset((link.source, link.target))
            if not endpoints <= site_ids:
                raise ValueError(f"Link {link.id!r} refers to an unknown site")
            if link.physical_id is not None:
                physical_pair = physical_endpoints.setdefault(link.physical_id, endpoints)
                if physical_pair != endpoints:
                    raise ValueError(f"Physical link {link.physical_id!r} has inconsistent endpoints")
        object.__setattr__(self, "sites", tuple(self.sites))
        object.__setattr__(self, "links", tuple(self.links))


@dataclass(frozen=True, slots=True)
class Failure:
    id: str
    disabled_links: frozenset[str] = frozenset()
    disabled_srlgs: frozenset[str] = frozenset()
    disabled_sites: frozenset[str] = frozenset()
    disabled_physical_ids: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("Each failure needs an ID")
        for name in ("disabled_links", "disabled_srlgs", "disabled_sites", "disabled_physical_ids"):
            object.__setattr__(self, name, frozenset(getattr(self, name)))


@dataclass(frozen=True, slots=True)
class Policy:
    """Link-kind exclusions by traffic class and hard pins by pair and class."""

    avoid_kinds: Mapping[str, frozenset[str]] = field(default_factory=dict)
    pinned_paths: Mapping[tuple[str, str, str], tuple[str, ...]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        restrictions = {
            traffic_class: frozenset(kinds) for traffic_class, kinds in self.avoid_kinds.items()
        }
        pins = {key: tuple(path) for key, path in self.pinned_paths.items()}
        object.__setattr__(self, "avoid_kinds", MappingProxyType(restrictions))
        object.__setattr__(self, "pinned_paths", MappingProxyType(pins))


@dataclass(frozen=True, slots=True)
class LinkResult:
    link_id: str
    load_gbps: float
    capacity_gbps: float
    utilization: float | None
    active: bool
    service_loads: dict[str, float]


@dataclass(frozen=True, slots=True)
class PairResult:
    source: str
    target: str
    service: str
    traffic_class: str
    demand_gbps: float
    delivered_gbps: float
    stranded_gbps: float
    latency_ms: float | None


@dataclass(frozen=True, slots=True)
class Simulation:
    failure_id: str
    links: dict[str, LinkResult]
    pairs: tuple[PairResult, ...]
    total_gbps: float
    delivered_gbps: float
    stranded_gbps: float


@dataclass(frozen=True, slots=True)
class CapacityPlan:
    link_id: str
    capacity_gbps: float
    required_gbps: float
    add_gbps: float
    driving_failure_id: str | None
    driving_month: date | None
    driving_service: str | None
    exhaustion_month: date | None
    order_by: date | None
    traffic_at_risk_gbps: float
    peak_utilization: float | None
    normal_peak_utilization: float | None = None
    failure_peak_utilization: float | None = None
