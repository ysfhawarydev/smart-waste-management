"""Turn Person 4's truck assignments into one ACO route per truck."""

from __future__ import annotations

from typing import Any

import pandas as pd

from aco.aco_algorithm import DEFAULT_PARAMS, optimize_route
from aco.data_loader import resolve_depot
from aco.nearest_neighbor import nearest_neighbor_route
from aco.route_utils import route_distance, validate_route


def optimize_all_routes(
    ga_output: dict,
    distance_matrix: pd.DataFrame,
    depot_id: str | None = None,
    seed: int = 42,
    **aco_params: Any,
) -> dict:
    """Build the Person 6 route payload from a GA assignment.

    Every truck in ``ga_output['assignments']`` is included. A truck with no
    areas keeps the route ``[depot]`` and 0 km. ``ga_trips_required`` is copied
    from ``ga_output['truck_details']`` when that field is present. ACO still
    returns one visiting order; it does not split the day into separate trips.

    ``total_distance_km`` is the length of that one order, not the order
    multiplied by the number of trips.
    """
    if seed is None:
        raise ValueError("seed is required.")
    if not isinstance(ga_output, dict) or "assignments" not in ga_output:
        raise ValueError("ga_output must contain an 'assignments' dict.")
    assignments = ga_output["assignments"]
    if not isinstance(assignments, dict):
        raise ValueError("ga_output['assignments'] must be a dict of truck_id -> [area_ids].")

    depot = depot_id if depot_id is not None else resolve_depot(distance_matrix.index)
    params = dict(DEFAULT_PARAMS)
    params.update({key: value for key, value in aco_params.items() if value is not None})
    details = ga_output.get("truck_details") or {}

    routes: dict[str, dict] = {}
    for truck_id in sorted(assignments):
        areas = [str(area).strip() for area in assignments[truck_id]]
        aco = optimize_route(
            areas,
            distance_matrix,
            depot_id=depot,
            seed=int(seed),
            n_ants=params["n_ants"],
            n_iterations=params["n_iterations"],
            alpha=params["alpha"],
            beta=params["beta"],
            rho=params["rho"],
            q=params["q"],
            elitist_weight=params["elitist_weight"],
            patience=params["patience"],
        )
        nn = nearest_neighbor_route(areas, distance_matrix, depot)
        feasible = _is_feasible(aco["route"], areas, depot, distance_matrix, aco["total_distance_km"])
        aco_km = round(float(aco["total_distance_km"]), 4)
        nn_km = round(float(nn["total_distance_km"]), 4)
        routes[str(truck_id)] = {
            "route": aco["route"],
            "visit_order": aco["visit_order"],
            "total_distance_km": aco_km,
            "nn_distance_km": nn_km,
            "saving_vs_nn_pct": round(_saving_pct(aco_km, nn_km), 2),
            "ga_trips_required": _trips_required(details, str(truck_id), areas),
            "feasible": feasible,
        }

    total_aco = round(sum(item["total_distance_km"] for item in routes.values()), 4)
    total_nn = round(sum(item["nn_distance_km"] for item in routes.values()), 4)
    return {
        "depot": depot,
        "seed": int(seed),
        "parameters": {
            "n_ants": int(params["n_ants"]),
            "n_iterations": int(params["n_iterations"]),
            "alpha": float(params["alpha"]),
            "beta": float(params["beta"]),
            "rho": float(params["rho"]),
            "q": float(params["q"]),
            "elitist_weight": float(params["elitist_weight"]),
            "patience": int(params["patience"]),
        },
        "routes": routes,
        "summary": {
            "total_distance_km": total_aco,
            "total_nn_distance_km": total_nn,
            "n_trucks_used": sum(1 for item in routes.values() if item["visit_order"]),
            "all_routes_feasible": all(item["feasible"] for item in routes.values()),
        },
    }


def _trips_required(details: dict, truck_id: str, areas: list[str]) -> int | None:
    truck = details.get(truck_id)
    if not isinstance(truck, dict) or "trips_required" not in truck:
        return 0 if not areas else None
    value = truck["trips_required"]
    if value is None:
        return None
    return int(value)


def _is_feasible(
    route: list[str],
    areas: list[str],
    depot: str,
    distance_matrix: pd.DataFrame,
    reported_km: float,
) -> bool:
    try:
        validate_route(route, areas, depot)
        return abs(route_distance(route, distance_matrix) - reported_km) <= 1e-6
    except ValueError:
        return False


def _saving_pct(aco_km: float, nn_km: float) -> float:
    if nn_km <= 0:
        return 0.0
    return (nn_km - aco_km) / nn_km * 100.0
