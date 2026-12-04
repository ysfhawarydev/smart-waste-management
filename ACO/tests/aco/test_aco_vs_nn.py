"""ACO against the deterministic nearest-neighbour baseline."""

import pytest

from aco.aco_algorithm import optimize_route
from aco.compare import brute_force_optimal_km, compare_aco_vs_nn
from aco.nearest_neighbor import nearest_neighbor_route
from tests.aco.mock_data import mock_distance_matrix


def test_nearest_neighbor_is_deterministic_and_suboptimal():
    matrix = mock_distance_matrix()
    first = nearest_neighbor_route(["A", "B", "C"], matrix, depot_id="DEPOT")
    second = nearest_neighbor_route(["C", "A", "B"], matrix, depot_id="DEPOT")
    assert first == second
    assert first["route"] == ["DEPOT", "A", "C", "B", "DEPOT"]
    assert first["total_distance_km"] == pytest.approx(22.0)
    assert brute_force_optimal_km(["A", "B", "C"], matrix, depot_id="DEPOT") == pytest.approx(5.0)


def test_fixed_seed_is_reproducible():
    matrix = mock_distance_matrix()
    areas = ["A", "B", "C"]
    first = optimize_route(areas, matrix, depot_id="DEPOT", seed=7)
    second = optimize_route(areas, matrix, depot_id="DEPOT", seed=7)
    assert first["route"] == second["route"]
    assert first["total_distance_km"] == pytest.approx(second["total_distance_km"])


def test_nn_is_not_injected_as_the_initial_best():
    matrix = mock_distance_matrix()
    areas = ["A", "B", "C"]
    nn_km = nearest_neighbor_route(areas, matrix, depot_id="DEPOT")["total_distance_km"]
    worse = 0
    for seed in range(40):
        result = optimize_route(
            areas,
            matrix,
            depot_id="DEPOT",
            n_ants=1,
            n_iterations=1,
            patience=1,
            alpha=0,
            beta=0,
            seed=seed,
        )
        if result["total_distance_km"] > nn_km + 1e-9:
            worse += 1
    assert worse > 0


def test_aco_reaches_the_brute_force_optimum_and_beats_nn():
    matrix = mock_distance_matrix()
    areas = ["A", "B", "C"]
    stats = compare_aco_vs_nn(areas, matrix, n_trials=10, seed=42, depot_id="DEPOT")
    optimal = brute_force_optimal_km(areas, matrix, depot_id="DEPOT")
    assert stats["feasible"] is True
    assert stats["best_km"] == pytest.approx(optimal)
    assert stats["best_km"] < stats["nn_distance_km"]
    assert stats["aco_routes"][0] == optimize_route(areas, matrix, depot_id="DEPOT", seed=42)["route"]
