"""ACO routing for the Ibrahimia waste-collection pipeline."""

from aco.aco_algorithm import DEFAULT_PARAMS, optimize_route
from aco.compare import compare_all_trucks, compare_aco_vs_nn
from aco.data_loader import load_distance_matrix, resolve_depot
from aco.integration import optimize_all_routes
from aco.nearest_neighbor import nearest_neighbor_route

__all__ = [
    "DEFAULT_PARAMS",
    "compare_aco_vs_nn",
    "compare_all_trucks",
    "load_distance_matrix",
    "nearest_neighbor_route",
    "optimize_all_routes",
    "optimize_route",
    "resolve_depot",
]
