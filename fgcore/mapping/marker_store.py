"""Persists map markers (waypoints/destinations/ships/boats/emitters) to the
same SQLite database used for flight logging, so they survive app restarts."""

from pathlib import Path

from fgcore.flightlog import database
from fgcore.mapping.models import MapMarker, MarkerKind


class MarkerStore:
    def __init__(self, db_path: str | Path):
        self._db_path = db_path

    def load_all(self) -> list[MapMarker]:
        conn = database.connect(self._db_path)
        try:
            rows = database.list_markers(conn)
        finally:
            conn.close()
        return [
            MapMarker(
                id=row["id"],
                kind=MarkerKind(row["kind"]),
                name=row["name"],
                lat=row["lat"],
                lon=row["lon"],
                range_km=row["range_km"],
            )
            for row in rows
        ]

    def add(self, marker: MapMarker) -> MapMarker:
        conn = database.connect(self._db_path)
        try:
            marker_id = database.insert_marker(
                conn, marker.kind.value, marker.name, marker.lat, marker.lon, marker.range_km
            )
        finally:
            conn.close()
        marker.id = marker_id
        return marker

    def add_many(self, markers: list[MapMarker]) -> None:
        conn = database.connect(self._db_path)
        try:
            database.insert_markers(
                conn,
                [(m.kind.value, m.name, m.lat, m.lon, m.range_km) for m in markers],
            )
        finally:
            conn.close()

    def update_position(self, marker_id: int, lat: float, lon: float) -> None:
        conn = database.connect(self._db_path)
        try:
            database.update_marker(conn, marker_id, lat, lon)
        finally:
            conn.close()

    def remove(self, marker_id: int) -> None:
        conn = database.connect(self._db_path)
        try:
            database.delete_marker(conn, marker_id)
        finally:
            conn.close()

    def remove_all(self) -> None:
        conn = database.connect(self._db_path)
        try:
            database.delete_all_markers(conn)
        finally:
            conn.close()
