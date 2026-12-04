"""Load the supplied Excel workbook and explicitly configured GIS exports."""
from csv import reader
from datetime import date, datetime
from hashlib import file_digest
import json
from math import isclose, isfinite
from pathlib import Path
import re
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from .models import (
    ALLOWED_AREAS, DEPOT, MASS_TOL, Area, Dataset, DirectedMatrix, GISData, GISPoint,
    HistoricalDemand, Provenance, RoadGeometry, SourceIssue, Truck, WasteFlowError, number,
)

ROOT = Path(__file__).resolve().parent.parent
WORKBOOK = ROOT / "Data" / "Smart_Municipal_Waste_Collection_Data_ANN_Ready.xlsx"
GIS_MANIFEST = ROOT / "Data" / "gis" / "manifest.json"


def file_hash(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def _required_file(path: Path, label: str) -> Path:
    if not path.is_file():
        raise WasteFlowError(f"{label}_missing", f"Configure the {label.replace('_', ' ')} file.", 503)
    return path


def _text(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise WasteFlowError("missing_field", f"{label} requires a nonempty string.")
    return value.strip()


def _xlsx(path: Path):
    try:
        return load_workbook(path, read_only=True, data_only=True, keep_links=False)
    except (OSError, BadZipFile, InvalidFileException, ValueError) as exc:
        raise WasteFlowError("invalid_workbook", f"Unable to read Excel file {path.name}.") from exc


def _header(value: object) -> str:
    if value is None:
        return ""
    lines = str(value).strip().splitlines()
    name = lines[-1].strip().removeprefix("(").removesuffix(")").strip().lower()
    return "max_range_km" if name == "km/day" else name


def _records(sheet, required: tuple[str, ...], header_row: int = 4):
    rows = sheet.iter_rows(min_row=header_row, values_only=True)
    names = tuple(map(_header, next(rows, ())))
    if any(names.count(field) != 1 for field in required):
        raise WasteFlowError("invalid_headers", f"Missing or duplicate required headers in {sheet.title}.")
    columns = {name: names.index(name) for name in required}
    for row_number, row in enumerate(rows, start=header_row + 1):
        if all(value is None for value in row):
            continue
        if str(row[columns[required[0]]]).strip() in {"TOTAL / AVERAGE", "TOTAL / AVG"}:
            continue
        yield row_number, {name: row[index] for name, index in columns.items()}


def _integer(value: object, label: str, maximum: int) -> int:
    result = number(value, label, positive=True)
    if result != int(result) or result > maximum:
        raise WasteFlowError("invalid_integer", f"{label} must be an integer in 1–{maximum}.")
    return int(result)


def _read_areas(sheet) -> tuple[Area, ...]:
    fields = ("area_id", "area_name", "population", "area_km2",
              "waste_gen_estimate_kg", "tons/day", "data_status", "source_reference")
    areas = []
    for _, row in _records(sheet, fields):
        kg = number(row["waste_gen_estimate_kg"], "area baseline kg/day")
        tonnes = number(row["tons/day"], "area baseline tonnes/day")
        if not isclose(kg, tonnes * 1000, abs_tol=MASS_TOL, rel_tol=0):
            raise WasteFlowError("inconsistent_cache", f"Baseline units disagree for {row['area_id']}.")
        areas.append(Area(
            _text(row["area_id"], "area ID"), _text(row["area_name"], "area name"),
            _integer(row["population"], "population", 10**12),
            number(row["area_km2"], "area size in km²", positive=True), kg,
            _text(row["data_status"], "area status"), _text(row["source_reference"], "area source"),
        ))
    if {a.area_id for a in areas} != ALLOWED_AREAS:
        raise WasteFlowError("incomplete_areas", "The Ibrahimia workbook requires A1–A8.")
    return tuple(areas)


def _read_fleet(sheet) -> tuple[Truck, ...]:
    fields = ("truck_id", "capacity_kg", "number_of_trucks", "cost_per_km_egp", "max_range_km", "status")
    fleet = []
    for _, row in _records(sheet, fields):
        truck_id = _text(row["truck_id"], "truck ID")
        if not re.fullmatch(r"T[1-9][0-9]{0,5}", truck_id):
            raise WasteFlowError("invalid_truck_id", f"Invalid workbook truck ID {truck_id!r}.")
        count = _integer(row["number_of_trucks"], "fleet count", 32)
        status = _text(row["status"], "truck status")
        label = status.partition("/")[0].strip().casefold()
        if label not in {"active", "inactive", "maintenance", "unavailable", "out of service"}:
            raise WasteFlowError("invalid_truck_status", f"Unknown status for {truck_id}.")
        for i in range(1, count + 1):
            fleet.append(Truck(
                truck_id if count == 1 else f"{truck_id}_{i}",
                number(row["capacity_kg"], "capacity kg/trip", positive=True),
                number(row["cost_per_km_egp"], "operating cost EGP/km"),
                number(row["max_range_km"], "range km/day"),
                label == "active", status,
            ))
    if not fleet:
        raise WasteFlowError("empty_fleet", "The workbook must declare a fleet.")
    return tuple(fleet)


def _read_history(sheet) -> tuple[HistoricalDemand, ...]:
    fields = ("record_id", "area_id", "date", "day_type", "season", "base_kg",
              "var_factor", "waste_kg", "waste_tons", "data_status")
    history = []
    for _, row in _records(sheet, fields):
        record_id = _text(row["record_id"], "record ID")
        if not re.fullmatch(r"REC-[0-9]{4,}", record_id):
            raise WasteFlowError("invalid_record_id", f"Invalid record ID {record_id!r}.")
        try:
            raw_date = row["date"]
            day = raw_date.date() if isinstance(raw_date, datetime) else date.fromisoformat(str(raw_date))
        except ValueError as exc:
            raise WasteFlowError("invalid_date", f"Invalid date for {record_id}.") from exc
        amount = number(row["waste_kg"], "daily demand kg")
        baseline = number(row["base_kg"], "daily baseline kg")
        factor = number(row["var_factor"], "variability factor")
        tonnes = number(row["waste_tons"], "daily demand tonnes")
        if any(not isclose(amount, total, abs_tol=MASS_TOL, rel_tol=0)
               for total in (baseline * factor, tonnes * 1000)):
            raise WasteFlowError("inconsistent_cache", f"Demand formula caches disagree for {record_id}.")
        history.append(HistoricalDemand(
            record_id, _text(row["area_id"], "historical area ID"), day, row["day_type"],
            _text(row["season"], "historical season"), amount,
            _text(row["data_status"], "historical status"),
        ))
    if not history:
        raise WasteFlowError("empty_history", "The workbook must contain historical demand.")
    return tuple(history)


def _source_issues(workbook, areas: tuple[Area, ...]) -> tuple[SourceIssue, ...]:
    issues = []
    source_rows = workbook["Sources & Assumptions"].values if "Sources & Assumptions" in workbook else ()
    ref = next((re.search(r"[\d,]+", str(row[3])) for row in source_rows if row[0] == "REF-02"), None)
    area_pop = sum(area.population for area in areas)
    if ref and (district_pop := int(ref.group().replace(",", ""))) != area_pop:
        issues.append(SourceIssue("population_scope_discrepancy",
                                  f"Area rows total {area_pop:,} people. REF-02 cites {district_pop:,} for the district."))
    if "Data Cleaning Log" in workbook:
        step = workbook["Data Cleaning Log"]["D5"].value
        converted = re.match(r"([\d,]+) kg/day", str(step))
        a1_kg = next(area.reference_kg_per_day for area in areas if area.area_id == "A1")
        if converted and (log_kg := int(converted.group(1).replace(",", ""))) != a1_kg:
            issues.append(SourceIssue("a1_reference_discrepancy",
                                      f"A1 uses {a1_kg:,.0f} kg/day. The cleaning log reports {log_kg:,} kg/day."))
    return tuple(issues)


def load_dataset(path: Path = WORKBOOK) -> Dataset:
    path = _required_file(Path(path), "workbook")
    workbook = _xlsx(path)
    try:
        missing = {"Areas Data", "Trucks Fleet", "Daily Waste Demand"} - set(workbook.sheetnames)
        if missing:
            raise WasteFlowError("missing_sheet", f"Missing sheets: {', '.join(sorted(missing))}.")
        areas = _read_areas(workbook["Areas Data"])
        fleet = _read_fleet(workbook["Trucks Fleet"])
        history = _read_history(workbook["Daily Waste Demand"])
        issues = _source_issues(workbook, areas)
    finally:
        workbook.close()
    return Dataset(areas, fleet, history, Provenance("workbook", path.name, sha256=file_hash(path)), issues)


def _matrix_rows(path: Path) -> list[tuple]:
    if path.suffix.lower() == ".csv":
        try:
            with path.open(encoding="utf-8-sig", newline="") as stream:
                return [tuple(row) for row in reader(stream) if row]
        except (OSError, UnicodeError, ValueError) as exc:
            raise WasteFlowError("invalid_matrix_file", "Matrix CSV must be readable UTF-8.") from exc
    if path.suffix.lower() == ".xlsx":
        workbook = _xlsx(path)
        try:
            return [row for row in workbook.worksheets[0].values if any(v is not None for v in row)]
        finally:
            workbook.close()
    raise WasteFlowError("invalid_matrix_file", "Matrix must be a CSV or XLSX file.")


def load_matrix(path: Path, *, layout: str, unit: str, orientation: str, depot: str,
                source: str, area_ids: set[str], snapshot: str = "") -> DirectedMatrix:
    path = _required_file(Path(path), "gis_matrix")
    if unit != "km" or orientation != "origin_rows_destination_columns" or depot != DEPOT:
        raise WasteFlowError("invalid_matrix_metadata", "Declare km, directed origin rows and TRANSFER.")
    table = _matrix_rows(path)
    nodes = (DEPOT, *sorted(area_ids))
    expected = set(nodes)
    distances = {}
    if layout == "wide" and table:
        header, *body = table
        destinations = tuple(_text(v, "destination ID") for v in header[1:])
        if len(destinations) != len(expected) or set(destinations) != expected:
            raise WasteFlowError("invalid_matrix_nodes", "Wide destination columns must match area and depot IDs.")
        for row in body:
            if len(row) != len(nodes) + 1:
                raise WasteFlowError("invalid_matrix_shape", "Every origin must have one value per destination.")
            origin = _text(row[0], "origin ID")
            for destination, value in zip(destinations, row[1:], strict=True):
                _add_pair(distances, expected, origin, destination, value)
    elif layout == "long" and table and table[0] == ("origin", "destination", "distance_km"):
        for row in table[1:]:
            if len(row) != 3:
                raise WasteFlowError("invalid_matrix_shape", "Each long matrix row requires three fields.")
            _add_pair(distances, expected, _text(row[0], "origin ID"), _text(row[1], "destination ID"), row[2])
    else:
        raise WasteFlowError("invalid_matrix_layout", "Use wide or long origin,destination,distance_km format.")
    if len(distances) != len(nodes)**2:
        raise WasteFlowError("missing_matrix_pairs", "Matrix must contain every directed pair and zero diagonals.")
    rows = tuple(tuple(distances[origin, dest] for dest in nodes) for origin in nodes)
    return DirectedMatrix(nodes, rows, Provenance("gis", source, snapshot, file_hash(path)))


def _add_pair(distances, expected, origin, destination, value):
    key = (origin, destination)
    if origin not in expected or destination not in expected:
        raise WasteFlowError("unknown_matrix_node", f"Unknown matrix pair {origin} → {destination}.")
    if key in distances:
        raise WasteFlowError("duplicate_matrix_pair", f"Repeated matrix pair {origin} → {destination}.")
    distances[key] = number(value, f"{origin} → {destination}")


def _json_object(path: Path, label: str) -> dict:
    try:
        with _required_file(path, label).open(encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise WasteFlowError("invalid_json", f"Invalid JSON in {label}.") from exc
    if not isinstance(data, dict):
        raise WasteFlowError("invalid_json", f"{label} requires a JSON object.")
    return data


def _features(path: Path, geometry_type: str):
    data = _json_object(path, "gis_geometry")
    if data.get("type") != "FeatureCollection" or not isinstance(data.get("features"), list):
        raise WasteFlowError("invalid_geometry", "Geometry requires a GeoJSON FeatureCollection.")
    for feature in data["features"]:
        if (not isinstance(feature, dict) or feature.get("type") != "Feature"
                or not isinstance(feature.get("properties"), dict)
                or not isinstance(feature.get("geometry"), dict)
                or feature["geometry"].get("type") != geometry_type):
            raise WasteFlowError("invalid_geometry", f"Expected GeoJSON {geometry_type} features.")
        yield feature["properties"], feature["geometry"].get("coordinates")


def _position(data: object) -> tuple[float, float]:
    if (not isinstance(data, list) or len(data) != 2
            or any(type(n) not in (int, float) or abs(n) > 180 or not isfinite(n) for n in data)
            or abs(data[1]) > 90):
        raise WasteFlowError("invalid_coordinates", "Expected finite WGS84 [longitude, latitude].")
    return float(data[0]), float(data[1])


def load_gis(path: Path, area_ids: set[str]) -> GISData:
    path = Path(path)
    manifest = _json_object(path, "gis_manifest")
    source = _text(manifest.get("source"), "GIS source")
    snapshot = _text(manifest.get("network_snapshot"), "GIS network snapshot")
    matrix = load_matrix(
        path.parent / _text(manifest.get("matrix"), "matrix file"), layout=manifest.get("matrix_format"),
        unit=manifest.get("distance_unit"), orientation=manifest.get("orientation"),
        depot=manifest.get("depot_id"), source=source, area_ids=area_ids, snapshot=snapshot,
    )
    points = {}
    roads = {}
    points_provenance = roads_provenance = None
    if "points_geojson" in manifest:
        point_path = path.parent / _text(manifest["points_geojson"], "point file")
        for properties, raw in _features(point_path, "Point"):
            node = _text(properties.get("node_id"), "point node ID")
            if node not in matrix.nodes or node in points:
                raise WasteFlowError("invalid_gis_point", f"Unknown or duplicate point {node}.")
            points[node] = _position(raw)
        if set(points) != set(matrix.nodes):
            raise WasteFlowError("missing_gis_points", "Provide representative points for all nodes.")
        points_provenance = Provenance("gis", source, snapshot, file_hash(point_path))
    if "routes_geojson" in manifest:
        if not points:
            raise WasteFlowError("missing_gis_points", "Directed geometry requires its corresponding point file.")
        road_path = path.parent / _text(manifest["routes_geojson"], "route file")
        for properties, raw in _features(road_path, "LineString"):
            origin = _text(properties.get("origin"), "geometry origin")
            destination = _text(properties.get("destination"), "geometry destination")
            key = (origin, destination)
            if origin not in points or destination not in points or origin == destination or key in roads:
                raise WasteFlowError("invalid_gis_leg", f"Invalid or duplicate geometry for {origin} → {destination}.")
            if not isinstance(raw, list) or len(raw) < 2:
                raise WasteFlowError("invalid_geometry", "A route LineString requires at least two positions.")
            coordinates = tuple(map(_position, raw))
            roads[key] = RoadGeometry(origin, destination, coordinates)
        roads_provenance = Provenance("gis", source, snapshot, file_hash(road_path))
    return GISData(matrix, tuple(GISPoint(node, *pos) for node, pos in points.items()),
                   tuple(roads.values()), points_provenance, roads_provenance)
