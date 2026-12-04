"""Deterministic nearest-neighbour tour on Person 2's road matrix.

The tour starts and ends at the depot. Ties break by node id so the same
matrix always produces the same route. No random seed is used.
"""

from __future__ import annotations

from typing import Sequence

import pandas as pd

from aco.data_loader import resolve_depot
from aco.route_utils import prepare_problem, route_distance, validate_route


def nearest_neighbor_route(
    assigned_areas: Sequence[str],
    distance_matrix: pd.DataFrame,
    depot_id: str | None = None,
) -> dict:
    """Build one depot-to-depot route by always moving to the nearest unvisited area.

    Returns
    -------
    dict
        ``route``, ``visit_order``, and ``total_distance_km`` in matrix kilometres.
    """
    depot = depot_id if depot_id is not None else resolve_depot(distance_matrix.index)
    depot, areas, submatrix = prepare_problem(assigned_areas, distance_matrix, depot)
    if not areas:
        route = [depot]
    else:
        remaining = set(areas)
        route = [depot]
        while remaining:
            current = route[-1]
            nxt = min(remaining, key=lambda area: (float(submatrix.loc[current, area]), area))
            route.append(nxt)
            remaining.remove(nxt)
        route.append(depot)

    validate_route(route, areas, depot)
    distance = route_distance(route, submatrix)
    return {
        "route": route,
        "visit_order": route[1:-1] if len(route) > 1 else [],
        "total_distance_km": distance,
        "depot": depot,
    }

