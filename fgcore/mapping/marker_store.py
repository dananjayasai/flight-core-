"""Persists map markers (waypoints/destinations/ships/boats/emitters) to the
same SQLite database used for flight logging, so they survive app restarts.

Session 56, REAL BUG found by inspection (user report: one airborne
emitter's update latency measured 3000-4000ms, plus "logging as to be
faster... no data missing"): every single method here used to open a
BRAND NEW sqlite3 connection, run database.connect()'s full schema-creation
script (CREATE TABLE IF NOT EXISTS x6 plus indexes) AND its migration
check (two PRAGMA table_info queries), do the actual one-row read/write,
then close the connection again - for EVERY call. update_position() is on
a genuinely hot path: MainWindow._on_airborne_emitter_tick calls it once
per ACTIVE AIRBORNE EMITTER, every 250ms (4Hz) - with several emitters
moving at once that's several full open+schema+migrate+write+commit+close
cycles, back to back, EVERY tick, all synchronously on the GUI thread
(this class has never been thread-safe/used off the main thread). That's
real, measurable disk I/O and SQL-script-reparsing cost repeated needlessly
thousands of times a minute, blocking the very same GUI thread that also
needs to: drain the UDP telemetry receiver's queued signals (a stall here
delays telemetry processing, and badly enough for long enough risks the
OS UDP receive buffer actually overflowing and silently dropping packets
- exactly the "no data missing" ask), and submit new telnet commands
promptly (a stall here is indistinguishable from - and stacks with - the
telnet-side queueing bottleneck command_timed's own batch() fix in
autopilot/controller.py addresses separately).

Fixed by opening exactly ONE connection, once, and reusing it for this
store's entire lifetime - the same "open once, keep it" approach
fgcore/flightlog/logger.py's background writer already uses for its own
connection, just applied here too. Every method now does only the one
real SQL statement it actually needs, no schema/migration re-run, no
open/close pair, every call. MarkerStore is only ever used from the GUI
thread (MainWindow owns the one instance) - sqlite3's default
check_same_thread=True is intentionally left as-is, which is exactly
right for that: it would raise loudly if this were ever accidentally
called from a different thread, instead of silently corrupting shared
state.
"""

from pathlib import Path

from fgcore.flightlog import database
from fgcore.mapping.models import MapMarker, MarkerKind


class MarkerStore:
    def __init__(self, db_path: str | Path):
        self._db_path = db_path
        self._conn = database.connect(db_path)

    def load_all(self) -> list[MapMarker]:
        rows = database.list_markers(self._conn)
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
        marker_id = database.insert_marker(
            self._conn, marker.kind.value, marker.name, marker.lat, marker.lon, marker.range_km
        )
        marker.id = marker_id
        return marker

    def add_many(self, markers: list[MapMarker]) -> None:
        database.insert_markers(
            self._conn,
            [(m.kind.value, m.name, m.lat, m.lon, m.range_km) for m in markers],
        )

    def update_position(self, marker_id: int, lat: float, lon: float) -> None:
        database.update_marker(self._conn, marker_id, lat, lon)

    def remove(self, marker_id: int) -> None:
        database.delete_marker(self._conn, marker_id)

    def remove_all(self) -> None:
        database.delete_all_markers(self._conn)

    def close(self) -> None:
        self._conn.close()
