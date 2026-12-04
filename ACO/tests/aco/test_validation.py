"""Input validation and the fixed route contract."""

import pandas as pd
import pytest

from aco.data_loader import as_distance_df, resolve_depot
from aco.nearest_neighbor import nearest_neighbor_route
from aco.route_utils import route_distance, validate_distance_matrix, validate_route
from tests.aco.mock_data import mock_distance_matrix


def test_asymmetric_round_trip_uses_each_direction():
    matrix = mock_distance_matrix()
    result = nearest_neighbor_route(["A"], matrix, depot_id="DEPOT")
    assert result["route"] == ["DEPOT", "A", "DEPOT"]
    assert result["total_distance_km"] == pytest.approx(11.0)
    assert route_distance(result["route"], matrix) == pytest.approx(
        matrix.loc["DEPOT", "A"] + matrix.loc["A", "DEPOT"]
    )


def test_zero_areas_stay_at_depot():
    result = nearest_neighbor_route([], mock_distance_matrix(), depot_id="DEPOT")
    assert result["route"] == ["DEPOT"]
    assert result["visit_order"] == []
    assert result["total_distance_km"] == 0.0


def test_rejects_nan_negative_and_bad_shape():
    matrix = mock_distance_matrix()
    broken = matrix.copy()
    broken.loc["A", "B"] = float("nan")
    with pytest.raises(ValueError, match="NaN"):
        validate_distance_matrix(broken)
    broken = matrix.copy()
    broken.loc["A", "B"] = -1
    with pytest.raises(ValueError, match="negative"):
        validate_distance_matrix(broken)
    with pytest.raises(ValueError, match="same nodes"):
        validate_distance_matrix(matrix.drop(index="C"))


def test_rejects_duplicate_and_unknown_areas():
    matrix = mock_distance_matrix()
    with pytest.raises(ValueError, match="duplicated"):
        nearest_neighbor_route(["A", "A"], matrix, depot_id="DEPOT")
    with pytest.raises(ValueError, match="not in the distance matrix"):
        nearest_neighbor_route(["Z"], matrix, depot_id="DEPOT")


def test_validate_route_contract():
    with pytest.raises(ValueError, match="exactly once"):
        validate_route(["DEPOT", "A", "DEPOT"], ["A", "B"], "DEPOT")
    with pytest.raises(ValueError, match="no areas"):
        validate_route(["DEPOT", "DEPOT"], [], "DEPOT")
    validate_route(["DEPOT"], [], "DEPOT")


def test_long_format_loader_and_depot_alias():
    long_frame = pd.DataFrame(
        [
            ["TRANSFER", "A1", 1.5],
            ["A1", "TRANSFER", 2.5],
            ["TRANSFER", "TRANSFER", 0.0],
            ["A1", "A1", 0.0],
        ],
        columns=["origin", "destination", "distance_km"],
    )
    square = as_distance_df(long_frame)
    assert resolve_depot(square.index) == "TRANSFER"
    assert square.loc["TRANSFER", "A1"] == pytest.approx(1.5)
    assert square.loc["A1", "TRANSFER"] == pytest.approx(2.5)
