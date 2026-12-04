"""Framework-independent contracts. Units are part of the field names."""
from dataclasses import dataclass
from datetime import date
from math import isfinite
import re
from typing import Literal

DEPOT = "TRANSFER"
MAX_TRIPS_PER_TRUCK = 128
MASS_TOL = 1e-8  # kg, absolute
DISTANCE_TOL = 1e-9  # km, absolute
MAX_SEED = 2**32 - 1
ALLOWED_AREAS = frozenset(f"A{i}" for i in range(1, 9))
DayType = Literal["Weekday", "Weekend"]
DemandMode = Literal["ann", "reference", "fixture"]
SourceKind = Literal["workbook", "ann", "gis", "fixture"]
RunState = Literal["completed", "partial", "unserved", "invalid"]


class WasteFlowError(ValueError):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code = code
        self.status = status


def number(value: object, label: str, *, positive: bool = False) -> float:
    try:
        result = float(value) if not isinstance(value, bool) else float("nan")
    except (ValueError, TypeError, OverflowError) as exc:
        raise WasteFlowError("invalid_number", f"{label} must be numeric.") from exc
    if not isfinite(result) or result < 0 or result > 1e12 or (positive and result == 0):
        bound = "positive" if positive else "nonnegative"
        raise WasteFlowError("invalid_number", f"{label} must be finite, {bound}, and at most 1e12.")
    return result


def _measurement(value: float, label: str, *, positive: bool = False) -> None:
    if type(value) not in (int, float):
        raise WasteFlowError("invalid_number", f"{label} must be a number.")
    number(value, label, positive=positive)


def require_area(area_id: str) -> None:
    if area_id not in ALLOWED_AREAS:
        raise WasteFlowError("unknown_area", f"Unknown area ID {area_id!r}.")


def unique(values, label: str) -> None:
    items = tuple(values)
    if len(items) != len(set(items)):
        raise WasteFlowError("duplicate_id", f"Duplicate {label}.")


@dataclass(frozen=True, slots=True)
class Provenance:
    kind: SourceKind
    source: str
    detail: str = ""
    sha256: str | None = None

    def __post_init__(self):
        if not self.source.strip():
            raise WasteFlowError("missing_provenance", "A nonempty data source is required.")


@dataclass(frozen=True, slots=True)
class SourceIssue:
    code: str
    message: str


@dataclass(frozen=True, slots=True)
class Area:
    area_id: str
    name: str
    population: int
    area_km2: float
    reference_kg_per_day: float
    data_status: str
    source_reference: str

    def __post_init__(self):
        require_area(self.area_id)
        if type(self.population) is not int or not 0 < self.population <= 10**12:
            raise WasteFlowError("invalid_population", f"Invalid population for {self.area_id}.")
        if not all(value.strip() for value in (self.name, self.data_status, self.source_reference)):
            raise WasteFlowError("missing_area_metadata", f"Missing metadata for {self.area_id}.")
        _measurement(self.area_km2, "area_km2", positive=True)
        _measurement(self.reference_kg_per_day, "reference_kg_per_day")


@dataclass(frozen=True, slots=True)
class Truck:
    truck_id: str
    capacity_kg: float
    cost_per_km_egp: float | None
    max_range_km: float
    active: bool
    status: str

    def __post_init__(self):
        if not re.fullmatch(r"T[1-9][0-9]{0,5}(?:_[1-9][0-9]?)?", self.truck_id):
            raise WasteFlowError("invalid_truck_id", f"Invalid truck ID {self.truck_id!r}.")
        _measurement(self.capacity_kg, "capacity_kg", positive=True)
        if self.capacity_kg < 1e-6:
            raise WasteFlowError("invalid_capacity", "Truck capacity must be at least 0.000001 kg.")
        _measurement(self.max_range_km, "daily max_range_km")
        if self.cost_per_km_egp is not None:
            _measurement(self.cost_per_km_egp, "cost_per_km_egp")
        if type(self.active) is not bool or not self.status.strip():
            raise WasteFlowError("invalid_truck_status", f"Invalid status for {self.truck_id}.")


@dataclass(frozen=True, slots=True)
class HistoricalDemand:
    record_id: str
    area_id: str
    date: date
    day_type: DayType
    season: str
    waste_kg: float
    data_status: str

    def __post_init__(self):
        require_area(self.area_id)
        if self.day_type not in ("Weekday", "Weekend"):
            raise WasteFlowError("invalid_day_type", f"Invalid day type for {self.record_id}.")
        _measurement(self.waste_kg, "historical demand")


@dataclass(frozen=True, slots=True)
class Dataset:
    areas: tuple[Area, ...]
    fleet: tuple[Truck, ...]
    historical: tuple[HistoricalDemand, ...]
    provenance: Provenance
    issues: tuple[SourceIssue, ...] = ()

    def __post_init__(self):
        if not self.areas or len(self.fleet) > 32:
            raise WasteFlowError("invalid_dataset", "Require at least one area and at most 32 trucks.")
        unique((a.area_id for a in self.areas), "area IDs")
        unique((t.truck_id for t in self.fleet), "truck IDs")
        unique((r.record_id for r in self.historical), "historical record IDs")
        unique(((r.area_id, r.date) for r in self.historical), "historical area/date pairs")
        area_ids = {a.area_id for a in self.areas}
        if any(r.area_id not in area_ids for r in self.historical):
            raise WasteFlowError("unknown_area", "Historical areas must be in the dataset.")


@dataclass(frozen=True, slots=True)
class AreaDemand:
    area_id: str
    waste_kg: float

    def __post_init__(self):
        require_area(self.area_id)
        _measurement(self.waste_kg, f"{self.area_id} demand in kg/day")


@dataclass(frozen=True, slots=True)
class PlanningDemand:
    mode: DemandMode
    values: tuple[AreaDemand, ...]
    provenance: Provenance
    day_type: DayType | None = None
    reference_date: date | None = None

    def __post_init__(self):
        expected_source = {"ann": "ann", "reference": "workbook", "fixture": "fixture"}
        if expected_source.get(self.mode) != self.provenance.kind or not self.values:
            raise WasteFlowError("invalid_demand", "Demand mode and source must match and contain areas.")
        if self.day_type not in (None, "Weekday", "Weekend"):
            raise WasteFlowError("invalid_day_type", "Choose Weekday or Weekend.")
        unique((item.area_id for item in self.values), "demand area IDs")

    def by_area(self) -> dict[str, float]:
        return {item.area_id: item.waste_kg for item in self.values}


@dataclass(frozen=True, slots=True)
class DirectedMatrix:
    nodes: tuple[str, ...]
    rows: tuple[tuple[float, ...], ...]
    provenance: Provenance
    depot_id: str = DEPOT
    distance_unit: Literal["km"] = "km"
    orientation: Literal["origin_rows_destination_columns"] = "origin_rows_destination_columns"

    def __post_init__(self):
        if self.distance_unit != "km" or self.orientation != "origin_rows_destination_columns":
            raise WasteFlowError("invalid_matrix_metadata", "Require km and origin rows/destination columns.")
        unique(self.nodes, "matrix nodes")
        if self.depot_id != DEPOT or DEPOT not in self.nodes or len(self.nodes) < 2:
            raise WasteFlowError("invalid_depot", "Matrix requires TRANSFER and at least one area.")
        if self.provenance.kind not in ("gis", "fixture"):
            raise WasteFlowError("invalid_matrix_source", "Road distances require GIS or fixture provenance.")
        for node in self.nodes:
            if node != DEPOT:
                require_area(node)
        if len(self.rows) != len(self.nodes) or any(len(row) != len(self.nodes) for row in self.rows):
            raise WasteFlowError("invalid_matrix_shape", "Matrix dimensions must match its node IDs.")
        for i, row in enumerate(self.rows):
            for j, value in enumerate(row):
                _measurement(value, f"{self.nodes[i]} → {self.nodes[j]}")
                if i == j and value != 0:
                    raise WasteFlowError("invalid_matrix_diagonal", "Matrix diagonal must be zero.")

    def distance(self, origin: str, destination: str) -> float:
        return self.rows[self.nodes.index(origin)][self.nodes.index(destination)]


@dataclass(frozen=True, slots=True)
class GISPoint:
    node_id: str
    longitude: float
    latitude: float

    def __post_init__(self):
        _position(self.longitude, self.latitude)


@dataclass(frozen=True, slots=True)
class RoadGeometry:
    origin: str
    destination: str
    coordinates: tuple[tuple[float, float], ...]

    def __post_init__(self):
        if self.origin == self.destination or len(self.coordinates) < 2:
            raise WasteFlowError("invalid_geometry", "A directed leg needs distinct nodes and at least two positions.")
        for coordinate in self.coordinates:
            _position(*coordinate)


def _position(lon: float, lat: float) -> None:
    if (type(lon) not in (int, float) or type(lat) not in (int, float)
            or not -180 <= lon <= 180 or not -90 <= lat <= 90):
        raise WasteFlowError("invalid_coordinates", "Expected finite WGS84 longitude and latitude.")


@dataclass(frozen=True, slots=True)
class GISData:
    matrix: DirectedMatrix
    points: tuple[GISPoint, ...] = ()
    roads: tuple[RoadGeometry, ...] = ()
    points_provenance: Provenance | None = None
    roads_provenance: Provenance | None = None

    def __post_init__(self):
        nodes = set(self.matrix.nodes)
        points = {p.node_id: (p.longitude, p.latitude) for p in self.points}
        if self.points and (len(points) != len(self.points) or points.keys() != nodes):
            raise WasteFlowError("invalid_gis_points", "Representative points must cover each matrix node once.")
        unique(((r.origin, r.destination) for r in self.roads), "road geometry pairs")
        for road in self.roads:
            for endpoint, node in ((road.coordinates[0], road.origin), (road.coordinates[-1], road.destination)):
                if node not in points or any(abs(a - b) > 0.0001 for a, b in zip(endpoint, points[node], strict=True)):
                    raise WasteFlowError("invalid_geometry_direction", f"Geometry endpoint differs from point {node}.")


@dataclass(frozen=True, slots=True)
class TruckAssignment:
    truck_id: str
    area_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class GATruckEstimate:
    truck_id: str
    assigned_demand_kg: float
    estimated_trips: int
    estimated_distance_km: float
    estimated_cost_egp: float | None


@dataclass(frozen=True, slots=True)
class AssignmentResult:
    assignments: tuple[TruckAssignment, ...]
    ga_estimates: dict[str, float | int | bool] | None
    convergence_history: tuple[float, ...] = ()
    ga_objective: Literal["egp", "distance_surrogate"] | None = None
    truck_estimates: tuple[GATruckEstimate, ...] = ()


@dataclass(frozen=True, slots=True)
class Leg:
    origin: str
    destination: str
    distance_km: float


@dataclass(frozen=True, slots=True)
class CollectionEvent:
    area_id: str
    pickup_kg: float
    load_after_kg: float


@dataclass(frozen=True, slots=True)
class ACOTrace:
    seed: int
    iterations_run: int
    stopped_early: bool
    parameters: dict[str, int | float]
    best_distance_by_iteration_km: tuple[float, ...] = ()


@dataclass(frozen=True, slots=True)
class Trip:
    truck_id: str
    index: int
    departure_depot: str
    return_depot: str
    starting_load_kg: float
    stops: tuple[CollectionEvent, ...]
    legs: tuple[Leg, ...]
    unloaded_kg: float
    distance_km: float
    aco: ACOTrace | None


@dataclass(frozen=True, slots=True)
class PlanIssue:
    code: str
    message: str
    truck_id: str | None = None
    trip_index: int | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    assignments: tuple[TruckAssignment, ...]
    trips: tuple[Trip, ...]
    uncollected: tuple[AreaDemand, ...]
    reasons: tuple[PlanIssue, ...] = ()


@dataclass(frozen=True, slots=True)
class TruckMetrics:
    truck_id: str
    planned_collected_kg: float
    distance_km: float
    estimated_cost_egp: float | None
    capacity_utilization_pct: float | None
    trip_count: int
    capacity_violations: int
    range_violation_km: float


@dataclass(frozen=True, slots=True)
class ValidationReport:
    valid: bool
    feasible: bool
    issues: tuple[PlanIssue, ...]
    planning_demand_kg: float
    predicted_demand_kg: float | None
    planned_collected_kg: float
    uncollected_kg: float
    coverage_pct: float
    distance_km: float
    estimated_cost_egp: float | None
    capacity_utilization_pct: float | None
    trip_count: int
    capacity_violations: int
    range_violations: int
    trucks: tuple[TruckMetrics, ...]


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    state: RunState
    seed: int
    demand: PlanningDemand
    fleet_provenance: Provenance
    matrix_provenance: Provenance
    assignment: AssignmentResult
    plan: Plan
    validation: ValidationReport
    runtime_seconds: float
    source_issues: tuple[SourceIssue, ...] = ()
