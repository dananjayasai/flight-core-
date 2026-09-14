"""SQLite schema and low-level access for flight logging.

This module is plain sqlite3 with no Qt dependency, kept separate from
logger.py (which wraps it in a background QThread writer) so the schema
and queries can be reasoned about/tested on their own.
"""

import sqlite3
from pathlib import Path

from fgcore.models.telemetry import FIELD_ORDER, TelemetrySample

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    started_at REAL NOT NULL,
    ended_at REAL
);

CREATE TABLE IF NOT EXISTS telemetry_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    wall_time REAL NOT NULL,
    sim_time_sec REAL,
    latitude_deg REAL,
    longitude_deg REAL,
    altitude_ft REAL,
    altitude_agl_ft REAL,
    airspeed_kt REAL,
    groundspeed_kt REAL,
    vertical_speed_fps REAL,
    heading_deg REAL,
    pitch_deg REAL,
    roll_deg REAL,
    throttle REAL,
    rpm REAL,
    fuel_lbs REAL,
    on_ground INTEGER,
    turn_radius_ft REAL
);

CREATE INDEX IF NOT EXISTS idx_samples_session ON telemetry_samples(session_id);

CREATE TABLE IF NOT EXISTS emitter_samples (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    wall_time REAL NOT NULL,
    marker_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    altitude_ft REAL,
    heading_deg REAL,
    speed_kt REAL,
    bank_deg REAL,
    pitch_deg REAL,
    vertical_speed_fps REAL
);

CREATE INDEX IF NOT EXISTS idx_emitter_samples_session ON emitter_samples(session_id);

-- Session 60, user ask: "when the pattern started and stopped for each
-- emitters and SUT aswell it should be shown live and should be logged" -
-- until now a pattern's start/stop was only ever an ephemeral in-memory
-- moment (a statusBar toast, the Patterns tab's live Status column) with
-- no durable record of it at all; a completed session's log had no way to
-- answer "when did pattern X actually start/stop" after the fact.
-- marker_id is NULL for the SUT's own pattern (it has no marker); source_
-- name is always a human-readable label ("SUT (Main Aircraft)" or the
-- emitter's own name) so a reader never needs to cross-reference
-- marker_id just to know what this row is about.
CREATE TABLE IF NOT EXISTS pattern_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    wall_time REAL NOT NULL,
    marker_id INTEGER,
    source_name TEXT NOT NULL,
    pattern_kind TEXT NOT NULL,
    dims_text TEXT,
    event TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_pattern_events_session ON pattern_events(session_id);

CREATE TABLE IF NOT EXISTS map_markers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    range_km REAL
);

CREATE TABLE IF NOT EXISTS map_background (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    image_path TEXT NOT NULL,
    min_lat REAL NOT NULL,
    max_lat REAL NOT NULL,
    min_lon REAL NOT NULL,
    max_lon REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# turn_radius_ft is appended after the FIELD_ORDER columns rather than
# folded into FIELD_ORDER itself: FIELD_ORDER mirrors FlightGear's Generic
# Protocol chunk list 1:1 (see models/telemetry.py), and turn_radius_ft
# isn't part of that wire format - it's computed client-side.
_INSERT_SAMPLE_SQL = (
    "INSERT INTO telemetry_samples (session_id, wall_time, "
    + ", ".join(FIELD_ORDER)
    + ", turn_radius_ft) VALUES (?, ?, "
    + ", ".join("?" for _ in FIELD_ORDER)
    + ", ?)"
)


def connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    # Session 56, user ask: "logging as to be faster... no data missing".
    # SQLite's default rollback-journal mode fsyncs on every commit AND
    # blocks any reader for the duration of a writer's transaction - a
    # real cost with FlightLogger committing every ~1s/50 samples,
    # MarkerStore committing on every single airborne-emitter position
    # update (4Hz per active emitter - see that class's own module
    # docstring for the bigger fix alongside this one), and Replay reading
    # the same file back, all against the same on-disk file. WAL mode lets
    # writers append to a separate log file instead of rewriting pages in
    # place, so readers (Replay) are never blocked by a live writer
    # (Logging) and vice versa, and commits are cheaper (no full fsync of
    # the main database file each time). synchronous=NORMAL is the
    # standard, still crash-safe pairing WAL mode is documented for
    # (https://www.sqlite.org/pragma.html#pragma_synchronous) - a NORMAL
    # commit can't corrupt the database on a crash, it can only (in the
    # rare case of an OS-level crash, not just an app crash) lose the very
    # last few not-yet-checkpointed commits, an acceptable tradeoff for
    # map markers/telemetry logs versus the FULL fsync-per-commit cost
    # DELETE mode's stronger guarantee otherwise pays on every single
    # write. One-time PRAGMAs - safe to re-run on every connect(), and
    # journal_mode=WAL persists in the database file itself once set.
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA_SQL)
    _migrate(conn)
    conn.commit()
    return conn


def _migrate(conn: sqlite3.Connection) -> None:
    """Adds columns introduced after a database may already have been
    created, since CREATE TABLE IF NOT EXISTS doesn't alter an existing
    table's columns."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(telemetry_samples)")}
    if "turn_radius_ft" not in columns:
        conn.execute("ALTER TABLE telemetry_samples ADD COLUMN turn_radius_ft REAL")
    # bank_deg (session 33, user ask: airborne emitters "should be like
    # real aircraft... roll... should also be shown and logged") -
    # fgcore.mapping.emitters.compute_bank_deg's coordinated-turn bank
    # angle, 0 for a straight leg or a non-airborne emitter kind.
    emitter_columns = {row[1] for row in conn.execute("PRAGMA table_info(emitter_samples)")}
    if "bank_deg" not in emitter_columns:
        conn.execute("ALTER TABLE emitter_samples ADD COLUMN bank_deg REAL")
    # pitch_deg (session 62, user ask: "see how sut is giving data i want
    # it to be realistic like that for emitters") -
    # fgcore.mapping.emitters.compute_pitch_deg's genuinely-derived climb/
    # descent pitch angle, 0 for level flight or a non-airborne emitter
    # kind - was hardcoded 0.0 everywhere and never even had a column to
    # log a real value into before this.
    if "pitch_deg" not in emitter_columns:
        conn.execute("ALTER TABLE emitter_samples ADD COLUMN pitch_deg REAL")
    # vertical_speed_fps (session 63 follow-up, user ask: "is the data
    # logger updated accordingly" - pitch_deg's OWN source value
    # (step_altitude_ft_toward's real climb/descent rate) was being
    # derived every tick but never itself logged, unlike the SUT's own
    # vertical_speed_fps which telemetry_samples has always recorded -
    # a real, if narrow, gap this closes for parity between the two.
    if "vertical_speed_fps" not in emitter_columns:
        conn.execute("ALTER TABLE emitter_samples ADD COLUMN vertical_speed_fps REAL")


def start_session(conn: sqlite3.Connection, name: str, started_at: float) -> int:
    cur = conn.execute(
        "INSERT INTO sessions (name, started_at, ended_at) VALUES (?, ?, NULL)",
        (name, started_at),
    )
    conn.commit()
    return cur.lastrowid


def end_session(conn: sqlite3.Connection, session_id: int, ended_at: float) -> None:
    conn.execute(
        "UPDATE sessions SET ended_at = ? WHERE id = ?", (ended_at, session_id)
    )
    conn.commit()


def insert_samples(
    conn: sqlite3.Connection, session_id: int, samples: list[TelemetrySample]
) -> None:
    if not samples:
        return
    rows = [
        (
            session_id,
            sample.received_at,
            *(getattr(sample, field) for field in FIELD_ORDER),
            sample.turn_radius_ft,
        )
        for sample in samples
    ]
    conn.executemany(_INSERT_SAMPLE_SQL, rows)
    conn.commit()


def list_sessions(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, name, started_at, ended_at FROM sessions ORDER BY started_at DESC"
    ).fetchall()


def fetch_session_samples(conn: sqlite3.Connection, session_id: int) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT * FROM telemetry_samples WHERE session_id = ? ORDER BY wall_time",
        (session_id,),
    ).fetchall()


def insert_emitter_samples(
    conn: sqlite3.Connection,
    session_id: int,
    rows: list[tuple[float, int, str, str, float, float, float, float, float, float, float, float]],
) -> None:
    """rows: (wall_time, marker_id, kind, name, lat, lon, altitude_ft,
    heading_deg, speed_kt, bank_deg, pitch_deg, vertical_speed_fps)
    tuples - one snapshot per currently-placed emitter, logged
    periodically (MainWindow._log_emitter_snapshot) alongside ordinary
    telemetry so a later Replay can show "everything that was there", not
    just the main aircraft's own path. bank_deg added session 33;
    pitch_deg/vertical_speed_fps added session 62/63 - see this table's
    own schema comment/_migrate for existing databases created before
    any of these."""
    if not rows:
        return
    conn.executemany(
        "INSERT INTO emitter_samples (session_id, wall_time, marker_id, kind, name, "
        "lat, lon, altitude_ft, heading_deg, speed_kt, bank_deg, pitch_deg, vertical_speed_fps) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(session_id, *row) for row in rows],
    )
    conn.commit()


def fetch_session_emitter_samples(conn: sqlite3.Connection, session_id: int) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT * FROM emitter_samples WHERE session_id = ? ORDER BY marker_id, wall_time",
        (session_id,),
    ).fetchall()


def insert_pattern_event(
    conn: sqlite3.Connection,
    session_id: int,
    wall_time: float,
    marker_id: int | None,
    source_name: str,
    pattern_kind: str,
    dims_text: str | None,
    event: str,
) -> None:
    """One row per pattern start/stop (session 60) - written immediately,
    not buffered like insert_samples/insert_emitter_samples, since these
    are rare (a handful per session, not 4-50Hz) and each one matters on
    its own - there is no benefit to batching them and a real cost to
    delaying one (a crash between "started" and the next flush would lose
    it)."""
    conn.execute(
        "INSERT INTO pattern_events (session_id, wall_time, marker_id, source_name, pattern_kind, dims_text, event) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (session_id, wall_time, marker_id, source_name, pattern_kind, dims_text, event),
    )
    conn.commit()


def fetch_session_pattern_events(conn: sqlite3.Connection, session_id: int) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT * FROM pattern_events WHERE session_id = ? ORDER BY wall_time",
        (session_id,),
    ).fetchall()


def insert_marker(
    conn: sqlite3.Connection, kind: str, name: str, lat: float, lon: float, range_km: float | None
) -> int:
    cur = conn.execute(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km) VALUES (?, ?, ?, ?, ?)",
        (kind, name, lat, lon, range_km),
    )
    conn.commit()
    return cur.lastrowid


def insert_markers(
    conn: sqlite3.Connection, rows: list[tuple[str, str, float, float, float | None]]
) -> None:
    """Bulk insert of (kind, name, lat, lon, range_km) tuples in one transaction.

    Used for preloading thousands of airport markers at once - insert_marker()'s
    per-call commit() would mean thousands of individual transactions.
    """
    if not rows:
        return
    conn.executemany(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km) VALUES (?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()


def update_marker(conn: sqlite3.Connection, marker_id: int, lat: float, lon: float) -> None:
    conn.execute("UPDATE map_markers SET lat = ?, lon = ? WHERE id = ?", (lat, lon, marker_id))
    conn.commit()


def delete_marker(conn: sqlite3.Connection, marker_id: int) -> None:
    conn.execute("DELETE FROM map_markers WHERE id = ?", (marker_id,))
    conn.commit()


def delete_all_markers(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM map_markers")
    conn.commit()


def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, kind, name, lat, lon, range_km FROM map_markers ORDER BY id"
    ).fetchall()


def get_map_background(conn: sqlite3.Connection) -> sqlite3.Row | None:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT image_path, min_lat, max_lat, min_lon, max_lon FROM map_background WHERE id = 1"
    ).fetchone()


def set_map_background(
    conn: sqlite3.Connection,
    image_path: str,
    min_lat: float,
    max_lat: float,
    min_lon: float,
    max_lon: float,
) -> None:
    conn.execute(
        """
        INSERT INTO map_background (id, image_path, min_lat, max_lat, min_lon, max_lon)
        VALUES (1, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            image_path = excluded.image_path,
            min_lat = excluded.min_lat,
            max_lat = excluded.max_lat,
            min_lon = excluded.min_lon,
            max_lon = excluded.max_lon
        """,
        (image_path, min_lat, max_lat, min_lon, max_lon),
    )
    conn.commit()


def clear_map_background(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM map_background WHERE id = 1")
    conn.commit()


def get_setting(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
    return row[0] if row is not None else None


def set_setting(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()
