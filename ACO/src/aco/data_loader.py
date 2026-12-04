"""Load Person 2's road-distance matrix.

This is the only ACO module that knows Person 2's file layout. The optimiser
receives a square DataFrame labelled by node id and never inspects the file.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from aco.route_utils import validate_distance_matrix

# Person 2 exports a directed shortest-path matrix. The depot column is TRANSFER
# (Moharam Bek transfer station). See Person2_GIS_Starter docs/gis_methodology.md.
DEFAULT_MATRIX_CANDIDATES = (
    Path("Person2_GIS_Starter") / "Person2_GIS_Starter" / "outputs" / "distance_matrix.csv",
    Path("data") / "distance_matrix.csv",
)

_DEPOT_ALIASES = (
    "transfer",
    "transfer_station",
    "moharam_bek",
    "moharam bek",
    "moharam bek transfer station",
    "depot",
    "ts",
)

_ORIGIN_NAMES = {"origin", "origin_id", "from", "source", "node"}
_DEST_NAMES = {"destination", "destination_id", "to", "target"}
_DIST_NAMES = {"distance", "distance_km", "km", "length_km", "road_km"}


def resolve_depot(labels: list[str] | pd.Index) -> str:
    """Return the depot node id stored in the matrix.

    Person 2 labels the Moharam Bek transfer station ``TRANSFER``. Older notes
    also mention ``Transfer_Station`` and ``Moharam_Bek``, so those aliases are
    accepted. The label is returned unchanged.
    """
    cleaned = [str(label).strip() for label in labels]
    by_key = {label.casefold(): label for label in cleaned}
    for alias in _DEPOT_ALIASES:
        if alias in by_key:
            return by_key[alias]
    for label in cleaned:
        key = label.casefold()
        if "transfer" in key or "moharam" in key or key == "depot":
            return label
    raise ValueError(
        "Could not find the Moharam Bek depot in the distance matrix. "
        f"Labels={cleaned}."
    )


def as_distance_df(frame: pd.DataFrame) -> pd.DataFrame:
    """Convert a square or long table into a validated square distance DataFrame."""
    if not isinstance(frame, pd.DataFrame):
        raise ValueError("Distance data must be a pandas DataFrame.")
    table = frame.copy()
    table.columns = [str(column).strip() for column in table.columns]
    if _is_long_format(table):
        table = _long_to_square(table)
    else:
        table = _square_from_wide(table)
    return validate_distance_matrix(table)


def load_distance_matrix(path: str | Path | None = None) -> pd.DataFrame:
    """Read Person 2's matrix from CSV or Excel into a labelled square DataFrame.

    Wide layout: the first column is the origin id and the remaining columns are
    destination ids. Long layout: origin, destination, and distance columns.
    """
    matrix_path = _resolve_path(path)
    suffix = matrix_path.suffix.casefold()
    if suffix == ".csv":
        raw = pd.read_csv(matrix_path, encoding="utf-8-sig")
    elif suffix in {".xlsx", ".xls"}:
        raw = pd.read_excel(matrix_path)
    else:
        raise ValueError(
            f"Unsupported distance-matrix file {matrix_path.name}. Use .csv or .xlsx."
        )
    matrix = as_distance_df(raw)
    resolve_depot(list(matrix.index))
    return matrix


def _resolve_path(path: str | Path | None) -> Path:
    if path is not None:
        candidate = Path(path)
        if not candidate.is_file():
            raise ValueError(f"Distance matrix file not found: {candidate}.")
        return candidate

    root = Path(__file__).resolve().parents[2]
    for relative in DEFAULT_MATRIX_CANDIDATES:
        candidate = root / relative
        if candidate.is_file():
            return candidate
    raise ValueError(
        "Distance matrix file not found. Pass path= to load_distance_matrix() "
        "or place Person 2's distance_matrix.csv in the project."
    )


def _is_long_format(frame: pd.DataFrame) -> bool:
    names = {column.casefold() for column in frame.columns}
    has_origin = bool(names & _ORIGIN_NAMES)
    has_dest = bool(names & _DEST_NAMES)
    has_dist = bool(names & _DIST_NAMES)
    if has_origin and has_dest and has_dist:
        return True
    # A wide matrix has the origin id as a column plus one column per node.
    first = frame.columns[0]
    other = [column for column in frame.columns if column != first]
    if first.casefold() in _ORIGIN_NAMES and len(other) >= 2:
        return False
    return False


def _square_from_wide(frame: pd.DataFrame) -> pd.DataFrame:
    table = frame.copy()
    first = table.columns[0]
    if first.casefold() in _ORIGIN_NAMES or table[first].dtype == object:
        origins = table[first].map(lambda value: str(value).strip())
        if origins.duplicated().any():
            raise ValueError("Wide distance matrix has duplicate origin ids.")
        table = table.drop(columns=[first])
        table.index = origins
    table.index = table.index.map(lambda value: str(value).strip())
    return table


def _long_to_square(frame: pd.DataFrame) -> pd.DataFrame:
    columns = {column.casefold(): column for column in frame.columns}
    origin_col = _first_present(columns, _ORIGIN_NAMES)
    dest_col = _first_present(columns, _DEST_NAMES)
    dist_col = _first_present(columns, _DIST_NAMES)
    if origin_col is None or dest_col is None or dist_col is None:
        raise ValueError(
            "Long distance matrix must have origin, destination, and distance columns."
        )
    origins = frame[origin_col].map(lambda value: str(value).strip())
    destinations = frame[dest_col].map(lambda value: str(value).strip())
    distances = pd.to_numeric(frame[dist_col], errors="coerce")
    nodes = list(dict.fromkeys([*origins.tolist(), *destinations.tolist()]))
    square = pd.DataFrame(index=nodes, columns=nodes, dtype=float)
    for origin, destination, distance in zip(origins, destinations, distances):
        square.loc[origin, destination] = distance
    missing = square.isna().stack()
    missing = missing[missing]
    if not missing.empty:
        sample = ", ".join(f"{a}->{b}" for a, b in list(missing.index)[:5])
        raise ValueError(f"Long distance matrix is missing pairs, for example: {sample}.")
    return square


def _first_present(columns: dict[str, str], names: set[str]) -> str | None:
    for name in names:
        if name in columns:
            return columns[name]
    return None
