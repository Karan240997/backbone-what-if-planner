"""FastAPI service for testing versioned backbone planning scenarios."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date
from functools import lru_cache
from pathlib import Path
from threading import Event, Lock, Thread
from time import perf_counter
from typing import TYPE_CHECKING, Annotated

import yaml
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from planner.engine import RoutingPlan
from planner.forecast.long_horizon import ARCHIVE_END, demo_long_forecast
from planner.forecast.sizing import site_group_totals

from .memos import incident_memo, planning_memo
from . import jobs
from .evidence import router as evidence_router
from .planning import (
    ENGINE_VERSION,
    PlanningOptionError,
    calculate_run,
    compare_runs,
    demo_config,
    demo_data,
    edited_topology,
    evaluate_request,
    failure_snapshot,
    failures_for,
    merge_edits,
    months_between,
    provenance_for,
    run_inputs,
    stable_hash,
    topology_data,
    topology_from_data,
    topology_view,
)
from .reporting import circuit_procurement, failure_equivalence, group_outages
from .request_parser import parse_demand_request
from .schemas import (
    CreateScenario,
    DemandRequest,
    Id,
    Month,
    ParsedRequest,
    ParseRequest,
    RunInput,
    ScenarioEdits,
)
from .store import Store

if TYPE_CHECKING:
    from planner.forecast.models import Forecast
    from planner.monitor.calibration import Calibration
    from planner.monitor.demo import Telemetry

LOG = logging.getLogger("backbone.api")


def version_id(topology: dict) -> str:
    return "topo-" + stable_hash(topology)


@lru_cache(maxsize=10)
def forecast_data(
    service: str, horizon: int, base_gbps: float, advanced: bool, series_key: str
) -> Forecast:
    from planner.forecast import demo_forecast

    try:
        return demo_forecast(
            service=service,
            horizon_weeks=horizon,
            base_gbps=base_gbps,
            advanced=advanced,
            series_key=series_key,
        )
    except ImportError as error:
        if not advanced:
            raise
        raise HTTPException(
            503, "This deployment does not have the optional advanced forecast packages."
        ) from error


@lru_cache(maxsize=4)
def telemetry_data(rows: int, periods: int) -> Telemetry:
    from planner.monitor import demo_telemetry

    return demo_telemetry(rows=rows, periods=periods)


@lru_cache(maxsize=1)
def calibration_data() -> Calibration:
    from planner.monitor import demo_calibration

    return demo_calibration()


@lru_cache(maxsize=1)
def _archived_pacific_config() -> dict:
    path = Path(__file__).resolve().parents[1] / "scenarios" / "archive" / "pacific-baseline-v1.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def create_app(db_path: Path | None = None, web_dist: Path | None = None) -> FastAPI:
    store = Store.from_env(db_path)
    web_root = web_dist or Path(os.environ.get("BACKBONE_WEB_DIST", "web/dist"))
    config = demo_config()
    demo, demands = demo_data()
    regional_totals = site_group_totals(demands, {site.id: site.region for site in demo.sites})
    baseline_topology = topology_data(demo)
    baseline_version = version_id(baseline_topology)
    stat_lock = Lock()
    stats = {"requests": 0, "errors": 0, "request_seconds": 0.0, "computed_runs": 0, "cache_hits": 0}

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        store.initialize(baseline_version, baseline_topology)
        jobs.initialize_queue(store)
        stopped = Event()
        worker = None
        if jobs.embedded_worker_enabled():
            worker = Thread(target=jobs.work, args=(store, stopped), name="planner-worker", daemon=True)
            worker.start()
        try:
            yield
        finally:
            stopped.set()
            if worker is not None:
                worker.join()

    app = FastAPI(title="Backbone What-If Planner", version="1.0.0", lifespan=lifespan)
    app.include_router(evidence_router)

    @app.middleware("http")
    async def count_requests(request: Request, call_next):
        started = perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            if request.url.path.startswith("/api/"):
                with stat_lock:
                    stats["requests"] += 1
                    stats["errors"] += int(status >= 400)
                    stats["request_seconds"] += perf_counter() - started

    @app.exception_handler(PlanningOptionError)
    async def invalid_options(_: Request, error: PlanningOptionError):
        return JSONResponse({"detail": str(error)}, status_code=422)

    def get_version(conn, version: str) -> dict:
        data = store.read_topology(conn, baseline_version if version == "baseline" else version)
        if data is None:
            raise HTTPException(404, f"Topology version {version!r} does not exist.")
        return data

    def get_scenario(conn, scenario_id: str, *, for_update: bool = False) -> dict:
        scenario = store.read_scenario(conn, scenario_id, for_update=for_update)
        if scenario is None:
            raise HTTPException(404, f"Scenario {scenario_id!r} does not exist.")
        return scenario

    def get_run(conn, run_id: str) -> dict:
        run = store.read_run(conn, run_id)
        if run is None:
            raise HTTPException(404, f"Run {run_id!r} does not exist.")
        return run

    def replay_inputs(run, topology, archived):
        # A saved job carries the actual inputs. Older synchronous reports carried
        # only their fingerprint, which includes even the scenario display labels.
        def matches(candidate):
            candidate_demands, candidate_config = candidate
            if run["inputs"]["growth_case"] not in candidate_config["growth_cases"]:
                return False
            fingerprint = provenance_for(
                topology,
                run["provenance"]["topology_version"],
                candidate_demands,
                candidate_config,
                run["inputs"],
            )
            return fingerprint["input_hash"] == run["provenance"]["input_hash"]

        current = archived if archived is not None else (demands, config)
        if matches(current):
            return current
        if archived is None:
            previous = (demands, _archived_pacific_config())
            if matches(previous):
                return previous
        return None

    def public_run(run: dict) -> dict:
        result = {key: value for key, value in run.items() if key != "request_impact"}
        if "circuit_procurement" in result and "failure_equivalence" in result:
            return result
        # Older runs retain the directional rows and exact topology that produced them.
        version = run["provenance"]["topology_version"]
        with store.connect() as conn:
            topology = topology_from_data(get_version(conn, version))
            archived = jobs.archived_inputs(conn, run["scenario_id"], run["provenance"]["input_hash"])
        result["circuit_procurement"] = circuit_procurement(topology, run["links"])
        recovered = replay_inputs(run, topology, archived)
        if recovered is not None:
            _, run_config = recovered
            normal = RoutingPlan(topology)
            failures = failures_for(topology, run_config, run["failure_sets"])
            result["failure_equivalence"] = failure_equivalence(
                group_outages(normal.with_failure(f) for f in failures[1:])
            )
        return result

    def materialize(scenario_id: str):
        """Read a branch and its immutable base, then apply that copy of the edits in memory."""
        with store.connect() as conn:
            scenario = get_scenario(conn, scenario_id)
            base = get_version(conn, scenario["base_version"])
        return scenario, edited_topology(base, scenario["edits"])

    def persist_run(scenario: dict, topology, inputs: dict) -> dict:
        """Complete a synchronous caller's run, releasing the read connection during calculation."""
        data = topology_data(topology)
        version = version_id(data)
        provenance = provenance_for(topology, version, demands, config, inputs)
        input_hash = provenance["input_hash"]
        with store.connect() as conn:
            result = store.read_cached_result(conn, input_hash)
        if result is None:
            started = perf_counter()
            result = calculate_run(topology, demands, config, inputs, provenance)
            LOG.info(
                "completed planning run scenario=%s seconds=%.3f", scenario["id"], perf_counter() - started
            )
            with stat_lock:
                stats["computed_runs"] += 1
        else:
            with stat_lock:
                stats["cache_hits"] += 1
        with store.connect(write=True) as conn:
            store.save_topology(conn, version, data, scenario["base_version"])
            return store.save_run(conn, scenario["id"], input_hash, result)

    @app.get("/api/config")
    def config_view():
        return {
            "start_month": config["start_month"],
            "default_horizon_months": config["default_horizon_months"],
            "default_failure_sets": config["default_failure_sets"],
            "growth_cases": [
                {
                    "id": key,
                    "label": item["label"],
                    "description": item.get("description", ""),
                    **(
                        {"forecast_percentile": item["forecast_percentile"]}
                        if "forecast_percentile" in item
                        else {}
                    ),
                }
                for key, item in config["growth_cases"].items()
            ],
            "failure_sets": [
                {"id": item["name"], "label": item["label"]} for item in config["failure_sets"]
            ],
            "services": list(config["services"]),
            "background_jobs": True,
            "service_growth": config["services"],
            "policy": config["policy"],
        }

    @app.get("/api/topologies/{version}")
    def topology_version(version: Id):
        if version in {"scale-50", "scale-250", "scale-1000"}:
            from gen.demo import generate_backbone

            count = int(version.split("-")[1])
            return topology_view(version, topology_data(generate_backbone(count)))
        with store.connect() as conn:
            return topology_view(version, get_version(conn, version))

    @app.get("/api/scenarios")
    def scenario_list():
        with store.connect() as conn:
            return store.list_scenarios(conn)

    @app.post("/api/scenarios", status_code=201)
    def create_scenario(scenario: CreateScenario):
        version = baseline_version if scenario.base_version == "baseline" else scenario.base_version
        with store.connect(write=True) as conn:
            get_version(conn, version)
            return store.create_scenario(conn, scenario.name, version)

    @app.get("/api/scenarios/{scenario_id}")
    def scenario_detail(scenario_id: Id):
        with store.connect() as conn:
            return get_scenario(conn, scenario_id)

    @app.get("/api/scenarios/{scenario_id}/topology")
    def scenario_topology(scenario_id: Id):
        _, topology = materialize(scenario_id)
        data = topology_data(topology)
        return topology_view(version_id(data), data)

    @app.patch("/api/scenarios/{scenario_id}/edits")
    def patch_scenario(scenario_id: Id, patch: ScenarioEdits):
        if scenario_id == "baseline":
            raise HTTPException(409, "Create a scenario branch before editing this topology.")
        with store.connect(write=True) as conn:
            # Lock before merging so two editors' disjoint changes survive. Validation,
            # the replacement edits and the audit entry share the same transaction.
            scenario = get_scenario(conn, scenario_id, for_update=True)
            base = get_version(conn, scenario["base_version"])
            edits = merge_edits(scenario["edits"], patch)
            try:
                edited_topology(base, edits)
            except ValueError as error:
                raise HTTPException(422, str(error)) from error
            store.save_edits(conn, scenario_id, edits, patch.model_dump(exclude_none=True))
            return {**scenario, "edits": edits}

    @app.get("/api/scenarios/{scenario_id}/audit")
    def scenario_audit(scenario_id: Id):
        with store.connect() as conn:
            get_scenario(conn, scenario_id)
            return store.read_audit(conn, scenario_id)

    @app.post("/api/scenarios/{scenario_id}/promote", status_code=201)
    def promote_scenario(scenario_id: Id):
        scenario, topology = materialize(scenario_id)
        data = topology_data(topology)
        version = version_id(data)
        with store.connect(write=True) as conn:
            store.save_topology(conn, version, data, scenario["base_version"])
            store.audit(conn, scenario_id, "promoted", {"topology_version": version})
        return topology_view(version, data)

    @app.post("/api/scenarios/{scenario_id}/runs")
    def start_run(scenario_id: Id, options: RunInput):
        scenario, topology = materialize(scenario_id)
        return public_run(persist_run(scenario, topology, run_inputs(options, config)))

    @app.post("/api/scenarios/{scenario_id}/jobs", status_code=202)
    def queue_run(scenario_id: Id, options: RunInput):
        scenario, topology = materialize(scenario_id)
        return jobs.enqueue(store, scenario, topology, demands, config, run_inputs(options, config))

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: Id):
        job = jobs.get_job(store, job_id)
        if job is None:
            raise HTTPException(404, f"Job {job_id!r} does not exist.")
        return job

    @app.get("/api/baseline/run", deprecated=True)
    def baseline_run(
        growth_case: Id = "expected",
        failure_sets: Annotated[list[str] | None, Query()] = None,
        horizon_months: Annotated[int | None, Query(ge=1, le=60)] = None,
        start_month: Month | None = None,
        service_growth: Annotated[
            str | None, Query(description="JSON object mapping service IDs to annual growth rates.")
        ] = None,
    ):
        # Legacy query clients encode normal-only as “none” and growth overrides as JSON.
        try:
            options = RunInput(
                growth_case=growth_case,
                failure_sets=[] if failure_sets == ["none"] else failure_sets,
                horizon_months=horizon_months,
                start_month=start_month,
                service_growth={} if service_growth is None else json.loads(service_growth),
            )
        except (json.JSONDecodeError, ValidationError) as error:
            raise HTTPException(422, str(error)) from error
        return start_run("baseline", options)

    @app.get("/api/runs/{run_id}")
    def run_detail(run_id: Id):
        with store.connect() as conn:
            return public_run(get_run(conn, run_id))

    @app.get("/api/runs/{run_id}/memo")
    def run_memo(run_id: Id):
        with store.connect() as conn:
            return planning_memo(get_run(conn, run_id))

    @app.get("/api/runs/{run_id}/topology")
    def run_topology(run_id: Id):
        with store.connect() as conn:
            version = get_run(conn, run_id)["provenance"]["topology_version"]
            return topology_view(version, get_version(conn, version))

    @app.get("/api/runs/{run_id}/links")
    def run_links(run_id: Id):
        with store.connect() as conn:
            return get_run(conn, run_id)["links"]

    @app.get("/api/runs/{run_id}/pairs")
    def run_pairs(run_id: Id):
        with store.connect() as conn:
            return get_run(conn, run_id)["pairs"]

    @app.get("/api/runs/{run_id}/failures/{failure_id}")
    def run_failure(
        run_id: Id,
        failure_id: Id,
        month_offset: Annotated[int | None, Query(ge=0)] = None,
        episode_id: Id | None = None,
    ):
        with store.connect() as conn:
            run = get_run(conn, run_id)
            version = run["provenance"]["topology_version"]
            topology = topology_from_data(get_version(conn, version))
            saved_inputs = jobs.archived_inputs(conn, run["scenario_id"], run["provenance"]["input_hash"])
        offset = run["horizon_months"] - 1 if month_offset is None else month_offset
        if episode_id is not None:
            episode = next((item for item in run.get("episodes", ()) if item["id"] == episode_id), None)
            if episode is None:
                raise HTTPException(404, f"Episode {episode_id!r} was not part of this run.")
            first = months_between(run["start_month"], episode["start_at"][:7])
            last = months_between(run["start_month"], episode["end_at"][:7])
            offset = first if month_offset is None else month_offset
            if not first <= offset <= last:
                raise HTTPException(404, "The selected month falls outside the saved episode.")
        elif offset >= run["horizon_months"]:
            raise HTTPException(422, "Choose a month inside the saved planning horizon.")
        recovered = replay_inputs(run, topology, saved_inputs)
        if recovered is None:
            raise HTTPException(409, "This run was produced with an earlier planner or data snapshot.")
        run_demands, run_config = recovered
        snapshot = failure_snapshot(
            topology, run_demands, run_config, run["inputs"], failure_id, offset, episode_id=episode_id
        )
        if snapshot is None:
            raise HTTPException(404, f"Failure {failure_id!r} was not part of this run.")
        return snapshot

    @app.get("/api/runs/{run_id}/diff")
    def run_diff(run_id: Id, against: Id):
        with store.connect() as conn:
            return compare_runs(get_run(conn, run_id), get_run(conn, against))

    @app.post("/api/requests/parse", response_model=ParsedRequest)
    def preview_request(request: ParseRequest):
        _, topology = materialize(request.scenario_id)
        return parse_demand_request(request, topology, config)

    @app.post("/api/requests")
    def submit_request(request: DemandRequest):
        scenario, topology = materialize(request.scenario_id)
        if request.service not in config["services"]:
            raise HTTPException(422, f"Unknown service {request.service!r}.")
        site_ids = {site.id for site in topology.sites}
        if request.source not in site_ids or request.target not in site_ids:
            raise HTTPException(422, "Choose source and destination sites in the selected topology.")
        options = RunInput(
            growth_case=request.growth_case,
            failure_sets=request.failure_sets,
            horizon_months=request.horizon_months,
            start_month=request.run_start_month,
            service_growth=request.service_growth,
        )
        inputs = run_inputs(options, config)
        offset = months_between(inputs["start_month"], request.start_month)
        if not 0 <= offset < inputs["horizon_months"]:
            raise HTTPException(422, "The demand must start within the selected planning horizon.")
        requested = {
            **inputs,
            "additional_demand": request.model_dump(
                include={"source", "target", "service", "extra_gbps", "start_month"}
            ),
        }
        # Both runs use the same materialized topology. The extra demand is the only
        # changed input, so the response can attribute incremental risk to this request.
        baseline = persist_run(scenario, topology, inputs)
        current = persist_run(scenario, topology, requested)
        return {
            **evaluate_request(current, baseline),
            "run": public_run(current),
            "baseline_run_id": baseline["id"],
        }

    @app.get("/api/forecasts")
    def forecasts(
        service: Id = "media-streaming",
        horizon_weeks: Annotated[int, Query(ge=1, le=26)] = 12,
        source: Id | None = None,
        target: Id | None = None,
        advanced: bool = False,
    ):
        if service not in config["services"]:
            raise HTTPException(422, f"Unknown service {service!r}.")
        if (source is None) != (target is None):
            raise HTTPException(422, "Provide both forecast endpoints to filter a site pair.")
        selected = [
            demand.gbps
            for demand in demands
            if demand.service == service
            and (source is None or (demand.source, demand.target) == (source, target))
        ]
        if not selected:
            raise HTTPException(404, "No demo demand observations exist for that service and site pair.")
        pair = {"source": source, "target": target} if source is not None else None
        series_key = f"{source}:{target}" if pair is not None else ""
        return {**forecast_data(service, horizon_weeks, sum(selected), advanced, series_key), "pair": pair}

    @app.get("/api/forecasts/long-horizon")
    def long_horizon_forecasts(
        service: Id = "media-streaming",
        region: Id = "APAC",
        horizon_months: Annotated[int, Query(ge=1, le=60)] = 60,
        start_month: Month | None = None,
    ):
        region = region.upper()
        if service not in config["services"] or region not in {"US", "EU", "APAC"}:
            raise HTTPException(422, "Choose a supported service and one of the US, EU or APAC regions.")
        forecast_start = date.fromisoformat(start_month + "-01") if start_month else None
        if forecast_start is not None and forecast_start <= ARCHIVE_END:
            raise HTTPException(
                422, f"Select a forecast month after the archive ending {ARCHIVE_END:%Y-%m}."
            )
        return demo_long_forecast(
            service,
            region,
            regional_totals.get((service, region), 0.0),
            config["services"][service],
            horizon_months,
            forecast_start=forecast_start,
        )

    @app.get("/api/telemetry/series")
    def telemetry(
        rows: Annotated[
            int, Query(ge=1, le=1000, description="Maximum inventory directions to return.")
        ] = 100,
        periods: Annotated[int, Query(ge=8, le=288)] = 48,
    ):
        return telemetry_data(rows, periods)

    @app.get("/api/alerts")
    def alerts():
        return telemetry_data(100, 48)["alerts"]

    @app.get("/api/alerts/memo")
    def alert_memo():
        return incident_memo(telemetry_data(100, 48))

    @app.get("/api/calibration")
    def calibration():
        return calibration_data()

    @app.get("/api/benchmarks")
    def benchmarks():
        path = Path(__file__).resolve().parents[1] / "bench" / "results.json"
        if not path.is_file():
            raise HTTPException(404, "A benchmark report has not been added to this build.")
        report = json.loads(path.read_text(encoding="utf-8"))
        dense = path.with_name("dense-250.json")
        report["dense_demand"] = json.loads(dense.read_text(encoding="utf-8"))
        return report

    @app.get("/api/health")
    def health():
        with store.connect() as conn:
            saved_baseline = get_scenario(conn, "baseline")
        return {
            "status": "ok",
            "database": store.backend,
            "engine_version": ENGINE_VERSION,
            "baseline_topology_version": saved_baseline["base_version"],
        }

    @app.get("/metrics", response_class=PlainTextResponse)
    def metrics():
        with stat_lock:
            snapshot = stats.copy()
        lines = {
            "backbone_http_requests_total": snapshot["requests"],
            "backbone_http_errors_total": snapshot["errors"],
            "backbone_http_request_duration_seconds_sum": snapshot["request_seconds"],
            "backbone_http_request_duration_seconds_count": snapshot["requests"],
            "backbone_computed_runs_total": snapshot["computed_runs"],
            "backbone_cached_runs_total": snapshot["cache_hits"],
        }
        queue_counts, oldest_seconds = jobs.queue_stats(store)
        lines.update(
            {f'backbone_planning_jobs{{state="{state}"}}': count for state, count in queue_counts.items()}
        )
        lines["backbone_oldest_queued_job_age_seconds"] = oldest_seconds
        return PlainTextResponse(
            "".join(f"{name} {value}\n" for name, value in lines.items()),
            media_type="text/plain; version=0.0.4",
        )

    if (web_root / "index.html").is_file():
        resolved_root = web_root.resolve()
        if (resolved_root / "assets").is_dir():
            app.mount("/assets", StaticFiles(directory=resolved_root / "assets"), name="assets")

        @app.get("/{asset_path:path}", include_in_schema=False)
        def spa(asset_path: str):
            if asset_path == "api" or asset_path.startswith("api/"):
                raise HTTPException(404)
            asset = (resolved_root / asset_path).resolve()
            if not asset.is_relative_to(resolved_root):
                raise HTTPException(404)
            if asset.is_file():
                return FileResponse(asset)
            if Path(asset_path).suffix:
                raise HTTPException(404)
            return FileResponse(resolved_root / "index.html")

    return app


app = create_app()
