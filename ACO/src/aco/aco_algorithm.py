"""Elitist ant system for one truck's depot-to-depot visiting order.

The search space is the order of the areas assigned to one truck. Every tour
is ``[depot, area, ..., area, depot]``. Edge lengths are directed road
kilometres. The nearest-neighbour tour sets the initial pheromone level only.
It is not copied in as the incumbent solution.
"""

from __future__ import annotations

from typing import Sequence

import numpy as np
import pandas as pd

from aco.data_loader import resolve_depot
from aco.nearest_neighbor import nearest_neighbor_route
from aco.route_utils import prepare_problem, route_distance, validate_route

# Held values below are replaced only when results/aco/parameter_study.csv
# shows a better setting on the real assignments. See run_pipeline.py.
DEFAULT_PARAMS: dict[str, float | int] = {
    "n_ants": 10,
    "n_iterations": 25,
    "alpha": 1.0,
    "beta": 2.0,
    "rho": 0.1,
    "q": 1.0,
    "elitist_weight": 1.0,
    "patience": 10,
}


def optimize_route(
    assigned_areas: Sequence[str],
    distance_matrix: pd.DataFrame,
    depot_id: str | None = None,
    n_ants: int | None = None,
    n_iterations: int | None = None,
    alpha: float | None = None,
    beta: float | None = None,
    rho: float | None = None,
    q: float | None = None,
    elitist_weight: float | None = None,
    patience: int | None = None,
    seed: int | None = None,
) -> dict:
    """Order ``assigned_areas`` with an elitist ant system.

    Parameters match the project contract. Omitted search parameters use
    ``DEFAULT_PARAMS``. ``seed`` is required whenever the search is stochastic
    (two or more areas). With zero or one area the route is fixed.

    Returns
    -------
    dict
        Route, visit order, distance in matrix kilometres, iterations used,
        whether patience stopped the run, the parameters, and the seed.
    """
    if seed is None and len(list(assigned_areas)) > 1:
        raise ValueError("seed is required for a stochastic ACO run.")
    params = _resolve_params(
        n_ants=n_ants,
        n_iterations=n_iterations,
        alpha=alpha,
        beta=beta,
        rho=rho,
        q=q,
        elitist_weight=elitist_weight,
        patience=patience,
    )
    used_seed = 0 if seed is None else int(seed)

    depot = depot_id if depot_id is not None else resolve_depot(distance_matrix.index)
    depot, areas, submatrix = prepare_problem(assigned_areas, distance_matrix, depot)
    if len(areas) <= 1:
        route = [depot] if not areas else [depot, areas[0], depot]
        validate_route(route, areas, depot)
        return _result(route, areas, distance_matrix, 0, False, params, used_seed)

    nodes = [depot, *areas]
    distance = submatrix.to_numpy(dtype=float)
    nn_route = nearest_neighbor_route(areas, distance_matrix, depot)
    tau0 = _initial_pheromone(len(nodes), nn_route["total_distance_km"])
    pheromone = np.full((len(nodes), len(nodes)), tau0, dtype=float)
    heuristic = _heuristic(distance)

    rng = np.random.default_rng(used_seed)
    best_order: list[int] | None = None
    best_distance: float | None = None
    stall = 0
    iterations_run = 0
    stopped_early = False

    for iteration in range(int(params["n_iterations"])):
        iterations_run = iteration + 1
        constructed: list[tuple[list[int], float]] = []
        improved = False
        for _ in range(int(params["n_ants"])):
            order = _construct_tour(
                rng,
                pheromone,
                heuristic,
                float(params["alpha"]),
                float(params["beta"]),
            )
            length = _order_distance(order, distance)
            constructed.append((order, length))
            if best_distance is None or length + 1e-9 < best_distance:
                best_order = order
                best_distance = length
                improved = True
        assert best_order is not None and best_distance is not None
        _evaporate_and_deposit(
            pheromone,
            constructed,
            best_order,
            best_distance,
            float(params["rho"]),
            float(params["q"]),
            float(params["elitist_weight"]),
        )
        if improved:
            stall = 0
        else:
            stall += 1
            if stall >= int(params["patience"]):
                stopped_early = True
                break

    assert best_order is not None
    route = [nodes[index] for index in best_order]
    validate_route(route, areas, depot)
    return _result(route, areas, distance_matrix, iterations_run, stopped_early, params, used_seed)


def _resolve_params(**overrides: float | int | None) -> dict[str, float | int]:
    params: dict[str, float | int] = dict(DEFAULT_PARAMS)
    for key, value in overrides.items():
        if value is not None:
            params[key] = value
    _validate_params(params)
    return params


def _validate_params(params: dict[str, float | int]) -> None:
    if int(params["n_ants"]) < 1:
        raise ValueError("n_ants must be at least 1.")
    if int(params["n_iterations"]) < 1:
        raise ValueError("n_iterations must be at least 1.")
    if int(params["patience"]) < 1:
        raise ValueError("patience must be at least 1.")
    if float(params["alpha"]) < 0 or float(params["beta"]) < 0:
        raise ValueError("alpha and beta must be non-negative.")
    if not 0.0 <= float(params["rho"]) <= 1.0:
        raise ValueError("rho must be between 0 and 1.")
    if float(params["q"]) <= 0:
        raise ValueError("q must be positive.")
    if float(params["elitist_weight"]) < 0:
        raise ValueError("elitist_weight must be non-negative.")
    params["n_ants"] = int(params["n_ants"])
    params["n_iterations"] = int(params["n_iterations"])
    params["patience"] = int(params["patience"])


def _initial_pheromone(n_nodes: int, nn_distance_km: float) -> float:
    """Scale the starting pheromone from the nearest-neighbour tour length.

    ``tau0 = 1 / (n_nodes * L_nn)``. The nearest-neighbour route itself is not
    stored as the best solution.
    """
    if nn_distance_km <= 0:
        return 1.0
    return 1.0 / (n_nodes * nn_distance_km)


def _heuristic(distance: np.ndarray) -> np.ndarray:
    """Visibility eta = 1 / road km. A zero-length off-diagonal leg stays attractive."""
    eta = np.zeros_like(distance, dtype=float)
    for i in range(distance.shape[0]):
        for j in range(distance.shape[1]):
            if i == j:
                continue
            length = float(distance[i, j])
            eta[i, j] = 1.0 / length if length > 0 else 1e6
    return eta


def _construct_tour(
    rng: np.random.Generator,
    pheromone: np.ndarray,
    heuristic: np.ndarray,
    alpha: float,
    beta: float,
) -> list[int]:
    """Build one directed tour. Index 0 is the depot and is fixed at both ends."""
    n_nodes = pheromone.shape[0]
    unvisited = list(range(1, n_nodes))
    tour = [0]
    current = 0
    while unvisited:
        weights = np.array(
            [
                (pheromone[current, candidate] ** alpha) * (heuristic[current, candidate] ** beta)
                for candidate in unvisited
            ],
            dtype=float,
        )
        if (not np.isfinite(weights).all()) or weights.sum() <= 0:
            probabilities = np.repeat(1.0 / len(unvisited), len(unvisited))
        else:
            probabilities = weights / weights.sum()
        pick = int(rng.choice(len(unvisited), p=probabilities))
        nxt = unvisited.pop(pick)
        tour.append(nxt)
        current = nxt
    tour.append(0)
    return tour


def _order_distance(order: Sequence[int], distance: np.ndarray) -> float:
    total = 0.0
    for start, end in zip(order, order[1:]):
        total += float(distance[start, end])
    return total


def _evaporate_and_deposit(
    pheromone: np.ndarray,
    constructed: list[tuple[list[int], float]],
    best_order: list[int],
    best_distance: float,
    rho: float,
    q: float,
    elitist_weight: float,
) -> None:
    """Apply ``tau <- (1 - rho) * tau``, then ant deposits and the elitist deposit."""
    pheromone *= 1.0 - rho
    for order, length in constructed:
        if length <= 0:
            continue
        deposit = q / length
        _add_deposit(pheromone, order, deposit)
    if best_distance > 0 and elitist_weight > 0:
        _add_deposit(pheromone, best_order, elitist_weight * q / best_distance)
    np.maximum(pheromone, 1e-12, out=pheromone)


def _add_deposit(pheromone: np.ndarray, order: Sequence[int], amount: float) -> None:
    for start, end in zip(order, order[1:]):
        pheromone[start, end] += amount


def _result(
    route: list[str],
    areas: list[str],
    distance_matrix: pd.DataFrame,
    iterations_run: int,
    stopped_early: bool,
    params: dict[str, float | int],
    seed: int,
) -> dict:
    validate_route(route, areas, route[0])
    return {
        "route": route,
        "visit_order": route[1:-1] if len(route) > 1 else [],
        "total_distance_km": route_distance(route, distance_matrix),
        "iterations_run": iterations_run,
        "stopped_early": stopped_early,
        "parameters": dict(params),
        "seed": seed,
    }
