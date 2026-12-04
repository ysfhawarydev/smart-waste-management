"""Shared application operations for the CLI and API."""
from dataclasses import dataclass, replace
from datetime import date
from functools import cached_property
import os
from pathlib import Path
from time import perf_counter
from typing import Literal

from .adapters import ARTIFACT_DIR, AnnAdapter
from .engine import optimize
from .fixture import directed_fixture
from .loaders import GIS_MANIFEST, WORKBOOK, load_dataset, load_gis
from .models import (
    MAX_SEED, Area, AreaDemand, Dataset, DayType, DemandMode, GISData, GISPoint, Leg, OptimizationResult,
    PlanningDemand, Provenance, SourceIssue, Truck, WasteFlowError,
)


@dataclass(frozen=True, slots=True)
class RunOptions:
    mode: DemandMode = "ann"
    seed: int = 42
    day_type: DayType | None = None
    reference_date: date | None = None

    def __post_init__(self):
        if self.mode not in ("ann", "reference", "fixture"):
            raise WasteFlowError("invalid_mode", "Choose ann, reference or fixture mode.")
        if type(self.seed) is not int or not 0 <= self.seed <= MAX_SEED:
            raise WasteFlowError("invalid_seed", f"Seed must be an integer between 0 and {MAX_SEED}.")
        if self.day_type not in (None, "Weekday", "Weekend"):
            raise WasteFlowError("invalid_day_type", "Choose Weekday or Weekend.")
        if self.mode == "ann" and self.day_type is None:
            raise WasteFlowError("day_type_required", "ANN mode requires a day type.")
        if self.mode != "ann" and self.day_type is not None:
            raise WasteFlowError("unexpected_day_type", "Day type is only accepted in ANN mode.")
        if self.mode != "reference" and self.reference_date is not None:
            raise WasteFlowError("unexpected_reference_date", "A reference date requires reference mode.")


@dataclass(frozen=True, slots=True)
class DataStatus:
    ready: bool
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class Health:
    state: Literal["ready", "degraded"]
    ann_run_ready: bool
    reference_run_ready: bool
    fixture_run_ready: bool
    dataset: DataStatus
    ann: DataStatus
    gis: DataStatus
    geometry: DataStatus
    ann_model_loaded: bool


@dataclass(frozen=True, slots=True)
class DatasetMetadata:
    provenance: Provenance
    areas: tuple[Area, ...]
    historical_records: int
    first_date: date | None
    last_date: date | None
    historical_data_statuses: tuple[str, ...]
    issues: tuple[SourceIssue, ...]


@dataclass(frozen=True, slots=True)
class FleetMetadata:
    provenance: Provenance
    trucks: tuple[Truck, ...]


@dataclass(frozen=True, slots=True)
class ScenarioRun:
    result: OptimizationResult
    fleet: tuple[Truck, ...]
    gis: GISData


@dataclass(frozen=True, slots=True)
class GeometryLeg:
    leg: Leg
    coordinates: tuple[tuple[float, float], ...] | None


@dataclass(frozen=True, slots=True)
class TripGeometry:
    truck_id: str
    trip_index: int
    legs: tuple[GeometryLeg, ...]


@dataclass(frozen=True, slots=True)
class RunGeometry:
    state: Literal["available", "partial", "unavailable"]
    points: tuple[GISPoint, ...]
    points_provenance: Provenance | None
    roads_provenance: Provenance | None
    trips: tuple[TripGeometry, ...]


class WasteFlowService:
    def __init__(self, workbook: Path = WORKBOOK, gis_manifest: Path = GIS_MANIFEST,
                 artifact_dir: Path = ARTIFACT_DIR):
        self.workbook = Path(workbook).resolve()
        self.gis_manifest = Path(gis_manifest).resolve()
        self.ann = AnnAdapter(artifact_dir)

    @classmethod
    def from_env(cls):
        return cls(os.environ.get("WASTEFLOW_WORKBOOK", WORKBOOK),
                   os.environ.get("WASTEFLOW_GIS_MANIFEST", GIS_MANIFEST),
                   os.environ.get("WASTEFLOW_ANN_DIR", ARTIFACT_DIR))

    @cached_property
    def dataset(self) -> Dataset:
        return load_dataset(self.workbook)

    @cached_property
    def gis(self) -> GISData:
        return load_gis(self.gis_manifest, {a.area_id for a in self.dataset.areas})

    def health(self) -> Health:
        def check(operation, message):
            try:
                operation()
            except WasteFlowError as exc:
                return DataStatus(False, exc.code, str(exc))
            return DataStatus(True, "ready", message)

        data = check(lambda: self.dataset, "Workbook contracts validated.")
        ann = check(self.ann.preflight, "Audited ANN artifacts and NumPy inference runtime passed preflight.")
        gis = check(lambda: self.gis, "Directed matrix validated.")
        geometry = DataStatus(False, "gis_geometry_unavailable", "No directed geometry available.")
        if gis.ready and self.gis.roads:
            geometry = DataStatus(True, "gis_geometry_loaded", "Directed geometry loaded. Individual legs can be absent.")
        ready = data.ready and ann.ready and gis.ready
        return Health("ready" if ready else "degraded", ready, data.ready and gis.ready, True,
                      data, ann, gis, geometry, self.ann.loaded)

    def metadata(self, mode: Literal["reference", "fixture"] = "reference") -> DatasetMetadata:
        dataset = directed_fixture()[0] if mode == "fixture" else self.dataset
        dates = [item.date for item in dataset.historical]
        return DatasetMetadata(dataset.provenance, dataset.areas, len(dates),
                               min(dates, default=None), max(dates, default=None),
                               tuple(sorted({r.data_status for r in dataset.historical})), dataset.issues)

    def fleet(self, mode: Literal["reference", "fixture"] = "reference") -> FleetMetadata:
        dataset = directed_fixture()[0] if mode == "fixture" else self.dataset
        return FleetMetadata(dataset.provenance, dataset.fleet)

    def predict(self, day_type: DayType) -> PlanningDemand:
        return self.ann.predict(self.dataset.areas, day_type)

    def reference_demand(self, reference_date: date | None) -> PlanningDemand:
        data = self.dataset
        if reference_date is None:
            values = tuple(AreaDemand(a.area_id, a.reference_kg_per_day) for a in data.areas)
            source = replace(data.provenance, detail="Workbook area baseline estimates")
            return PlanningDemand("reference", values, source)
        history = tuple(r for r in data.historical if r.date == reference_date)
        if {r.area_id for r in history} != {a.area_id for a in data.areas}:
            raise WasteFlowError("reference_date_unavailable", "Reference date needs a record for every area.")
        types = {r.day_type for r in history}
        if len(types) != 1:
            raise WasteFlowError("inconsistent_reference_date", "Reference records disagree on day type.")
        values = tuple(AreaDemand(r.area_id, r.waste_kg) for r in sorted(history, key=lambda r: r.area_id))
        source = replace(data.provenance, detail="Workbook historical demand: " + ", ".join(sorted({r.data_status for r in history})))
        return PlanningDemand("reference", values, source, types.pop(), reference_date)

    def run(self, options: RunOptions) -> ScenarioRun:
        started = perf_counter()
        if options.mode == "fixture":
            dataset, demand, gis = directed_fixture()
        else:
            dataset, gis = self.dataset, self.gis
            demand = self.predict(options.day_type) if options.mode == "ann" else self.reference_demand(options.reference_date)
        result = optimize(dataset, demand, gis, options.seed)
        return ScenarioRun(replace(result, runtime_seconds=perf_counter() - started), dataset.fleet, gis)


def run_geometry(run: ScenarioRun) -> RunGeometry:
    roads = {(road.origin, road.destination): road.coordinates for road in run.gis.roads}
    trips = tuple(
        TripGeometry(trip.truck_id, trip.index, tuple(
            GeometryLeg(leg, roads.get((leg.origin, leg.destination))) for leg in trip.legs
        )) for trip in run.result.plan.trips
    )
    present = sum(item.coordinates is not None for trip in trips for item in trip.legs)
    leg_count = sum(len(trip.legs) for trip in trips)
    if not present:
        state = "unavailable"
    else:
        state = "available" if present == leg_count else "partial"
    return RunGeometry(state, run.gis.points, run.gis.points_provenance, run.gis.roads_provenance, trips)
