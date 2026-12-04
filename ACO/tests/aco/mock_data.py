"""Small asymmetric road matrices for unit tests. Not used in results or docs."""

from __future__ import annotations

import pandas as pd

# Nearest neighbour is suboptimal on this matrix.
# NN: DEPOT > A > C > B > DEPOT = 1 + 1 + 10 + 10 = 22
# Best: DEPOT > B > A > C > DEPOT = 2 + 1 + 1 + 1 = 5
NODES = ["DEPOT", "A", "B", "C"]
_ROWS = [
    # DEPOT, A, B, C
    [0, 1, 2, 10],
    [10, 0, 100, 1],
    [10, 1, 0, 1],
    [1, 10, 10, 0],
]


def mock_distance_matrix() -> pd.DataFrame:
    return pd.DataFrame(_ROWS, index=NODES, columns=NODES, dtype=float)


def mock_assignments() -> dict[str, list[str]]:
    return {"T1": ["A", "B", "C"], "T2": []}
