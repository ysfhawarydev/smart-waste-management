"""Route checks and distance lookups on a labelled road-distance matrix.

Distances are taken from the matrix as given. This module never computes
straight-line distance and never converts units.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd


def validate_distance_matrix(distance_matrix: pd.DataFrame) -> pd.DataFrame:
    """Return a square numeric copy of ``distance_matrix`` or raise ValueError.

    Rows and columns must be the same node ids. Values must be finite and
    non-negative. The diagonal must be zero.
    """
    if not isinstance(distance_matrix, pd.DataFrame):
        raise ValueError("distance_matrix must be a pandas DataFrame labelled by node id.")
    if distance_matrix.shape[0] == 0 or distance_matrix.shape[1] == 0:
        raise ValueError("distance_matrix is empty.")

    frame = distance_matrix.copy()
    frame.index = frame.index.map(lambda value: str(value).strip())
    frame.columns = frame.columns.map(lambda value: str(value).strip())
    if frame.index.has_duplicates or frame.columns.has_duplicates:
        raise ValueError("distance_matrix node ids must be unique.")
    if set(frame.index) != set(frame.columns):
        raise ValueError(
            "distance_matrix row labels and column labels must be the same nodes. "
            f"Rows={list(frame.index)}, columns={list(frame.columns)}."
        )

    ordered = list(frame.index)
    frame = frame.loc[ordered, ordered]
    frame = frame.apply(pd.to_numeric, errors="coerce")
    values = frame.to_numpy(dtype=float)
    if np.isinf(values).any():
        raise ValueError("distance_matrix contains infinite values.")
    if not np.isfinite(values).all():
        raise ValueError("distance_matrix contains NaN or non-numeric values.")
    if (values < 0).any():
        raise ValueError("distance_matrix contains negative distances.")
    if not np.allclose(np.diag(values), 0.0):
        raise ValueError("distance_matrix diagonal must be zero.")
    frame = pd.DataFrame(values, index=ordered, columns=ordered)
    frame.index.name = "origin"
    frame.columns.name = "destination"
    return frame


def prepare_problem(
    assigned_areas: Sequence[str],
    distance_matrix: pd.DataFrame,
    depot_id: str | None = None,
) -> tuple[str, list[str], pd.DataFrame]:
    """Validate one truck's areas and return ``(depot_id, areas, submatrix)``.

    The submatrix is ordered ``[depot] + areas`` and preserves road kilometres,
    including asymmetric directions.
    """
    matrix = validate_distance_matrix(distance_matrix)
    if depot_id is None:
        raise ValueError("depot_id is required once the matrix has been loaded.")
    depot = str(depot_id).strip()
    if depot not in matrix.index:
        raise ValueError(f"Depot {depot!r} is not in the distance matrix.")

    areas: list[str] = []
    seen: set[str] = set()
    for raw in assigned_areas:
        area = str(raw).strip()
        if area == depot:
            raise ValueError("The depot cannot be listed as an assigned collection area.")
        if area in seen:
            raise ValueError(f"Area {area} is duplicated in the assignment.")
        if area not in matrix.index:
            raise ValueError(f"Area {area} is not in the distance matrix.")
        seen.add(area)
        areas.append(area)

    nodes = [depot, *areas]
    return depot, areas, matrix.loc[nodes, nodes].copy()


def route_distance(route: Sequence[str], distance_matrix: pd.DataFrame) -> float:
    """Sum road kilometres along ``route`` using ``distance_matrix.loc[origin, destination]``."""
    matrix = validate_distance_matrix(distance_matrix)
    if len(route) <= 1:
        return 0.0
    total = 0.0
    for origin, destination in zip(route, route[1:]):
        start = str(origin).strip()
        end = str(destination).strip()
        if start not in matrix.index or end not in matrix.columns:
            raise ValueError(f"Route leg {start} -> {end} is not in the distance matrix.")
        total += float(matrix.loc[start, end])
    return float(total)


def validate_route(route: Sequence[str], assigned_areas: Sequence[str], depot_id: str) -> None:
    """Raise ValueError when ``route`` breaks the depot / visit-once contract."""
    depot = str(depot_id).strip()
    areas = [str(area).strip() for area in assigned_areas]
    cleaned = [str(node).strip() for node in route]
    if not cleaned:
        raise ValueError("Route is empty.")
    if cleaned[0] != depot:
        raise ValueError(f"Route must start at the depot {depot}, got {cleaned[0]}.")

    if not areas:
        if cleaned != [depot]:
            raise ValueError(
                f"A truck with no areas must use the route [{depot}], got {cleaned}."
            )
        return

    if cleaned[-1] != depot:
        raise ValueError(f"Route must end at the depot {depot}, got {cleaned[-1]}.")
    middle = cleaned[1:-1]
    if len(middle) != len(set(middle)):
        raise ValueError(f"Route visits an area more than once: {cleaned}.")
    if set(middle) != set(areas) or len(middle) != len(areas):
        raise ValueError(
            "Route must visit every assigned area exactly once. "
            f"Assigned={areas}, route={cleaned}."
        )
    if depot in middle:
        raise ValueError("Depot must appear only as the start and end of the route.")
