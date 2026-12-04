"""Checks that use Person 2's road matrix and Person 1's workbook."""

from pathlib import Path

import pytest

from aco.aco_algorithm import optimize_route
from aco.data_loader import load_distance_matrix, resolve_depot
from aco.nearest_neighbor import nearest_neighbor_route
from aco.route_utils import route_distance, validate_route
from run_pipeline import load_areas, load_trucks, load_waste_fallback, project_paths

ROOT = Path(__file__).resolve().parents[2]


def test_real_matrix_shape_units_and_asymmetry():
    matrix = load_distance_matrix()
    depot = resolve_depot(matrix.index)
    assert depot == "TRANSFER"
    assert list(matrix.index) == ["A1", "A2", "A3", "A4", "A5", "A6", "A7", "A8", "TRANSFER"]
    assert matrix.shape == (9, 9)
    assert matrix.loc["A1", "A2"] == pytest.approx(0.7262)
    assert matrix.loc["A1", "TRANSFER"] == pytest.approx(4.6320)
    assert matrix.loc["TRANSFER", "A1"] == pytest.approx(3.9945)
    off = matrix.where(~(matrix.index.to_series() == matrix.columns).to_numpy())
    # The where above is awkward if index alignment fails. Use values directly.
    values = matrix.to_numpy()
    off_values = values[~_diagonal_mask(values.shape[0])]
    assert off_values.min() > 0.1
    assert off_values.max() < 30.0


def _diagonal_mask(size: int):
    import numpy as np

    return np.eye(size, dtype=bool)


def test_real_assignment_route_contract_and_seed():
    paths = project_paths(ROOT)
    matrix = load_distance_matrix(paths["matrix"])
    areas = load_areas(paths["workbook"])
    trucks = load_trucks(paths["workbook"])
    waste, source = load_waste_fallback(areas)
    assert source == "fallback: Person 1 baseline"
    assert set(waste) == {f"A{i}" for i in range(1, 9)}

    assign_trucks = _assign_trucks()
    ga_output = assign_trucks(waste, trucks, distance_matrix=matrix, seed=42)
    from aco.integration import optimize_all_routes

    first = optimize_all_routes(ga_output, matrix, seed=42)
    second = optimize_all_routes(ga_output, matrix, seed=42)
    assert first["routes"] == second["routes"]
    assert first["summary"]["all_routes_feasible"] is True

    depot = "TRANSFER"
    assigned = {str(truck): list(areas) for truck, areas in ga_output["assignments"].items()}
    seen = []
    for truck_id, payload in first["routes"].items():
        areas_for_truck = assigned[truck_id]
        validate_route(payload["route"], areas_for_truck, depot)
        assert payload["route"][0] == depot
        if areas_for_truck:
            assert payload["route"][-1] == depot
        else:
            assert payload["route"] == [depot]
            assert payload["total_distance_km"] == 0.0
        legs = route_distance(payload["route"], matrix)
        assert payload["total_distance_km"] == pytest.approx(legs, abs=5e-4)
        nn = nearest_neighbor_route(areas_for_truck, matrix, depot_id=depot)
        direct = optimize_route(areas_for_truck, matrix, depot_id=depot, seed=42)
        assert direct["total_distance_km"] <= nn["total_distance_km"] + 1e-6
        assert payload["total_distance_km"] <= payload["nn_distance_km"] + 1e-6
        seen.extend(payload["visit_order"])
    assert sorted(seen) == [f"A{i}" for i in range(1, 9)]


def _assign_trucks():
    import importlib.util

    path = ROOT / "GA" / "ga_algorithm.py"
    spec = importlib.util.spec_from_file_location("person4_ga_test", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module.assign_trucks
