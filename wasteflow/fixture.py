"""Explicitly selected test fixture. Its quantities and roads are synthetic."""
from .models import Area, AreaDemand, Dataset, DirectedMatrix, GISData, PlanningDemand, Provenance, Truck

SOURCE = Provenance("fixture", "Hand-calculated two-area test fixture", "Synthetic distances and demand")


def directed_fixture() -> tuple[Dataset, PlanningDemand, GISData]:
    dataset = Dataset(
        tuple(Area(area, f"Fixture {area}", 1, 1.0, kg, "synthetic", SOURCE.source)
              for area, kg in (("A1", 12.0), ("A2", 4.0))),
        (Truck("T1", 10.0, 2.0, 17.0, True, "Active"),),
        (), SOURCE,
    )
    demand = PlanningDemand("fixture", tuple(AreaDemand(a.area_id, a.reference_kg_per_day) for a in dataset.areas), SOURCE)
    matrix = DirectedMatrix(("TRANSFER", "A1", "A2"),
                            ((0.0, 3.0, 5.0), (5.0, 0.0, 2.0), (4.0, 6.0, 0.0)), SOURCE)
    return dataset, demand, GISData(matrix)
