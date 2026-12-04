"""Bounded search settings shared by planning and experiments."""
from dataclasses import dataclass, field
from math import isfinite
from typing import Literal

from .models import WasteFlowError

AssignmentMethod = Literal["ga", "round_robin"]
RouteMethod = Literal["aco", "nearest_neighbor"]


def bounded(value, low, high, name, *, integer=False):
    valid_type = type(value) is int if integer else type(value) in (int, float)
    if not valid_type or not low <= value <= high or not isfinite(value):
        raise WasteFlowError("invalid_parameter", f"{name} must be {'an integer' if integer else 'a number'} in [{low}, {high}].")


@dataclass(frozen=True, slots=True)
class GASettings:
    pop_size: int = 40
    generations: int = 80
    crossover_rate: float = .8
    mutation_rate: float = .15

    def __post_init__(self):
        bounded(self.pop_size, 2, 80, "GA pop_size", integer=True)
        bounded(self.generations, 1, 150, "GA generations", integer=True)
        bounded(self.crossover_rate, 0, 1, "GA crossover_rate")
        bounded(self.mutation_rate, 0, 1, "GA mutation_rate")


@dataclass(frozen=True, slots=True)
class ACOSettings:
    n_ants: int = 10
    n_iterations: int = 25
    alpha: float = 1.0
    beta: float = 2.0
    rho: float = .1
    patience: int = 10
    q: float = 1.0
    elitist_weight: float = 1.0

    def __post_init__(self):
        bounded(self.n_ants, 1, 30, "ACO n_ants", integer=True)
        bounded(self.n_iterations, 1, 60, "ACO n_iterations", integer=True)
        bounded(self.patience, 1, 60, "ACO patience", integer=True)
        for name in ("alpha", "beta", "elitist_weight"):
            bounded(getattr(self, name), 0, 5, f"ACO {name}")
        bounded(self.rho, 0, 1, "ACO rho")
        bounded(self.q, .01, 10, "ACO q")


@dataclass(frozen=True, slots=True)
class Algorithms:
    assignment: AssignmentMethod = "ga"
    routing: RouteMethod = "aco"
    ga: GASettings = field(default_factory=GASettings)
    aco: ACOSettings = field(default_factory=ACOSettings)

    def __post_init__(self):
        if self.assignment not in ("ga", "round_robin") or self.routing not in ("aco", "nearest_neighbor"):
            raise WasteFlowError("invalid_algorithm", "Choose GA or round robin and ACO or nearest neighbor.")
