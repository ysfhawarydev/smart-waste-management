"""Bounded endpoints for scenarios and analytical outputs."""
from collections import OrderedDict
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StrictInt

from .analytics import (
    FuelEstimate, FuelFactors, RouteBenchmark, Scenario, benchmark, environmental_comparison, prepare, workbook_fixture,
)
from .ann_analysis import ann_explain, evaluate_ann, plan_explain
from .api_schemas import RunResponse
from .experiments import Experiment, ExperimentSpec, report_csv, report_html, report_json, run_experiment
from .fixture import directed_fixture
from .models import MAX_SEED, DayType, WasteFlowError
from .settings import ACOSettings

Seed = Annotated[int, Field(strict=True, ge=0, le=MAX_SEED)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ScenarioRequest(RequestModel):
    scenario: Scenario = Field(default_factory=Scenario)
    seed: Seed = 42


class ExperimentRequest(RequestModel):
    scenario: Scenario = Field(default_factory=Scenario)
    kind: Literal["baselines", "prediction", "robustness", "sensitivity"] = "baselines"
    seeds: tuple[Seed, ...] = Field(default=(42, 43, 44), min_length=1, max_length=12)
    parameter: str | None = Field(default=None, max_length=32)
    levels: tuple[StrictInt | float, ...] = Field(default=(), max_length=5)


class BenchmarkRequest(RequestModel):
    mode: Literal["fixture", "ann_fixture", "reference"] = "fixture"
    stops: tuple[str, ...] = Field(max_length=8)
    seed: Seed = 42
    aco: ACOSettings = Field(default_factory=ACOSettings)


class AnnExplainRequest(RequestModel):
    area_id: str = Field(min_length=2, max_length=2)
    day_type: DayType
    feature: Literal["population", "area_km2"]
    multipliers: tuple[float, ...] = Field(min_length=1, max_length=5)


class EnvironmentRequest(RequestModel):
    factors: FuelFactors
    baseline_run_id: UUID | None = None


class EnvironmentResponse(BaseModel):
    estimate: FuelEstimate
    baseline: FuelEstimate | None = None
    comparison: dict[str, float | None] | None = None


def analytics_router(service, get_run, store_run, run_lock, store_lock):
    router = APIRouter(prefix="/api/v1", tags=["Analytics"])
    experiments: OrderedDict[str, Experiment] = OrderedDict()

    def execute(operation, *args):
        if not run_lock.acquire(blocking=False):
            raise WasteFlowError("run_in_progress", "Wait for the active local run to finish.", 409)
        try:
            return operation(*args)
        finally:
            run_lock.release()

    def get_experiment(experiment_id):
        with store_lock:
            result = experiments.get(experiment_id)
        if result is None:
            raise WasteFlowError("experiment_not_found", "Experiment is unknown or no longer retained.", 404)
        return result

    @router.post("/scenarios", status_code=201)
    def create_scenario(request: ScenarioRequest) -> RunResponse:
        def plan():
            prepared = prepare(service, request.scenario)
            return prepared.run(request.scenario.algorithms, request.seed)

        run = execute(plan)
        return RunResponse(store_run(run), run.result)

    @router.post("/experiments", status_code=201)
    def create_experiment(request: ExperimentRequest) -> Experiment:
        spec = ExperimentSpec(request.scenario, request.kind, request.seeds, request.parameter, request.levels)
        result = execute(run_experiment, service, spec)
        with store_lock:
            saved = experiments.setdefault(result.experiment_id, result)
            experiments.move_to_end(result.experiment_id)
            if len(experiments) > 4:
                experiments.popitem(last=False)
        return saved

    @router.get("/experiments/{experiment_id}")
    def experiment(experiment_id: str) -> Experiment:
        return get_experiment(experiment_id)

    @router.get("/experiments/{experiment_id}/report/{format}")
    def download(experiment_id: str, format: Literal["json", "csv", "html"]):
        saved = get_experiment(experiment_id)
        writers = {"json": (report_json, "application/json"), "csv": (report_csv, "text/csv"),
                   "html": (report_html, "text/html")}
        writer, media_type = writers[format]
        return Response(writer(saved), media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="wasteflow-{saved.experiment_id}.{format}"'})

    @router.post("/benchmarks/exact")
    def exact(request: BenchmarkRequest) -> RouteBenchmark:
        if request.mode == "fixture":
            gis = directed_fixture()[2]
        elif request.mode == "ann_fixture":
            gis = workbook_fixture(tuple(a.area_id for a in service.dataset.areas))
        else:
            gis = service.gis
        return execute(benchmark, gis.matrix, request.stops, request.seed, request.aco)

    @router.post("/ann/explainability")
    def model_explanation(request: AnnExplainRequest):
        return execute(ann_explain, service, request.area_id, request.day_type, request.feature, request.multipliers)

    @router.get("/ann/evaluation")
    def ann_evaluation():
        return execute(evaluate_ann, service)

    @router.get("/runs/{run_id}/explainability")
    def explanation(run_id: UUID):
        return plan_explain(get_run(run_id))

    @router.post("/runs/{run_id}/environmental", response_model=EnvironmentResponse)
    def emissions(run_id: UUID, request: EnvironmentRequest):
        baseline = get_run(request.baseline_run_id) if request.baseline_run_id else None
        return environmental_comparison(get_run(run_id), baseline, request.factors)

    return router
