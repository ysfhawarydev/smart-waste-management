"""Edge cases for empty fleets, one stop, and search inputs."""

import pytest

from aco.aco_algorithm import optimize_route
from aco.integration import optimize_all_routes
from tests.aco.mock_data import mock_assignments, mock_distance_matrix


def test_aco_zero_and_one_area_are_fixed():
    matrix = mock_distance_matrix()
    empty = optimize_route([], matrix, depot_id="DEPOT", seed=1)
    assert empty["route"] == ["DEPOT"]
    assert empty["total_distance_km"] == 0.0
    one = optimize_route(["B"], matrix, depot_id="DEPOT", seed=1)
    assert one["route"] == ["DEPOT", "B", "DEPOT"]
    assert one["total_distance_km"] == pytest.approx(12.0)


def test_stochastic_run_requires_a_seed():
    with pytest.raises(ValueError, match="seed"):
        optimize_route(["A", "B"], mock_distance_matrix(), depot_id="DEPOT", seed=None)


def test_bad_parameters_raise():
    matrix = mock_distance_matrix()
    with pytest.raises(ValueError, match="rho"):
        optimize_route(["A", "B"], matrix, depot_id="DEPOT", seed=1, rho=1.5)
    with pytest.raises(ValueError, match="n_ants"):
        optimize_route(["A", "B"], matrix, depot_id="DEPOT", seed=1, n_ants=0)


def test_idle_truck_is_kept_in_the_fleet_output():
    ga_output = {"assignments": mock_assignments(), "truck_details": {"T2": {"trips_required": 0}}}
    result = optimize_all_routes(ga_output, mock_distance_matrix(), depot_id="DEPOT", seed=3)
    assert result["routes"]["T2"]["route"] == ["DEPOT"]
    assert result["routes"]["T2"]["total_distance_km"] == 0.0
    assert result["routes"]["T2"]["ga_trips_required"] == 0
    assert result["routes"]["T2"]["feasible"] is True
    assert result["summary"]["n_trucks_used"] == 1
