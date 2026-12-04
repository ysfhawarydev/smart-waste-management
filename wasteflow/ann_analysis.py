"""ANN architecture, controlled perturbations, and provenance-gated evaluation."""
from collections import defaultdict
from csv import DictReader
from dataclasses import asdict, dataclass, replace
from datetime import date
from hashlib import sha256
import json
from math import fsum, sqrt
import os
from pathlib import Path
from zipfile import ZipFile

from .adapters import ARTIFACTS
from .loaders import ROOT, _json_object, _text, file_hash
from .models import Area, DayType, WasteFlowError, number, unique
from .service import ScenarioRun, WasteFlowService
from .settings import bounded

FEATURES = ("population", "area_km2", "day_type", "area_id")
TRAINING_CANDIDATES = ROOT / "ANN" / "ann_training_dataset.csv"


def ann_explain(service: WasteFlowService, area_id: str, day_type: DayType, feature: str,
                multipliers: tuple[float, ...]) -> dict:
    if feature not in ("population", "area_km2") or not 1 <= len(multipliers) <= 5:
        raise WasteFlowError("invalid_perturbation", "Choose population or area_km2 and one to five multipliers.")
    unique(multipliers, "perturbation multipliers")
    for factor in multipliers:
        bounded(factor, .8, 1.2, "perturbation multiplier")
    area = next((item for item in service.dataset.areas if item.area_id == area_id), None)
    if area is None:
        raise WasteFlowError("unknown_area", "Choose an area from the workbook.")
    original = service.ann.predict((area,), day_type)
    kg = original.values[0].waste_kg
    observations = []
    for factor in multipliers:
        value = getattr(area, feature) * factor
        if feature == "population":
            value = round(value)
        estimate = service.ann.predict((replace(area, **{feature: value}),), day_type).values[0].waste_kg
        observations.append({"multiplier": factor, "feature_value": value, "prediction_kg": estimate,
                             "difference_kg": estimate - kg})
    with ZipFile(service.ann.directory / "ann_model.keras") as archive:
        config = json.loads(archive.read("config.json"))["config"]["layers"]
    layers = [{"type": layer["class_name"], **{f: layer["config"][f]
               for f in ("batch_shape", "units", "activation") if f in layer["config"]}} for layer in config]
    return {"area_id": area_id, "day_type": day_type, "feature": feature, "supported_inputs": FEATURES,
            "architecture": layers, "baseline_feature_value": getattr(area, feature), "baseline_kg": kg,
            "observations": observations, "model": asdict(original.provenance),
            "interpretation": "Measured response to one controlled model input change. No causal attribution."}


def plan_explain(run: ScenarioRun) -> dict:
    result = run.result
    demand = result.demand.by_area()
    trips = result.plan.trips
    constraints = {truck.truck_id: truck for truck in run.fleet}
    metrics = {truck.truck_id: truck for truck in result.validation.trucks}
    allocations = []
    for assignment in result.plan.assignments:
        truck = constraints[assignment.truck_id]
        replay = metrics[assignment.truck_id]
        assigned = fsum(demand[area] for area in assignment.area_ids)
        allocations.append({
            "truck_id": truck.truck_id, "areas": assignment.area_ids, "assigned_kg": assigned,
            "scheduled_kg": replay.planned_collected_kg, "scheduled_km": replay.distance_km,
            "unscheduled_kg": max(0.0, assigned - replay.planned_collected_kg),
            "capacity_kg": truck.capacity_kg, "trip_count": replay.trip_count, "daily_range_km": truck.max_range_km,
            "remaining_range_km": truck.max_range_km - replay.distance_km,
        })
    return {"ga_convergence": result.assignment.convergence_history,
            "ga_objective": result.assignment.ga_objective,
            "ga_truck_estimates": result.assignment.truck_estimates,
            "assignment_diagnostics": allocations,
            "trips": [{"truck_id": t.truck_id, "trip": t.index, "stops": t.stops, "distance_km": t.distance_km,
                       "solver": "aco" if t.aco else "nearest_neighbor", "aco": t.aco} for t in trips],
            "reasons": result.plan.reasons,
            "interpretation": "Assignment estimates and observed search traces describe solver outputs. "
                              "Trip loads follow capacity packing and retain only trips within daily range."}


@dataclass(frozen=True, slots=True)
class _EvaluationRow:
    record_id: str
    date: date
    area: Area
    day_type: DayType
    target: float


def _evaluation_rows(path: Path) -> tuple[_EvaluationRow, ...]:
    rows = []
    try:
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = DictReader(stream)
            if not set((*FEATURES, "record_id", "date", "waste_kg")) <= set(reader.fieldnames or ()):
                raise WasteFlowError("invalid_evaluation_data", "Evaluation CSV is missing required columns.")
            for row in reader:
                if len(rows) == 2048:
                    raise WasteFlowError("evaluation_budget", "Limit evaluation and baseline training to 2048 rows each.")
                area_id = _text(row["area_id"], "area ID")
                population = number(row["population"], "population", positive=True)
                if int(population) != population or row["day_type"] not in ("Weekday", "Weekend"):
                    raise WasteFlowError("invalid_evaluation_data", "Invalid population or day type.")
                area = Area(area_id, area_id, int(population), number(row["area_km2"], "area_km2", positive=True),
                            0, "Declared evaluation data", path.name)
                rows.append(_EvaluationRow(_text(row["record_id"], "record ID"), date.fromisoformat(row["date"]),
                                           area, row["day_type"], number(row["waste_kg"], "waste_kg")))
    except (OSError, TypeError, ValueError) as exc:
        if isinstance(exc, WasteFlowError):
            raise
        raise WasteFlowError("invalid_evaluation_data", "Unable to read the declared evaluation rows.") from exc
    if not rows:
        raise WasteFlowError("invalid_evaluation_data", "The evaluation split must have rows.")
    unique((r.record_id for r in rows), "evaluation record IDs")
    unique(((r.date, r.area.area_id) for r in rows), "evaluation area/date keys")
    return tuple(rows)


def _check_independence(train, test, candidates):
    train_keys = {r.record_id for r in train}
    test_keys = {r.record_id for r in test}
    train_dates = {r.date for r in train}
    test_dates = {r.date for r in test}
    known = {r.record_id: r for r in candidates}
    known_dates = {r.date for r in candidates}
    if test_keys & (train_keys | set(known)) or test_dates & (train_dates | known_dates):
        raise WasteFlowError("evaluation_overlap", "Evaluation record IDs and dates must be disjoint from training candidates.")
    if len(train_dates) < 2:
        raise WasteFlowError("invalid_evaluation_data", "Baseline fitting needs at least two training dates.")
    for row in train:
        candidate = known.get(row.record_id)
        if candidate is None or replace(row, area=replace(row.area, source_reference=candidate.area.source_reference)) != candidate:
            raise WasteFlowError("evaluation_training_mismatch", "Baseline training rows must match the audited candidates.")


def _scores(actual, predictions):
    errors = [p-y for y, p in zip(actual, predictions, strict=True)]
    return {"mae_kg": fsum(abs(e) for e in errors)/len(errors),
            "rmse_kg": sqrt(fsum(e*e for e in errors)/len(errors))}


def evaluate_ann(service: WasteFlowService, path: Path | None = None) -> dict:
    if path is None and (configured := os.environ.get("WASTEFLOW_ANN_EVALUATION")):
        path = Path(configured)
    if path is None:
        return {"state": "unavailable", "reason": "No owner-attested independent evaluation split is configured.",
                "metrics": None}
    path = Path(path)
    manifest = _json_object(path, "ann_evaluation_manifest")
    evidence = _text(manifest.get("independence_evidence"), "owner-supplied independence evidence")
    if manifest.get("common_training_attested") is not True:
        raise WasteFlowError("evaluation_attestation_required",
                             "Attest that the baseline training CSV is the original ANN training partition.")
    source = _text(manifest.get("source"), "evaluation provenance")
    data_status = _text(manifest.get("data_status"), "evaluation data status")
    artifact_id = sha256("".join(ARTIFACTS.values()).encode()).hexdigest()
    if manifest.get("model_artifact_sha256") != artifact_id:
        raise WasteFlowError("evaluation_model_mismatch", "Evaluation evidence must identify the audited ANN artifacts.")

    hashes = {}
    def load_part(label):
        file = path.parent / _text(manifest.get(f"{label}_csv"), f"{label} CSV")
        hashes[label] = file_hash(file) if file.is_file() else None
        if not hashes[label] or hashes[label] != manifest.get(f"{label}_sha256"):
            raise WasteFlowError("evaluation_hash_mismatch", f"The {label} CSV must match the declared hash.")
        return _evaluation_rows(file)

    train, test = load_part("train"), load_part("test")
    _check_independence(train, test, _evaluation_rows(TRAINING_CANDIDATES))

    import pandas as pd
    from sklearn.compose import ColumnTransformer
    from sklearn.linear_model import LinearRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder

    def features(rows):
        return pd.DataFrame([(r.area.population, r.area.area_km2, r.day_type, r.area.area_id)
                             for r in rows], columns=FEATURES)

    transform = ColumnTransformer([("categories", OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                                    ["day_type", "area_id"])], remainder="passthrough")
    linear = make_pipeline(transform, LinearRegression())
    linear.fit(features(train), [r.target for r in train])
    mean = fsum(r.target for r in train)/len(train)
    groups = defaultdict(list)
    for row in test:
        groups[row.date, row.day_type].append(row)
    estimates = {}
    for (_, day_type), rows in groups.items():
        prediction = service.ann.predict(tuple(r.area for r in rows), day_type)
        estimates.update({r.record_id: p.waste_kg for r, p in zip(rows, prediction.values, strict=True)})
    actual = [r.target for r in test]
    return {"state": "evaluated", "source": source, "data_status": data_status, "independence_evidence": evidence,
            "model_artifact_sha256": artifact_id, "csv_hashes": hashes, "training_rows": len(train), "test_rows": len(test),
            "metrics": {"ann": _scores(actual, [estimates[r.record_id] for r in test]),
                        "mean": _scores(actual, [mean] * len(test)),
                        "linear_regression": _scores(actual, linear.predict(features(test)))},
            "limitation": "Independence relies on owner attestation and disjoint dates and record IDs. "
                          "Synthetic data supports synthetic evaluation only."}
