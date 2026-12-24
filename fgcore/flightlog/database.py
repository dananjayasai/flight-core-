"""SQLite schema and low-level access for flight logging.

This module is plain sqlite3 with no Qt dependency, kept separate from
logger.py (which wraps it in a background QThread writer) so the schema
and queries can be reasoned about/tested on their own.
"""

import json
import sqlite3
import threading
from pathlib import Path

from fgcore.attachments.model import attachment_to_dict, legacy_attachments
from fgcore.mapping.models import MarkerKind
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

-- Durable record of each pattern start/stop, for both the SUT and airborne
-- emitters, so a completed session's log can answer "when did pattern X
-- actually start/stop" after the fact (the live UI only ever showed this
-- as an ephemeral statusBar toast / Patterns tab Status column).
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
    range_km REAL,
    mast_height_agl_m REAL
);

CREATE TABLE IF NOT EXISTS model_assignments (
    kind TEXT PRIMARY KEY,
    model_path TEXT NOT NULL,
    scale REAL NOT NULL DEFAULT 1.0,
    is_default INTEGER NOT NULL DEFAULT 1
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


# Held by connect() while it sets a database up. At start-up the flight
# logger's thread and the main window open the same file at the same moment.
# Unguarded, both could find a column missing and both add it ("duplicate
# column name"), or meet while a new file is switched to WAL ("database is
# locked"), and the loser failed to open the database at all.
# ponytail: covers the threads of one process, not two FlightCore processes
# starting at once; that would need a lock file or a retry here.
_setup_lock = threading.Lock()


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Opens the database and brings it up to date (pragmas, tables, missing
    columns), one thread at a time: a second caller waits, then finds
    everything already there. If the set-up fails the connection is closed
    and the error goes to the caller."""
    conn = sqlite3.connect(str(db_path))
    try:
        with _setup_lock:
            _set_up(conn)
    except BaseException:
        conn.close()
        raise
    return conn


def _set_up(conn: sqlite3.Connection) -> None:
    """The set-up connect() runs under its lock: the connection's pragmas,
    the tables a new database lacks, then the migrations."""
    # SQLite's default rollback-journal mode fsyncs on every commit AND
    # blocks any reader for the duration of a writer's transaction - a
    # real cost with FlightLogger committing every ~1s/50 samples,
    # MarkerStore committing on every single airborne-emitter position
    # update (4Hz per active emitter - see that class's own module
    # docstring for more), and Replay reading the same file back, all
    # against the same on-disk file. WAL mode lets writers append to a
    # separate log file instead of rewriting pages in place, so readers
    # (Replay) are never blocked by a live writer (Logging) and vice
    # versa, and commits are cheaper (no full fsync of the main database
    # file each time). synchronous=NORMAL is the standard, still
    # crash-safe pairing WAL mode is documented for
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


# The attachments table (docs/superpowers/specs/2026-12-10-attached-
# objects-c1-design.md, section 1.4). Created by _migrate rather than
# SCHEMA_SQL: its first creation is also the one-time trigger for
# converting the old flat radar/EOIR columns into attachment rows
# (_migrate_flat_columns_to_attachments). owner_marker_id NULL = the SUT.
# The foreign key documents the link; SQLite foreign keys are off on these
# connections, so delete_marker/delete_all_markers delete attachments
# explicitly. settings_json holds the "radar" or "sensor" object of
# fgcore.attachments.model.attachment_to_dict.
ATTACHMENTS_TABLE_SQL = """
CREATE TABLE attachments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_marker_id INTEGER REFERENCES map_markers(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    enabled INTEGER NOT NULL,
    settings_json TEXT NOT NULL
)
"""
_LEGACY_SUT_RADAR_KEY = "sut_radar_preset_id"
_LEGACY_SUT_RADAR_DEFAULT = "Fire-control radar"
_RF_COLUMNS = (
    "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us",
    "pri_us", "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
)

def _migrate(conn: sqlite3.Connection) -> None:
    """Adds columns introduced after a database may already have been
    created, since CREATE TABLE IF NOT EXISTS doesn't alter an existing
    table's columns."""
    columns = {row[1] for row in conn.execute("PRAGMA table_info(telemetry_samples)")}
    if "turn_radius_ft" not in columns:
        conn.execute("ALTER TABLE telemetry_samples ADD COLUMN turn_radius_ft REAL")
    # bank_deg: fgcore.mapping.emitters.compute_bank_deg's coordinated-turn
    # bank angle, 0 for a straight leg or a non-airborne emitter kind.
    emitter_columns = {row[1] for row in conn.execute("PRAGMA table_info(emitter_samples)")}
    if "bank_deg" not in emitter_columns:
        conn.execute("ALTER TABLE emitter_samples ADD COLUMN bank_deg REAL")
    # pitch_deg: fgcore.mapping.emitters.compute_pitch_deg's derived climb/
    # descent pitch angle, 0 for level flight or a non-airborne emitter kind.
    if "pitch_deg" not in emitter_columns:
        conn.execute("ALTER TABLE emitter_samples ADD COLUMN pitch_deg REAL")
    # vertical_speed_fps: the climb/descent rate that feeds pitch_deg
    # (step_altitude_ft_toward's real rate), logged here for parity with
    # the SUT's own vertical_speed_fps in telemetry_samples.
    if "vertical_speed_fps" not in emitter_columns:
        conn.execute("ALTER TABLE emitter_samples ADD COLUMN vertical_speed_fps REAL")
    # mast_height_agl_m: an emitter's antenna/mast height above ground -
    # needed for real line-of-sight math (Az-El horizon masks), which a
    # bare lat/lon/range_km can't support at all (every emitter would
    # otherwise implicitly sit at 0m AGL for LOS purposes).
    marker_columns = {row[1] for row in conn.execute("PRAGMA table_info(map_markers)")}
    if "mast_height_agl_m" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN mast_height_agl_m REAL")
    # description: free-text notes per object (sub-project D, the
    # Properties window's Basic > Description page). Rows from before it
    # existed hold NULL, which MarkerStore reads as "".
    if "description" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN description TEXT")
    # The ALTER TABLE columns below are kept so a pre-C1 database can be
    # migrated; no longer read or written outside
    # _migrate_flat_columns_to_attachments.
    # radar_preset_id/radar_preset_overrides: an emitter's detection-
    # engine configuration (fgcore.los.radar_presets) - None means no
    # detection modeling, same backward-compatible default as
    # mast_height_agl_m above. radar_preset_overrides is stored as a
    # JSON text blob (NULL when there are no overrides) rather than
    # separate columns per possible override field, since the override
    # set is open-ended and this avoids a schema migration every time a
    # new overridable field is added to RadarPreset.
    if "radar_preset_id" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN radar_preset_id TEXT")
    if "radar_preset_overrides" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN radar_preset_overrides TEXT")
    # eoir_sensor_preset_id: an emitter's EOIR (electro-optical/
    # infrared) sensor configuration (fgcore.los.eoir_presets) -
    # independent of radar_preset_id (a genuinely different detection
    # mechanism), same backward-compatible None default as the fields
    # above.
    if "eoir_sensor_preset_id" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN eoir_sensor_preset_id TEXT")
    # facing_deg/sector_width_deg: a Static/Marine/Ship emitter's own
    # facing direction and field-of-regard width (fgcore.mapping.geo.
    # bearing_within_sector) - None/omnidirectional is the same
    # backward-compatible default as every field above. Airborne never
    # sets either (it uses its own tracked heading_deg instead, carried
    # in MainWindow._airborne_emitter_state, not this table at all).
    if "facing_deg" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN facing_deg REAL")
    # viewshed: E3's 3D viewshed settings as one JSON text ({"on", "mode",
    # "height_m"}); NULL = off, so older databases load unchanged.
    if "viewshed" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN viewshed TEXT")
    # planned_route: an airborne emitter's planned route as one JSON text
    # (fgcore/mapping/planned_route.planned_route_to_dict), NULL = none.
    # altitude_msl_m: a Facility's fixed antenna altitude above sea level,
    # NULL = on the terrain plus the mast height (routes and positions,
    # docs/superpowers/specs/2026-12-23-routes-and-positions-design.md).
    if "planned_route" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN planned_route TEXT")
    if "altitude_msl_m" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN altitude_msl_m REAL")
    # graphics: the object's 2D/3D Graphics settings as one JSON text
    # (fgcore/mapping/object_graphics.graphics_to_dict), NULL = today's look.
    if "graphics" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN graphics TEXT")
    if "sector_width_deg" not in marker_columns:
        conn.execute("ALTER TABLE map_markers ADD COLUMN sector_width_deg REAL")
    # transmit_power_dbm/antenna_gain_dbi/frequency_mhz/pulse_width_us/
    # pri_us/receiver_bandwidth_mhz/noise_figure_db/system_losses_db: an
    # emitter's own real RF parameters for the link-budget detection path
    # (fgcore.los.detection.compute_detection_probability_from_rf) - None
    # is the same backward-compatible default as every field above (falls
    # back to the existing radar_k/reference-spec path). See
    # docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md.
    for rf_column in (
        "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us",
        "pri_us", "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
    ):
        if rf_column not in marker_columns:
            conn.execute(f"ALTER TABLE map_markers ADD COLUMN {rf_column} REAL")
    # radar_preset_id/eoir_preset_id on model_assignments: turns each
    # per-kind row into a Platform Profile - that kind's default radar
    # (fgcore.los.radar_presets) and EOIR sensor (fgcore.los.eoir_presets)
    # preset, pre-filled into AddEmitterDialog when an emitter of that kind
    # is placed. NULL = no default (the dialog's own "None" choice). See
    # docs/superpowers/specs/2026-11-17-platform-profiles-and-static-
    # emitter-model-design.md.
    profile_columns = {row[1] for row in conn.execute("PRAGMA table_info(model_assignments)")}
    for profile_column in ("radar_preset_id", "eoir_preset_id"):
        if profile_column not in profile_columns:
            conn.execute(f"ALTER TABLE model_assignments ADD COLUMN {profile_column} TEXT")
    # rcs_preset_id/ir_signature_preset_id on model_assignments: each
    # platform type's own radar cross-section and IR signature, the target
    # side of "SUT radar/sensor detects this platform" (attached objects
    # C1). NULL = that type's default (platform_profiles.DEFAULT_SIGNATURES).
    for signature_column in ("rcs_preset_id", "ir_signature_preset_id"):
        if signature_column not in profile_columns:
            conn.execute(f"ALTER TABLE model_assignments ADD COLUMN {signature_column} TEXT")
    has_attachments = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'attachments'"
    ).fetchone()
    if not has_attachments:
        # CREATE TABLE and every migration INSERT run in one explicit
        # transaction, so the migration either happens completely or not
        # at all. SQLite rolls back DDL too: if anything fails part-way
        # (a locked database, a full disk), rollback() removes the new
        # table along with its rows, and the next start sees no table and
        # runs the migration again. Without this, the table would commit
        # on its own and an empty table would mark the migration as done.
        # Any transaction Python's sqlite3 opened implicitly before this
        # point is committed first, because BEGIN inside an open
        # transaction raises an error.
        if conn.in_transaction:
            conn.commit()
        conn.execute("BEGIN")
        try:
            conn.execute(ATTACHMENTS_TABLE_SQL)
            _migrate_flat_columns_to_attachments(conn)
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
    # body_mask: the attachment's E3 Az-El body mask as JSON text
    # (body_mask_to_dict), NULL = none. Added to databases from before E3.
    if "body_mask" not in {row[1] for row in conn.execute("PRAGMA table_info(attachments)")}:
        conn.execute("ALTER TABLE attachments ADD COLUMN body_mask TEXT")
        conn.commit()


def _attachment_settings_json(attachment) -> str:
    """The settings_json column value: the "radar" or "sensor" object of
    attachment_to_dict."""
    data = attachment_to_dict(attachment)
    return json.dumps(data["radar"] if "radar" in data else data["sensor"])


def _migrate_flat_columns_to_attachments(conn: sqlite3.Connection) -> None:
    """One-time conversion, run when the attachments table is first
    created. Every emitter marker's radar preset (with its RF values,
    facing and sector) and EOIR preset become Radar 1 / Sensor 1 through
    fgcore.attachments.model.legacy_attachments, which makes them behave
    exactly as before. The SUT's radar (the sut_radar_preset_id setting,
    or its default when unset) becomes the SUT's Radar 1. Old columns are
    left in place (SQLite can't drop them cleanly) and are no longer read
    once the app stops using them. Columns are read by position, because
    another caller may have set this connection's row_factory. An
    Aircraft's facing/sector columns are not carried into its Radar 1
    (legacy_attachments' airborne flag), because the old code never
    applied them to Aircraft. _migrate runs this inside the same
    transaction as the CREATE TABLE."""
    rows = conn.execute(
        "SELECT id, radar_preset_id, eoir_sensor_preset_id, facing_deg, sector_width_deg, "
        + ", ".join(_RF_COLUMNS)
        + ", kind FROM map_markers WHERE kind LIKE 'emitter_%' ORDER BY id"
    ).fetchall()
    for row in rows:
        rf_values = tuple(row[5:13])
        rf = dict(zip(_RF_COLUMNS, rf_values)) if rf_values[0] is not None else None
        airborne = row[13] == MarkerKind.EMITTER_AIRBORNE.value
        for position, attachment in enumerate(
            legacy_attachments(row[1], row[2], row[3], row[4], rf, airborne=airborne)
        ):
            conn.execute(
                "INSERT INTO attachments (owner_marker_id, position, type, name, enabled, settings_json) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (row[0], position, attachment.type.value, attachment.name, 1, _attachment_settings_json(attachment)),
            )
    sut_row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (_LEGACY_SUT_RADAR_KEY,)).fetchone()
    sut_preset = sut_row[0] if sut_row is not None and sut_row[0] else _LEGACY_SUT_RADAR_DEFAULT
    for position, attachment in enumerate(legacy_attachments(sut_preset, None, None, None, None)):
        conn.execute(
            "INSERT INTO attachments (owner_marker_id, position, type, name, enabled, settings_json) "
            "VALUES (NULL, ?, ?, ?, ?, ?)",
            (position, attachment.type.value, attachment.name, 1, _attachment_settings_json(attachment)),
        )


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


def delete_session(conn: sqlite3.Connection, session_id: int) -> None:
    """Removes a session and every row that references it (telemetry_
    samples/emitter_samples/pattern_events) - there is no ON DELETE
    CASCADE on these tables' session_id foreign keys, so each must be
    cleared explicitly or they'd be left as permanent orphans. A
    nonexistent session_id is a safe no-op (each DELETE simply matches
    zero rows), matching delete_marker's own style below."""
    conn.execute("DELETE FROM telemetry_samples WHERE session_id = ?", (session_id,))
    conn.execute("DELETE FROM emitter_samples WHERE session_id = ?", (session_id,))
    conn.execute("DELETE FROM pattern_events WHERE session_id = ?", (session_id,))
    conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
    conn.commit()


def delete_sessions_except_latest(conn: sqlite3.Connection, keep_count: int) -> None:
    """Deletes every session except the keep_count most recently started
    ones - the "Delete all except the last N" shortcut. Reuses
    delete_session per row (not a bulk DELETE) so the same explicit
    related-table cleanup happens for each one; session counts here are
    small enough (dozens, not millions) that the per-row overhead is
    irrelevant."""
    rows = conn.execute(
        "SELECT id FROM sessions ORDER BY started_at DESC LIMIT -1 OFFSET ?",
        (keep_count,),
    ).fetchall()
    for row in rows:
        delete_session(conn, row[0])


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
    just the main aircraft's own path. See _migrate for how these columns
    are added to databases created before they existed."""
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
    """One row per pattern start/stop - written immediately, not buffered
    like insert_samples/insert_emitter_samples, since these are rare (a
    handful per session, not 4-50Hz) and each one matters on its own -
    there is no benefit to batching them and a real cost to delaying one
    (a crash between "started" and the next flush would lose it)."""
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
    conn: sqlite3.Connection,
    kind: str,
    name: str,
    lat: float,
    lon: float,
    range_km: float | None,
    mast_height_agl_m: float | None = None,
    facing_deg: float | None = None,
    description: str = "",
    viewshed: str | None = None,
    planned_route: str | None = None,
    altitude_msl_m: float | None = None,
    graphics: str | None = None,
) -> int:
    cur = conn.execute(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m, facing_deg, description, "
        "viewshed, planned_route, altitude_msl_m, graphics) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (kind, name, lat, lon, range_km, mast_height_agl_m, facing_deg, description, viewshed, planned_route,
         altitude_msl_m, graphics),
    )
    conn.commit()
    return cur.lastrowid


def insert_markers(
    conn: sqlite3.Connection, rows: list[tuple[str, str, float, float, float | None, float | None]]
) -> None:
    """Bulk insert of (kind, name, lat, lon, range_km, mast_height_agl_m)
    tuples in one transaction.

    Used for preloading thousands of airport markers at once - insert_marker()'s
    per-call commit() would mean thousands of individual transactions.
    """
    if not rows:
        return
    conn.executemany(
        "INSERT INTO map_markers (kind, name, lat, lon, range_km, mast_height_agl_m) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()


def update_marker(conn: sqlite3.Connection, marker_id: int, lat: float, lon: float) -> None:
    conn.execute("UPDATE map_markers SET lat = ?, lon = ? WHERE id = ?", (lat, lon, marker_id))
    conn.commit()


# Columns the Properties window may change on an existing marker. kind is
# deliberately not here: changing an object's kind would change which
# FlightGear model/slot it owns, so a different kind means delete + insert.
EDITABLE_MARKER_COLUMNS = frozenset({
    "name", "lat", "lon", "range_km", "mast_height_agl_m", "facing_deg", "description", "viewshed",
    "planned_route", "altitude_msl_m", "graphics",
})


def update_marker_fields(conn: sqlite3.Connection, marker_id: int, fields: dict) -> None:
    """Updates any of EDITABLE_MARKER_COLUMNS on one marker in one statement
    (Object Browser Rename, Properties window Apply). Raises ValueError for a
    column outside EDITABLE_MARKER_COLUMNS: the column names go into the
    SQL text, so only the fixed allow-list may ever reach it."""
    unknown = set(fields) - EDITABLE_MARKER_COLUMNS
    if unknown:
        raise ValueError(f"not editable marker columns: {sorted(unknown)}")
    if not fields:
        return
    values = dict(fields)
    columns = sorted(values)
    assignments = ", ".join(f"{column} = ?" for column in columns)
    conn.execute(
        f"UPDATE map_markers SET {assignments} WHERE id = ?",
        [values[column] for column in columns] + [marker_id],
    )
    conn.commit()


def update_markers_batch(conn: sqlite3.Connection, updates: list[tuple[int, float, float]]) -> None:
    """Persists many markers' positions in ONE transaction (one commit),
    instead of the N separate commits calling update_marker() once per
    marker would do. A commit is a real, if usually small, synchronous
    write - on a hot per-tick path covering several emitters at once, N
    separate commits both costs more overall and gives N separate chances
    for one of them to land on a slow moment (e.g. a WAL checkpoint) and
    stall the caller, instead of just one.

    updates: (marker_id, lat, lon) tuples."""
    if not updates:
        return
    conn.executemany(
        "UPDATE map_markers SET lat = ?, lon = ? WHERE id = ?",
        [(lat, lon, marker_id) for marker_id, lat, lon in updates],
    )
    conn.commit()


def delete_marker(conn: sqlite3.Connection, marker_id: int) -> None:
    """Deletes one marker and the attachments it owns (explicitly: foreign
    keys are off on this connection, so ON DELETE CASCADE does nothing)."""
    conn.execute("DELETE FROM attachments WHERE owner_marker_id = ?", (marker_id,))
    conn.execute("DELETE FROM map_markers WHERE id = ?", (marker_id,))
    conn.commit()


def delete_all_markers(conn: sqlite3.Connection) -> None:
    """Deletes every marker and every platform's attachments. The SUT's
    attachments (owner_marker_id NULL) stay: the SUT isn't a marker."""
    conn.execute("DELETE FROM attachments WHERE owner_marker_id IS NOT NULL")
    conn.execute("DELETE FROM map_markers")
    conn.commit()


def list_attachments(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Every attachment, the SUT's first (NULL owner), then by owner,
    position and id."""
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, owner_marker_id, position, type, name, enabled, settings_json, body_mask FROM attachments "
        "ORDER BY owner_marker_id IS NOT NULL, owner_marker_id, position, id"
    ).fetchall()


def insert_attachment(
    conn: sqlite3.Connection, owner_marker_id: int | None, position: int, type_value: str, name: str,
    enabled: bool, settings_json: str, body_mask: str | None = None,
) -> int:
    """Adds one attachment row (body_mask: JSON text or None) and returns its id."""
    cur = conn.execute(
        "INSERT INTO attachments (owner_marker_id, position, type, name, enabled, settings_json, body_mask) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (owner_marker_id, position, type_value, name, int(enabled), settings_json, body_mask),
    )
    conn.commit()
    return cur.lastrowid


def update_attachment(conn: sqlite3.Connection, attachment_id: int, name: str, enabled: bool, settings_json: str,
                      body_mask: str | None = None) -> None:
    """Rewrites one attachment's name, on/off state, settings and body mask JSON (None = no mask)."""
    conn.execute(
        "UPDATE attachments SET name = ?, enabled = ?, settings_json = ?, body_mask = ? WHERE id = ?",
        (name, int(enabled), settings_json, body_mask, attachment_id),
    )
    conn.commit()


def update_attachments(conn: sqlite3.Connection, rows: list[tuple]) -> None:
    """Rewrites several attachments' name, on/off state and settings in
    one transaction. rows holds (attachment id, name, enabled,
    settings_json, body_mask JSON text or None) tuples. Either every row is written, or - if any
    UPDATE raises - the transaction is rolled back so none is, and the
    error is re-raised. An open implicit transaction is committed first,
    because BEGIN inside a transaction raises an error. Used by an
    Antenna rename (the antenna and every radar linked to it) and by the
    link repairs after a delete or a scenario load."""
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN")
    try:
        for attachment_id, name, enabled, settings_json, body_mask in rows:
            conn.execute(
                "UPDATE attachments SET name = ?, enabled = ?, settings_json = ?, body_mask = ? WHERE id = ?",
                (name, int(enabled), settings_json, body_mask, attachment_id),
            )
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


def delete_attachment(conn: sqlite3.Connection, attachment_id: int) -> None:
    """Deletes one attachment row."""
    conn.execute("DELETE FROM attachments WHERE id = ?", (attachment_id,))
    conn.commit()


def delete_attachments_for_owner(conn: sqlite3.Connection, owner_marker_id: int | None) -> None:
    """Deletes every attachment of one owner; None = the SUT's."""
    if owner_marker_id is None:
        conn.execute("DELETE FROM attachments WHERE owner_marker_id IS NULL")
    else:
        conn.execute("DELETE FROM attachments WHERE owner_marker_id = ?", (owner_marker_id,))
    conn.commit()


def list_markers(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT id, kind, name, lat, lon, range_km, mast_height_agl_m, "
        "facing_deg, description, viewshed, planned_route, altitude_msl_m, graphics FROM map_markers ORDER BY id"
    ).fetchall()


def upsert_model_assignment(
    conn: sqlite3.Connection, kind: str, model_path: str, scale: float, is_default: bool,
    radar_preset_id: str | None = None, eoir_preset_id: str | None = None,
    rcs_preset_id: str | None = None, ir_signature_preset_id: str | None = None,
) -> None:
    """Inserts a new model_assignments row, or updates the existing one for
    this kind - a kind always has at most one row (PRIMARY KEY), so this
    is the only write path callers need (no separate insert/update).
    radar_preset_id/eoir_preset_id are that kind's Platform Profile preset
    defaults (see _migrate's comment on these two columns);
    rcs_preset_id/ir_signature_preset_id are its target signatures."""
    conn.execute(
        "INSERT INTO model_assignments (kind, model_path, scale, is_default, radar_preset_id, eoir_preset_id, "
        "rcs_preset_id, ir_signature_preset_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(kind) DO UPDATE SET model_path = excluded.model_path, "
        "scale = excluded.scale, is_default = excluded.is_default, "
        "radar_preset_id = excluded.radar_preset_id, eoir_preset_id = excluded.eoir_preset_id, "
        "rcs_preset_id = excluded.rcs_preset_id, ir_signature_preset_id = excluded.ir_signature_preset_id",
        (kind, model_path, scale, int(is_default), radar_preset_id, eoir_preset_id,
         rcs_preset_id, ir_signature_preset_id),
    )
    conn.commit()


def list_model_assignments(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    conn.row_factory = sqlite3.Row
    return conn.execute(
        "SELECT kind, model_path, scale, is_default, radar_preset_id, eoir_preset_id, "
        "rcs_preset_id, ir_signature_preset_id "
        "FROM model_assignments ORDER BY kind"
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
