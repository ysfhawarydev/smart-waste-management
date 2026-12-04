"""Versioned FastAPI transport for the local WasteFlow engine."""
from collections import OrderedDict
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .analytics_api import analytics_router
from .api_schemas import ErrorDetail, ErrorField, ErrorResponse, PredictionRequest, RunRequest, RunResponse
from .models import AssignmentResult, HistoricalDemand, PlanningDemand, Trip, ValidationReport, WasteFlowError
from .service import (
    DatasetMetadata, FleetMetadata, Health, RunGeometry, RunOptions, ScenarioRun, WasteFlowService, run_geometry,
)
from .validation import validate_plan

MAX_STORED_RUNS = 16
PREFIX = "/api/v1"
MetadataMode = Literal["reference", "fixture"]


def create_app(service: WasteFlowService | None = None) -> FastAPI:
    service = service if service is not None else WasteFlowService.from_env()
    app = FastAPI(title="WasteFlow", version="1.0.0", responses={
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    })
    stored: OrderedDict[UUID, ScenarioRun] = OrderedDict()
    store_lock = Lock()
    run_lock = Lock()

    @app.exception_handler(WasteFlowError)
    async def domain_error(_: Request, exc: WasteFlowError):
        return _error(exc.status, exc.code, str(exc))

    @app.exception_handler(RequestValidationError)
    async def field_error(_: Request, exc: RequestValidationError):
        fields = [ErrorField(location=list(err["loc"]), message=err["msg"]) for err in exc.errors()]
        return _error(422, "invalid_request", "Request validation failed.", fields)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        return _error(exc.status_code, "http_error", str(exc.detail), headers=exc.headers)

    def get_run(run_id: UUID) -> ScenarioRun:
        with store_lock:
            run = stored.get(run_id)
        if run is None:
            raise WasteFlowError("run_not_found", "Run is unknown or no longer retained.", 404)
        return run

    def store_run(run: ScenarioRun) -> UUID:
        run_id = uuid4()
        with store_lock:
            stored[run_id] = run
            if len(stored) > MAX_STORED_RUNS:
                stored.popitem(last=False)
        return run_id

    @app.get(PREFIX + "/health")
    def health() -> Health:
        return service.health()

    @app.get(PREFIX + "/dataset")
    def dataset(mode: MetadataMode = "reference") -> DatasetMetadata:
        return service.metadata(mode)

    @app.get(PREFIX + "/dataset/history")
    def history(area_id: str) -> tuple[HistoricalDemand, ...]:
        data = service.dataset
        if not any(area.area_id == area_id for area in data.areas):
            raise WasteFlowError("unknown_area", "Choose an area from the workbook.", 404)
        return tuple(sorted((row for row in data.historical if row.area_id == area_id), key=lambda row: row.date))

    @app.get(PREFIX + "/fleet")
    def fleet(mode: MetadataMode = "reference") -> FleetMetadata:
        return service.fleet(mode)

    @app.post(PREFIX + "/predictions")
    def predictions(request: PredictionRequest) -> PlanningDemand:
        return service.predict(request.day_type)

    @app.post(PREFIX + "/runs", status_code=201)
    def start_run(request: RunRequest) -> RunResponse:
        options = RunOptions(request.mode, request.seed, request.day_type, request.reference_date)
        if not run_lock.acquire(blocking=False):
            raise WasteFlowError("run_in_progress", "Wait for the active local run to finish.", 409)
        try:
            run = service.run(options)
            run_id = store_run(run)
        finally:
            run_lock.release()
        return RunResponse(run_id, run.result)

    @app.get(PREFIX + "/runs/{run_id}")
    def result(run_id: UUID) -> RunResponse:
        return RunResponse(run_id, get_run(run_id).result)

    @app.get(PREFIX + "/runs/{run_id}/assignments")
    def assignments(run_id: UUID) -> AssignmentResult:
        return get_run(run_id).result.assignment

    @app.get(PREFIX + "/runs/{run_id}/trips")
    def trips(run_id: UUID) -> tuple[Trip, ...]:
        return get_run(run_id).result.plan.trips

    @app.get(PREFIX + "/runs/{run_id}/trips/{truck_id}/{trip_index}")
    def trip(run_id: UUID, truck_id: str, trip_index: int) -> Trip:
        for item in get_run(run_id).result.plan.trips:
            if item.truck_id == truck_id and item.index == trip_index:
                return item
        raise WasteFlowError("trip_not_found", "No matching truck trip in this run.", 404)

    @app.get(PREFIX + "/runs/{run_id}/geometry")
    def geometry(run_id: UUID) -> RunGeometry:
        return run_geometry(get_run(run_id))

    @app.post(PREFIX + "/runs/{run_id}/validate")
    def validate(run_id: UUID) -> ValidationReport:
        run = get_run(run_id)
        return validate_plan(run.result.plan, run.result.demand, run.fleet, run.gis.matrix)

    app.include_router(analytics_router(service, get_run, store_run, run_lock, store_lock))
    return app


def _error(status: int, code: str, message: str, fields=(), headers=None) -> JSONResponse:
    response = ErrorResponse(error=ErrorDetail(code=code, message=message, fields=list(fields)))
    return JSONResponse(status_code=status, content=response.model_dump(mode="json"), headers=headers)
