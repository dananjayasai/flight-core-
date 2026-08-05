"""Loads the bundled major-airports list for use as preloaded map markers
when testing without real FlightGear data.

fgcore/data/major_airports.csv is generated offline by
scripts/build_airport_list.py from FlightGear's own apt.dat airport
database - see that script for how the list is filtered.
"""

import csv
from pathlib import Path

from fgcore.mapping.models import MapMarker, MarkerKind

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "major_airports.csv"


def load_major_airports() -> list[MapMarker]:
    if not CSV_PATH.exists():
        return []
    with open(CSV_PATH, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [
            MapMarker(
                kind=MarkerKind.AIRPORT,
                name=f"{row['icao']} {row['name']}",
                lat=float(row["lat"]),
                lon=float(row["lon"]),
            )
            for row in reader
        ]
