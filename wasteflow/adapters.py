"""Narrow interfaces around the team ANN, GA and ACO deliverables."""
from dataclasses import asdict
from functools import cache
from hashlib import sha256
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import sys
from threading import Lock

import pandas as pd

from .loaders import ROOT, file_hash
from .settings import ACOSettings, Algorithms
from .models import (
    ACOTrace, Area, AreaDemand, AssignmentResult, DayType, DirectedMatrix, GATruckEstimate, PlanningDemand,
    Provenance, Truck, TruckAssignment, WasteFlowError, number,
)

ARTIFACTS = {
    "ann_model.keras": "1cc96ffa7c8d00c4c1ccab2c2ab297bd2cd123473b3670ed10bff7d81fddf217",
    "preprocessor.pkl": "d19206001caada42fbbd7cb10aefec294c4a1352d90c5b9d94656e1b6eae5aaf",
    "y_scaler.pkl": "0bbfd3a20c7460407064ecaf126336323e8eee76bbbdf73a7f12185ee1607f2c",
    "ann_runtime.json": "8cb54bf2c67e51569e8ad1b66528af64ea0cc296feeb8d2a8ac089f85b87e5f8",
}
ARTIFACT_DIR = ROOT / "ANN" / "ANN_Deliverables"


class AnnAdapter:
    def __init__(self, directory: Path = ARTIFACT_DIR):
        self.directory = Path(directory).resolve()
        self._runtime = None
        self._lock = Lock()

    @property
    def loaded(self) -> bool:
        return self._runtime is not None

    def preflight(self) -> None:
        for name, expected in ARTIFACTS.items():
            path = self.directory / name
            if not path.is_file():
                raise WasteFlowError("ann_artifact_missing", f"Missing ANN artifact {name}.", 503)
            if file_hash(path) != expected:
                raise WasteFlowError("ann_artifact_untrusted", f"ANN artifact {name} differs from the audited baseline.", 503)
        try:
            version("numpy")
        except PackageNotFoundError as exc:
            raise WasteFlowError("ann_dependency_missing", "Missing ANN dependency: numpy.", 503) from exc
        try:
            runtime = json.loads((self.directory / "ann_runtime.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WasteFlowError("ann_artifact_invalid", "Unable to read the NumPy ANN runtime artifact.", 503) from exc
        if runtime.get("format") != "wasteflow-dense-ann-v1" or len(runtime.get("layers", ())) != 3:
            raise WasteFlowError("ann_artifact_invalid", "Unsupported NumPy ANN runtime artifact.", 503)

    def predict(self, areas: tuple[Area, ...], day_type: DayType) -> PlanningDemand:
        if day_type not in ("Weekday", "Weekend"):
            raise WasteFlowError("invalid_day_type", "Choose Weekday or Weekend.")
        with self._lock:
            if self._runtime is None:
                self.preflight()
                try:
                    np = import_module("numpy")
                    artifact = json.loads((self.directory / "ann_runtime.json").read_text(encoding="utf-8"))
                    self._runtime = np, artifact
                except Exception as exc:
                    raise WasteFlowError("ann_load_failed", f"Unable to load NumPy ANN runtime ({type(exc).__name__}).", 503) from exc

            np, artifact = self._runtime
            try:
                inputs = artifact["inputs"]
                if day_type not in inputs["day_types"]:
                    raise ValueError("Unknown day type")
                area_columns = {area_id: index for index, area_id in enumerate(inputs["area_ids"])}
                rows = np.zeros((len(areas), 12), dtype=np.float32)
                numeric = np.asarray([(area.population, area.area_km2) for area in areas], dtype=np.float64)
                means = np.asarray(inputs["numeric_mean"], dtype=np.float64)
                scales = np.asarray(inputs["numeric_scale"], dtype=np.float64)
                rows[:, :2] = ((numeric - means) / scales).astype(np.float32)
                day_column = 2 + inputs["day_types"].index(day_type)
                rows[:, day_column] = 1
                for index, area in enumerate(areas):
                    if area.area_id not in area_columns:
                        raise ValueError("Unknown area ID")
                    rows[index, 4 + area_columns[area.area_id]] = 1
                values = rows
                for layer in artifact["layers"]:
                    kernel = np.asarray(layer["kernel"], dtype=np.float32)
                    bias = np.asarray(layer["bias"], dtype=np.float32)
                    values = values @ kernel + bias
                    if layer["activation"] == "relu":
                        values = np.maximum(values, 0)
                    elif layer["activation"] != "linear":
                        raise ValueError("Unsupported ANN activation")
                if values.shape != (len(areas), 1):
                    raise ValueError("Unexpected prediction shape")
                predictions = values.astype(np.float64) * np.asarray(artifact["target_scale"], dtype=np.float64)
                predictions += np.asarray(artifact["target_mean"], dtype=np.float64)
                values = tuple(
                    AreaDemand(area.area_id, number(kg, f"{area.area_id} ANN prediction"))
                    for area, (kg,) in zip(areas, predictions, strict=True)
                )
            except Exception as exc:
                raise WasteFlowError("ann_prediction_failed", f"Invalid ANN prediction ({type(exc).__name__}).", 503) from exc

        fingerprint = sha256("".join(ARTIFACTS.values()).encode()).hexdigest()
        provenance = Provenance("ann", "Person 3 ANN artifacts", "Synthetic training targets", fingerprint)
        return PlanningDemand("ann", values, provenance, day_type)


def ga_matrix(matrix: DirectedMatrix) -> dict[str, dict[str, float]]:
    aliases = tuple("Transfer_Station" if node == matrix.depot_id else node for node in matrix.nodes)
    return {alias: dict(zip(aliases, row, strict=True)) for alias, row in zip(aliases, matrix.rows, strict=True)}


def assign(demand: dict[str, float], fleet: tuple[Truck, ...], matrix: DirectedMatrix, seed: int,
           settings: Algorithms = Algorithms()) -> AssignmentResult:
    from GA.ga_algorithm import assign_trucks, baseline_assign_trucks

    active = tuple(truck for truck in fleet if truck.active)
    positive = {area: demand[area] for area in sorted(demand) if demand[area] > 0}
    if not positive or not active:
        return AssignmentResult(tuple(TruckAssignment(t.truck_id, ()) for t in active), None)
    if not positive.keys() <= set(matrix.nodes) - {matrix.depot_id}:
        raise WasteFlowError("missing_matrix_nodes", "GA requires every assigned area in the directed matrix.")

    uses_egp = all(truck.cost_per_km_egp is not None for truck in active)
    trucks = [
        {"truck_id": t.truck_id, "capacity_kg": t.capacity_kg, "max_range_km": t.max_range_km,
         "cost_per_km_egp": t.cost_per_km_egp if uses_egp else 1.0}
        for t in active
    ]
    lookup = ga_matrix(matrix)
    if settings.assignment == "round_robin":
        baseline = baseline_assign_trucks(positive, trucks, distance_matrix=lookup)
        return AssignmentResult(tuple(TruckAssignment(key, tuple(areas))
                                      for key, areas in baseline["assignments"].items()), None)
    result = assign_trucks(positive, trucks, distance_matrix=lookup, seed=seed, **asdict(settings.ga))
    estimates = result["summary"].copy()
    if not uses_egp:
        estimates["distance_weighted_objective"] = estimates.pop("total_cost_egp")
    assignments = tuple(
        TruckAssignment(truck_id, tuple(areas)) for truck_id, areas in result["assignments"].items()
    )
    truck_estimates = tuple(
        GATruckEstimate(truck_id, details["total_waste_kg"], details["trips_required"],
                        details["estimated_distance_km"], details["estimated_cost_egp"] if uses_egp else None)
        for truck_id, details in result["truck_details"].items()
    )
    return AssignmentResult(assignments, estimates, tuple(result["convergence_history"]),
                            "egp" if uses_egp else "distance_surrogate", truck_estimates)


@cache
def _team_aco():
    source = ROOT / "ACO" / "src"
    if str(source) not in sys.path:
        sys.path.append(str(source))
    module = import_module("aco.aco_algorithm")
    if Path(module.__file__).resolve().parent != source / "aco":
        raise WasteFlowError("aco_package_conflict", "Imported ACO does not match the team source.", 503)
    return module


class AcoRouter:
    def __init__(self, matrix: DirectedMatrix, settings=Algorithms(), *, observe=False):
        self.depot = matrix.depot_id
        self.distance_matrix = pd.DataFrame(matrix.rows, index=matrix.nodes, columns=matrix.nodes, dtype=float)
        self.settings = settings
        self.observe = observe

    def route(self, areas: tuple[str, ...], seed: int) -> tuple[tuple[str, ...], ACOTrace | None]:
        module = _team_aco()
        if self.settings.routing == "nearest_neighbor":
            result = module.nearest_neighbor_route(areas, self.distance_matrix, self.depot)
            return tuple(result["route"]), None
        result, history = self._solve(module, areas, seed, self.settings.aco)
        trace = ACOTrace(result["seed"], result["iterations_run"], result["stopped_early"],
                         result["parameters"], tuple(history))
        return tuple(result["route"]), trace

    def _solve(self, module, areas, seed, parameters: ACOSettings):
        history = []
        previous = sys.getprofile()
        if self.observe and len(areas) > 1:
            # The unmodified algorithm passes its running best to this function once per iteration.
            deposit = module._evaporate_and_deposit.__code__

            def observe(frame, event, arg):
                if event == "call" and frame.f_code is deposit:
                    history.append(float(frame.f_locals["best_distance"]))
                if previous is not None:
                    previous(frame, event, arg)

            sys.setprofile(observe)
        try:
            result = module.optimize_route(areas, self.distance_matrix, depot_id=self.depot, seed=seed, **asdict(parameters))
        finally:
            if self.observe and len(areas) > 1:
                sys.setprofile(previous)
        return result, history
