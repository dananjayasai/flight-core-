"""Persists the user's custom map background image (path + geographic
bounds of its edges) to the same SQLite database used for flight
logging, so the loaded map survives app restarts."""

from dataclasses import dataclass
from pathlib import Path

from fgcore.flightlog import database


@dataclass
class MapBackground:
    image_path: str
    min_lat: float
    max_lat: float
    min_lon: float
    max_lon: float


class MapBackgroundStore:
    def __init__(self, db_path: str | Path):
        self._db_path = db_path

    def load(self) -> MapBackground | None:
        conn = database.connect(self._db_path)
        try:
            row = database.get_map_background(conn)
        finally:
            conn.close()
        if row is None:
            return None
        return MapBackground(
            image_path=row["image_path"],
            min_lat=row["min_lat"],
            max_lat=row["max_lat"],
            min_lon=row["min_lon"],
            max_lon=row["max_lon"],
        )

    def save(self, background: MapBackground) -> None:
        conn = database.connect(self._db_path)
        try:
            database.set_map_background(
                conn,
                background.image_path,
                background.min_lat,
                background.max_lat,
                background.min_lon,
                background.max_lon,
            )
        finally:
            conn.close()

    def clear(self) -> None:
        conn = database.connect(self._db_path)
        try:
            database.clear_map_background(conn)
        finally:
            conn.close()
