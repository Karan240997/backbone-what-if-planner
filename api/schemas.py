"""Validated input shapes for topology edits, runs and demand requests."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Id = Annotated[str, StringConstraints(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_.:-]+$")]
Month = Annotated[str, StringConstraints(pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$")]
Kind = Literal["terrestrial", "subsea", "peering"]
PositiveNumber = Annotated[float, Field(gt=0, le=1_000_000)]
AnnualRate = Annotated[float, Field(gt=-1, le=2)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class CreateScenario(Input):
    name: str = Field(min_length=1, max_length=120)
    base_version: Id = "baseline"


class AddSite(Input):
    id: Id
    name: str = Field(min_length=1, max_length=120)
    region: str = Field(min_length=1, max_length=32)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    timezone: str = Field(default="UTC", min_length=1, max_length=80)
    role: Literal["core", "aggregation", "edge"] = "core"


class AddLink(Input):
    id: Id
    source: Id
    target: Id
    capacity_gbps: PositiveNumber
    cost: PositiveNumber
    kind: Kind = "terrestrial"
    physical_id: Id | None = None
    srlgs: list[Id] = Field(default_factory=list, max_length=16)
    enabled: bool = True
    latency_ms: float = Field(default=1.0, ge=0, le=100_000)


class LinkEdit(Input):
    id: Id
    capacity_gbps: PositiveNumber | None = None
    cost: PositiveNumber | None = None
    enabled: bool | None = None

    @model_validator(mode="after")
    def require_change(self) -> "LinkEdit":
        if self.capacity_gbps is None and self.cost is None and self.enabled is None:
            raise ValueError("Provide a capacity, routing cost or enabled status.")
        return self


class ScenarioEdits(Input):
    links: list[LinkEdit] = Field(default_factory=list, max_length=1000)
    add_sites: list[AddSite] = Field(default_factory=list, max_length=1000)
    add_links: list[AddLink] = Field(default_factory=list, max_length=2000)

    @model_validator(mode="after")
    def require_unique_ids(self) -> "ScenarioEdits":
        for field in (self.links, self.add_sites, self.add_links):
            identifiers = {item.id for item in field}
            if len(identifiers) != len(field):
                raise ValueError("Each ID may appear only once in an edit list.")
        return self


class PlanningOptions(Input):
    growth_case: Id = "expected"
    # Omission selects the configured failure catalogue defaults. An empty list
    # evaluates normal operation alone and is a distinct input to the run cache.
    failure_sets: list[Id] | None = Field(default=None, max_length=20)
    horizon_months: int | None = Field(default=None, ge=1, le=60)
    service_growth: dict[Id, AnnualRate] = Field(default_factory=dict, max_length=30)


class RunInput(PlanningOptions):
    start_month: Month | None = None


class ParseRequest(PlanningOptions):
    text: str = Field(min_length=1, max_length=1000)
    scenario_id: Id = "baseline"
    run_start_month: Month | None = None


class DemandRequest(RunInput):
    scenario_id: Id = "baseline"
    source: Id
    target: Id
    service: Id
    extra_gbps: PositiveNumber
    # The assessment window can start before a service begins sending extra traffic.
    start_month: Month
    run_start_month: Month | None = None

    @model_validator(mode="after")
    def require_distinct_sites(self) -> "DemandRequest":
        if self.source == self.target:
            raise ValueError("Source and destination must be different sites.")
        return self


RequestField = Literal["source", "target", "service", "extra_gbps", "start_month", "intent"]


class ParseIssue(Input):
    field: RequestField
    message: str


class ParsedRequest(Input):
    parser: Literal["deterministic-v1"] = "deterministic-v1"
    status: Literal["ready", "clarification_needed"]
    proposal: DemandRequest | None
    issues: list[ParseIssue]
    recognized: dict[str, str | float]
