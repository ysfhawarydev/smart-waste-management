"""Compare ACO with nearest neighbour, and with exhaustive search on small fleets."""

from __future__ import annotations

import time
from itertools import permutations
from typing import Sequence

import numpy as np
import pandas as pd

from aco.aco_algorithm import DEFAULT_PARAMS, optimize_route
from aco.data_loader import resolve_depot
from aco.nearest_neighbor import nearest_neighbor_route
from aco.route_utils import prepare_problem, route_distance, validate_route


def brute_force_optimal_km(
    assigned_areas: Sequence[str],
    distance_matrix: pd.DataFrame,
    depot_id: str | None = None,
) -> float:
    """Return the shortest depot-to-depot road distance over every area order.

    Limited to 8 areas (8! = 40,320). Larger assignments raise ValueError.
    """
    depot = depot_id if depot_id is not None else resolve_depot(distance_matrix.index)
    depot, areas, _submatrix = prepare_problem(assigned_areas, distance_matrix, depot)
    if len(areas) > 8:
        raise ValueError("Brute force is limited to 8 areas.")
    if not areas:
        return 0.0
    best = None
    for order in permutations(areas):
        route = [depot, *order, depot]
        distance = route_distance(route, distance_matrix)
        if best is None or distance < best:
            best = distance
    assert best is not None
    return float(best)


def compare_aco_vs_nn(
    assigned_areas: Sequence[str],
    distance_matrix: pd.DataFrame,
    n_trials: int = 30,
    seed: int = 42,
    depot_id: str | None = None,
    **aco_params,
) -> dict:
    """Run ACO ``n_trials`` times and compare the distances with nearest neighbour.

    Trial ``i`` uses ``seed + i``. Distances are matrix kilometres.
    """
    if n_trials < 1:
        raise ValueError("n_trials must be at least 1.")
    if seed is None:
        raise ValueError("seed is required.")
    depot = depot_id if depot_id is not None else resolve_depot(distance_matrix.index)
    nn = nearest_neighbor_route(assigned_areas, distance_matrix, depot)
    distances: list[float] = []
    runtimes: list[float] = []
    routes: list[list[str]] = []
    feasible = True
    for trial in range(n_trials):
        started = time.perf_counter()
        result = optimize_route(
            assigned_areas,
            distance_matrix,
            depot_id=depot,
            seed=int(seed) + trial,
            **aco_params,
        )
        runtimes.append(time.perf_counter() - started)
        try:
            validate_route(result["route"], assigned_areas, depot)
            leg_sum = route_distance(result["route"], distance_matrix)
            if abs(leg_sum - result["total_distance_km"]) > 1e-6:
                feasible = False
        except ValueError:
            feasible = False
        distances.append(float(result["total_distance_km"]))
        routes.append(list(result["route"]))

    array = np.asarray(distances, dtype=float)
    best_index = int(np.argmin(array))
    nn_km = float(nn["total_distance_km"])
    best_km = float(array[best_index])
    return {
        "nn_distance_km": nn_km,
        "nn_route": nn["route"],
        "aco_distances_km": distances,
        "aco_routes": routes,
        "best_km": best_km,
        "mean_km": float(array.mean()),
        "std_km": float(array.std(ddof=1)) if len(array) > 1 else 0.0,
        "worst_km": float(array.max()),
        "seed42_km": float(array[0]) if int(seed) == 42 else float("nan"),
        "best_route": routes[best_index],
        "seed_route": routes[0],
        "mean_runtime_s": float(np.mean(runtimes)),
        "n_trials": n_trials,
        "base_seed": int(seed),
        "feasible": feasible,
        "saving_best_vs_nn_pct": _saving_pct(best_km, nn_km),
    }


def compare_all_trucks(
    assignments: dict,
    distance_matrix: pd.DataFrame,
    n_trials: int = 30,
    seed: int = 42,
    depot_id: str | None = None,
    **aco_params,
) -> pd.DataFrame:
    """Compare ACO and nearest neighbour for every truck, including idle trucks."""
    if not isinstance(assignments, dict) or not assignments:
        raise ValueError("assignments must be a non-empty dict of truck_id -> [area_ids].")
    depot = depot_id if depot_id is not None else resolve_depot(distance_matrix.index)
    rows = []
    for truck_id in sorted(assignments):
        areas = [str(area).strip() for area in assignments[truck_id]]
        stats = compare_aco_vs_nn(
            areas,
            distance_matrix,
            n_trials=n_trials,
            seed=seed,
            depot_id=depot,
            **aco_params,
        )
        rows.append(
            {
                "truck_id": str(truck_id),
                "n_areas": len(areas),
                "seed42_km": round(stats["seed42_km"], 4),
                "best_km": round(stats["best_km"], 4),
                "mean_km": round(stats["mean_km"], 4),
                "std_km": round(stats["std_km"], 6),
                "worst_km": round(stats["worst_km"], 4),
                "nn_km": round(stats["nn_distance_km"], 4),
                "saving_best_vs_nn_pct": round(stats["saving_best_vs_nn_pct"], 2),
                "mean_runtime_s": round(stats["mean_runtime_s"], 6),
                "n_trials": stats["n_trials"],
                "feasible": bool(stats["feasible"]),
                "best_route": _join_route(stats["best_route"]),
                "seed42_route": _join_route(stats["seed_route"]),
            }
        )
    return pd.DataFrame(rows)


def parameter_study(
    assignments: dict,
    distance_matrix: pd.DataFrame,
    grid: list[dict],
    n_seeds: int = 30,
    base_seed: int = 42,
    depot_id: str | None = None,
) -> pd.DataFrame:
    """Evaluate parameter combinations on the real truck assignments.

    Each row reports the fleet-wide tour length (sum of one tour per truck)
    over ``n_seeds`` seeds: best, mean, sample standard deviation, and mean
    runtime. Idle trucks add 0 km.
    """
    if n_seeds < 2:
        raise ValueError("n_seeds must be at least 2 so the sample standard deviation is defined.")
    depot = depot_id if depot_id is not None else resolve_depot(distance_matrix.index)
    rows = []
    for combo in grid:
        params = dict(DEFAULT_PARAMS)
        params.update(combo)
        totals = []
        runtimes = []
        for offset in range(n_seeds):
            started = time.perf_counter()
            total_km = 0.0
            for truck_id in sorted(assignments):
                result = optimize_route(
                    assignments[truck_id],
                    distance_matrix,
                    depot_id=depot,
                    seed=base_seed + offset,
                    n_ants=params["n_ants"],
                    n_iterations=params["n_iterations"],
                    alpha=params["alpha"],
                    beta=params["beta"],
                    rho=params["rho"],
                    q=params["q"],
                    elitist_weight=params["elitist_weight"],
                    patience=params["patience"],
                )
                total_km += float(result["total_distance_km"])
            totals.append(total_km)
            runtimes.append(time.perf_counter() - started)
        array = np.asarray(totals, dtype=float)
        rows.append(
            {
                "alpha": float(params["alpha"]),
                "beta": float(params["beta"]),
                "rho": float(params["rho"]),
                "n_ants": int(params["n_ants"]),
                "n_iterations": int(params["n_iterations"]),
                "patience": int(params["patience"]),
                "q": float(params["q"]),
                "elitist_weight": float(params["elitist_weight"]),
                "n_seeds": n_seeds,
                "best_km": round(float(array.min()), 4),
                "mean_km": round(float(array.mean()), 4),
                "std_km": round(float(array.std(ddof=1)), 6),
                "worst_km": round(float(array.max()), 4),
                "mean_runtime_s": round(float(np.mean(runtimes)), 6),
            }
        )
    return pd.DataFrame(rows)


def select_study_winner(study: pd.DataFrame) -> pd.Series:
    """Pick the grid row with the lowest mean km, then std, then runtime."""
    if study.empty:
        raise ValueError("parameter study is empty.")
    ranked = study.sort_values(
        ["mean_km", "std_km", "mean_runtime_s", "n_ants", "alpha", "beta", "rho"],
        ascending=True,
    )
    return ranked.iloc[0]


def _saving_pct(aco_km: float, nn_km: float) -> float:
    if nn_km <= 0:
        return 0.0
    return (nn_km - aco_km) / nn_km * 100.0


def _join_route(route: Sequence[str]) -> str:
    return " > ".join(route)
