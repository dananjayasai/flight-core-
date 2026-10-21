"""Export a logged flight session out of SQLite into CSV, Excel, or plain text.

The SQLite database is the source of truth (see database.py); these are
one-shot conversions run on demand from the GUI's "Export" buttons, not
part of the live logging path. Every format exports three logical groups
of data, all drawn from tables the live logging path already populates
(telemetry_samples/emitter_samples's roll_deg/turn_radius_ft/bank_deg,
pattern_events):

1. The main telemetry table/sheet.
2. An "Emitters" sheet/section, so airborne-emitter samples (logged
   alongside the SUT's own telemetry) are actually exported somewhere,
   not just captured in the database.
3. A "Turn Analysis" sheet/section - the SUT and emitter rows filtered
   down to only the moments something was actually turning (SUT:
   turn_radius_ft is not null, i.e. already exceeds telemetry.py's own
   |roll| >= 1 degree threshold; emitters: bank_to_turn_radius_km returns a
   value, its own >= 0.05 degree threshold) and reshaped into one shared
   column set (source/time/lat/lon/heading/roll/pitch/speed/turn radius)
   so the SUT's own turns and every emitter's turns can be scanned/compared
   in one place instead of hunting through the full-flight main sheet for
   the interesting parts.

Excel genuinely supports multiple named sheets, so it gets the full
multi-sheet treatment (Telemetry, one sheet per emitter, Pattern Events,
Turn Analysis). CSV/plain text are single-table formats, so rather than
dropping the emitter/turn/pattern data or cramming unrelated column sets
into one file, each writes its own companion file (<name>_emitter_*.csv,
<name>_turns.csv, <name>_patterns.csv) alongside the main one, so the same
data is available as separate files instead of separate sheets. What was
actually written is surfaced back through ExportResult so the GUI can
tell the user exactly what got produced.
"""

import csv
import re
import sqlite3
from dataclasses import dataclass, field
from itertools import groupby
from pathlib import Path

from openpyxl import Workbook

from fgcore.flightlog import database
from fgcore.mapping.emitters import bank_to_turn_radius_ft, bank_to_turn_radius_km

# Deliberately narrower than the telemetry_samples schema: wall_time,
# fuel_lbs, and on_ground are omitted from the exported report's column
# set, NOT from the underlying schema/live logging path (database.py,
# logger.py) - wall_time there is what session Replay's own time-based
# playback is built on (see ReplayTransportBar/MainWindow's replay tick),
# so removing it from the database would break replay entirely. sim_time_
# sec already gives every exported row its own time reference, so
# wall_time adds little for a human reading the report; fuel_lbs/
# on_ground are rarely relevant to the turn/pattern analysis this export
# exists for. All three fields are still recorded and still fully
# available (e.g. via the Property Tree panel or a direct look at the
# session's own .sqlite3 file) - only the exported report is decluttered.
EXPORT_COLUMNS = (
    "sim_time_sec",
    "latitude_deg",
    "longitude_deg",
    "altitude_ft",
    "altitude_agl_ft",
    "airspeed_kt",
    "groundspeed_kt",
    "vertical_speed_fps",
    "heading_deg",
    "pitch_deg",
    "roll_deg",
    "throttle",
    "rpm",
    "turn_radius_ft",
)

EMITTER_EXPORT_COLUMNS = (
    "wall_time", "marker_id", "kind", "name", "lat", "lon", "altitude_ft", "heading_deg", "speed_kt", "bank_deg",
    "pitch_deg", "vertical_speed_fps",
)

# Shared schema for the Turn Analysis sheet/file - one row per SUT or
# emitter sample where something was actually turning, "source" naming
# which one ("SUT (Main Aircraft)" or the emitter's own name). pitch_deg
# is a genuinely derived value for both sources (see
# fgcore.mapping.emitters.compute_pitch_deg's own docstring). Both
# turn_radius_km and turn_radius_ft are always present (in km/ft
# respectively) for both sources - the SUT's own native turn_radius_ft
# needs no conversion; an emitter's is derived via bank_to_turn_radius_ft,
# the exact same source bank_to_turn_radius_km already uses for the km
# column, so the two units can never drift apart from each other.
TURN_ANALYSIS_COLUMNS = (
    "source", "wall_time", "latitude_deg", "longitude_deg", "altitude_ft",
    "heading_deg", "roll_deg", "pitch_deg", "speed_kt", "turn_radius_km", "turn_radius_ft",
)

# Export-side column set for the sheet/file that surfaces pattern_events
# rows; see database.py's pattern_events table comment for how those rows
# get written (main_window.py's log_pattern_event call sites).
PATTERN_EVENT_COLUMNS = (
    "wall_time", "source_name", "marker_id", "pattern_kind", "dims_text", "event",
)

_FT_TO_KM = 0.0003048

# Excel sheet names: max 31 chars, and these characters are outright
# rejected by openpyxl (mirrors Excel's own sheet-naming rules).
_SHEET_NAME_FORBIDDEN = re.compile(r"[\[\]:*?/\\]")


def _safe_sheet_name(name: str) -> str:
    return _SHEET_NAME_FORBIDDEN.sub("_", name)[:31]


def _safe_filename_part(name: str) -> str:
    """Sanitizes an emitter name for use inside a companion CSV/text
    filename (Windows forbids <>:"/\\|?* in filenames) - same spirit as
    _safe_sheet_name, different, stricter character set.

    Emitter names are free text (map_panel.py's "Add Emitter" dialog has
    no setMaxLength), and this name flows straight into
    "<stem>_emitter_<id>_<name><suffix>". Truncating well under Windows'
    ~255-character path component limit keeps an unusually long name from
    pushing the whole filename past that limit and making open() raise
    OSError partway through a CSV/text export; the marker_id already
    prefixed onto every such filename keeps two truncated-to-the-same-text
    names from colliding."""
    return (re.sub(r'[<>:"/\\|?*]', "_", name).strip() or "emitter")[:80]


def _rows_by_marker(emitter_rows: list[sqlite3.Row]) -> list[tuple[int, str, list[sqlite3.Row]]]:
    """Groups emitter_rows (already ORDER BY marker_id, wall_time - see
    fetch_session_emitter_samples) into one (marker_id, name, rows) entry
    per distinct emitter, in first-appearance order - the shared "which
    rows belong to which emitter" logic export_excel/export_csv/
    export_text all need to log each emitter individually, kept in one
    place so the three formats can't drift on it. Uses each emitter's
    LATEST logged name (a rename mid-session should label the sheet/file
    by what it was actually called, not stale)."""
    groups = []
    for marker_id, rows_iter in groupby(emitter_rows, key=lambda r: r["marker_id"]):
        rows = list(rows_iter)
        groups.append((marker_id, rows[-1]["name"], rows))
    return groups


def _pattern_event_rows_for_session(db_path: str | Path, session_id: int) -> list[sqlite3.Row]:
    conn = database.connect(db_path)
    try:
        return database.fetch_session_pattern_events(conn, session_id)
    finally:
        conn.close()


def _pattern_event_rows_by_source(pattern_rows: list[sqlite3.Row]) -> list[tuple[str, list[sqlite3.Row]]]:
    """Groups pattern_rows (fetch_session_pattern_events' own ORDER BY
    wall_time - every source's started/stopped events interleaved by
    when they happened) by source_name (SUT first, then each emitter in
    first-appearance order) instead of one shared, time-sorted table -
    same per-source treatment _turn_analysis_rows_by_source already
    gives Turn Analysis, applied here since Pattern Events had been the
    one export left mixing every source's rows together with only a
    column (not a section/sheet) telling them apart."""
    order: list[str] = []
    grouped: dict[str, list[sqlite3.Row]] = {}
    for row in pattern_rows:
        source = row["source_name"]
        if source not in grouped:
            grouped[source] = []
            order.append(source)
        grouped[source].append(row)
    if "SUT (Main Aircraft)" in order:
        order.remove("SUT (Main Aircraft)")
        order.insert(0, "SUT (Main Aircraft)")
    return [(source, grouped[source]) for source in order]


@dataclass
class ExportResult:
    """What actually got written - primary_count is the main file's own
    row count (kept as a plain int too so existing callers that only cared
    about "how many samples" don't need to change); the rest describe the
    companion data CSV/text split into separate files (Excel folded them
    into extra sheets of the same primary file instead, so those stay 0/
    empty for an excel export)."""

    primary_count: int
    emitter_count: int = 0
    turn_count: int = 0
    pattern_event_count: int = 0
    extra_files: list[str] = field(default_factory=list)


def _rows_for_session(db_path: str | Path, session_id: int) -> list[sqlite3.Row]:
    conn = database.connect(db_path)
    try:
        return database.fetch_session_samples(conn, session_id)
    finally:
        conn.close()


def _emitter_rows_for_session(db_path: str | Path, session_id: int) -> list[sqlite3.Row]:
    conn = database.connect(db_path)
    try:
        return database.fetch_session_emitter_samples(conn, session_id)
    finally:
        conn.close()


def _turn_analysis_rows(
    telemetry_rows: list[sqlite3.Row], emitter_rows: list[sqlite3.Row]
) -> list[tuple]:
    """Builds TURN_ANALYSIS_COLUMNS-shaped rows from both tables' already-
    logged data, sorted by time - single source of truth for what "was
    this sample actually turning" means and how the two tables' different
    column sets fold into TURN_ANALYSIS_COLUMNS's shared shape, so
    export_excel/export_csv/export_text can't independently drift on
    either question."""
    rows = []
    for row in telemetry_rows:
        turn_radius_ft = row["turn_radius_ft"]
        if turn_radius_ft is None:
            continue
        rows.append((
            "SUT (Main Aircraft)", row["wall_time"], row["latitude_deg"], row["longitude_deg"],
            row["altitude_ft"], row["heading_deg"], row["roll_deg"], row["pitch_deg"],
            row["airspeed_kt"], turn_radius_ft * _FT_TO_KM, turn_radius_ft,
        ))
    for row in emitter_rows:
        turn_radius_km = bank_to_turn_radius_km(row["bank_deg"] or 0.0, row["speed_kt"] or 0.0)
        turn_radius_ft = bank_to_turn_radius_ft(row["bank_deg"] or 0.0, row["speed_kt"] or 0.0)
        if turn_radius_km is None:
            continue
        rows.append((
            # pitch_deg is a genuinely derived value (see
            # compute_pitch_deg's own docstring); it reads as None for a
            # row logged before the emitter_samples pitch_deg column
            # existed (see database.py's _migrate) - "unknown", not
            # fabricated as 0.
            #
            # Prefixed with marker_id (not just row["name"]) - two
            # emitters given the same display name would otherwise be
            # indistinguishable in this shared "source" column, same as
            # the per-emitter sheet naming below already guards against.
            f"E{row['marker_id']} {row['name']}", row["wall_time"], row["lat"], row["lon"],
            row["altitude_ft"], row["heading_deg"], row["bank_deg"], row["pitch_deg"],
            row["speed_kt"], turn_radius_km, turn_radius_ft,
        ))
    rows.sort(key=lambda r: r[1])  # wall_time
    return rows


def _turn_analysis_rows_by_source(
    telemetry_rows: list[sqlite3.Row], emitter_rows: list[sqlite3.Row]
) -> list[tuple[str, list[tuple]]]:
    """Same rows as _turn_analysis_rows, grouped by source (SUT first, then
    each emitter in first-appearance order) instead of merged into one
    wall_time-sorted list - for Excel's own per-source Turn Analysis tabs,
    where looking at one emitter's turns shouldn't mean scrolling past
    every other source's rows interleaved by time."""
    all_rows = _turn_analysis_rows(telemetry_rows, emitter_rows)
    order: list[str] = []
    grouped: dict[str, list[tuple]] = {}
    for row in all_rows:
        source = row[0]
        if source not in grouped:
            grouped[source] = []
            order.append(source)
        grouped[source].append(row)
    if "SUT (Main Aircraft)" in order:
        order.remove("SUT (Main Aircraft)")
        order.insert(0, "SUT (Main Aircraft)")
    return [(source, grouped[source]) for source in order]


def export_csv(db_path: str | Path, session_id: int, out_path: str | Path) -> ExportResult:
    rows = _rows_for_session(db_path, session_id)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(EXPORT_COLUMNS)
        for row in rows:
            writer.writerow(row[col] for col in EXPORT_COLUMNS)

    result = ExportResult(primary_count=len(rows))
    emitter_rows = _emitter_rows_for_session(db_path, session_id)
    out_path = Path(out_path)
    # One companion file PER EMITTER, rather than a single combined
    # "_emitters.csv" mixing every emitter's rows together, matching the
    # per-emitter Excel sheets below. marker_id is embedded in every
    # filename so two emitters can never collide even if
    # _safe_filename_part reduces two different names to the same
    # sanitized text.
    for marker_id, name, marker_rows in _rows_by_marker(emitter_rows):
        emitter_path = out_path.with_name(
            f"{out_path.stem}_emitter_{marker_id}_{_safe_filename_part(name)}{out_path.suffix}"
        )
        with open(emitter_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(EMITTER_EXPORT_COLUMNS)
            for row in marker_rows:
                writer.writerow(row[col] for col in EMITTER_EXPORT_COLUMNS)
        result.extra_files.append(str(emitter_path))
    result.emitter_count = len(emitter_rows)

    turn_rows = _turn_analysis_rows(rows, emitter_rows)
    if turn_rows:
        turns_path = out_path.with_name(f"{out_path.stem}_turns{out_path.suffix}")
        with open(turns_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(TURN_ANALYSIS_COLUMNS)
            writer.writerows(turn_rows)
        result.turn_count = len(turn_rows)
        result.extra_files.append(str(turns_path))

    pattern_rows = _pattern_event_rows_for_session(db_path, session_id)
    if pattern_rows:
        patterns_path = out_path.with_name(f"{out_path.stem}_patterns{out_path.suffix}")
        with open(patterns_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(PATTERN_EVENT_COLUMNS)
            # Grouped by source (SUT first, then each emitter) rather
            # than the raw wall_time order every source's rows actually
            # come back in - CSV has no sheets to split into the way
            # Excel's Pattern Events tabs do, so this is what "nothing
            # jumbled, in order" means for this format, same treatment
            # the Turn Analysis CSV companion just below already gets.
            for _source, source_rows in _pattern_event_rows_by_source(pattern_rows):
                for row in source_rows:
                    writer.writerow(row[col] for col in PATTERN_EVENT_COLUMNS)
        result.pattern_event_count = len(pattern_rows)
        result.extra_files.append(str(patterns_path))
    return result


def _autosize_columns(ws) -> None:
    for column_cells in ws.columns:
        max_len = max(len(str(cell.value)) for cell in column_cells)
        ws.column_dimensions[column_cells[0].column_letter].width = max(10, max_len + 2)


def export_excel(db_path: str | Path, session_id: int, out_path: str | Path) -> ExportResult:
    rows = _rows_for_session(db_path, session_id)
    emitter_rows = _emitter_rows_for_session(db_path, session_id)

    wb = Workbook()
    ws = wb.active
    ws.title = "Telemetry"
    ws.append(list(EXPORT_COLUMNS))
    for row in rows:
        ws.append([row[col] for col in EXPORT_COLUMNS])
    _autosize_columns(ws)

    # One sheet PER EMITTER, rather than a single "Emitters" sheet mixing
    # every emitter's rows together. Sheet name leads with the marker id
    # (Excel truncates/sanitizes long or odd-charactered emitter names via
    # _safe_sheet_name, so the id keeps each sheet unambiguous even if two
    # truncate to the same text).
    used_sheet_names: set[str] = set()
    for marker_id, name, marker_rows in _rows_by_marker(emitter_rows):
        sheet_name = _safe_sheet_name(f"E{marker_id} {name}")
        if sheet_name in used_sheet_names:
            sheet_name = _safe_sheet_name(f"E{marker_id}")
        used_sheet_names.add(sheet_name)
        emitter_ws = wb.create_sheet(sheet_name)
        emitter_ws.append(list(EMITTER_EXPORT_COLUMNS))
        for row in marker_rows:
            emitter_ws.append([row[col] for col in EMITTER_EXPORT_COLUMNS])
        _autosize_columns(emitter_ws)

    # One Pattern Events tab PER SOURCE (the SUT, then each emitter),
    # instead of a single "Pattern Events" sheet interleaving every
    # source's started/stopped rows by wall_time - same reasoning, same
    # column-dropping convention (source_name is redundant once the tab
    # name itself says which source it is) as the Turn Analysis tabs
    # just below.
    pattern_rows = _pattern_event_rows_for_session(db_path, session_id)
    if pattern_rows:
        patterns_columns = [c for c in PATTERN_EVENT_COLUMNS if c != "source_name"]
        used_pattern_sheet_names: set[str] = set()
        for source, source_rows in _pattern_event_rows_by_source(pattern_rows):
            sheet_name = _safe_sheet_name(f"Patterns {source}")
            if sheet_name in used_pattern_sheet_names:
                # Only reachable if two distinct sources' names truncate
                # to the same 31 characters - same fallback the Turn
                # Analysis tabs below use.
                sheet_name = _safe_sheet_name(f"Patterns {source}"[:27] + f" {len(used_pattern_sheet_names)}")
            used_pattern_sheet_names.add(sheet_name)
            patterns_ws = wb.create_sheet(sheet_name)
            patterns_ws.append(patterns_columns)
            for row in source_rows:
                patterns_ws.append([row[col] for col in patterns_columns])
            _autosize_columns(patterns_ws)

    # One Turn Analysis tab PER SOURCE (the SUT, then each emitter),
    # instead of a single "Turn Analysis" sheet interleaving every
    # source's rows by wall_time - a mess to read once more than one
    # emitter is turning. The shared "source" column is dropped from each
    # tab's own columns since the tab name already says which source it
    # is (TURN_ANALYSIS_COLUMNS[1:] skips it).
    turn_rows = _turn_analysis_rows(rows, emitter_rows)
    if turn_rows:
        used_turn_sheet_names: set[str] = set()
        for source, source_rows in _turn_analysis_rows_by_source(rows, emitter_rows):
            sheet_name = _safe_sheet_name(f"Turns {source}")
            if sheet_name in used_turn_sheet_names:
                # Only reachable if two distinct sources' names truncate to
                # the same 31 characters - fall back to a shorter, still-
                # unique name rather than silently overwriting one sheet.
                sheet_name = _safe_sheet_name(f"Turns {source}"[:27] + f" {len(used_turn_sheet_names)}")
            used_turn_sheet_names.add(sheet_name)
            turns_ws = wb.create_sheet(sheet_name)
            turns_ws.append(list(TURN_ANALYSIS_COLUMNS[1:]))
            for row in source_rows:
                turns_ws.append(list(row[1:]))
            _autosize_columns(turns_ws)

    wb.save(str(out_path))
    return ExportResult(
        primary_count=len(rows), emitter_count=len(emitter_rows), turn_count=len(turn_rows),
        pattern_event_count=len(pattern_rows),
    )


def export_text(db_path: str | Path, session_id: int, out_path: str | Path) -> ExportResult:
    rows = _rows_for_session(db_path, session_id)
    widths = {col: len(col) for col in EXPORT_COLUMNS}
    for row in rows:
        for col in EXPORT_COLUMNS:
            widths[col] = max(widths[col], len(str(row[col])))

    def format_row(values, cols, col_widths) -> str:
        return "  ".join(str(v).ljust(col_widths[c]) for c, v in zip(cols, values))

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(format_row(EXPORT_COLUMNS, EXPORT_COLUMNS, widths) + "\n")
        f.write("  ".join("-" * widths[col] for col in EXPORT_COLUMNS) + "\n")
        for row in rows:
            f.write(format_row((row[col] for col in EXPORT_COLUMNS), EXPORT_COLUMNS, widths) + "\n")

    result = ExportResult(primary_count=len(rows))
    emitter_rows = _emitter_rows_for_session(db_path, session_id)
    out_path = Path(out_path)
    # One companion file PER EMITTER, same treatment as export_csv/
    # export_excel above (see _rows_by_marker's own docstring).
    for marker_id, name, marker_rows in _rows_by_marker(emitter_rows):
        e_widths = {col: len(col) for col in EMITTER_EXPORT_COLUMNS}
        for row in marker_rows:
            for col in EMITTER_EXPORT_COLUMNS:
                e_widths[col] = max(e_widths[col], len(str(row[col])))
        emitter_path = out_path.with_name(
            f"{out_path.stem}_emitter_{marker_id}_{_safe_filename_part(name)}{out_path.suffix}"
        )
        with open(emitter_path, "w", encoding="utf-8") as f:
            f.write(format_row(EMITTER_EXPORT_COLUMNS, EMITTER_EXPORT_COLUMNS, e_widths) + "\n")
            f.write("  ".join("-" * e_widths[col] for col in EMITTER_EXPORT_COLUMNS) + "\n")
            for row in marker_rows:
                f.write(format_row((row[col] for col in EMITTER_EXPORT_COLUMNS), EMITTER_EXPORT_COLUMNS, e_widths) + "\n")
        result.extra_files.append(str(emitter_path))
    result.emitter_count = len(emitter_rows)

    turn_rows = _turn_analysis_rows(rows, emitter_rows)
    if turn_rows:
        t_widths = {col: len(col) for col in TURN_ANALYSIS_COLUMNS}
        str_turn_rows = [[("" if v is None else v) for v in r] for r in turn_rows]
        for row in str_turn_rows:
            for col, v in zip(TURN_ANALYSIS_COLUMNS, row):
                t_widths[col] = max(t_widths[col], len(str(v)))
        turns_path = out_path.with_name(f"{out_path.stem}_turns{out_path.suffix}")
        with open(turns_path, "w", encoding="utf-8") as f:
            f.write(format_row(TURN_ANALYSIS_COLUMNS, TURN_ANALYSIS_COLUMNS, t_widths) + "\n")
            f.write("  ".join("-" * t_widths[col] for col in TURN_ANALYSIS_COLUMNS) + "\n")
            for row in str_turn_rows:
                f.write(format_row(row, TURN_ANALYSIS_COLUMNS, t_widths) + "\n")
        result.turn_count = len(turn_rows)
        result.extra_files.append(str(turns_path))

    pattern_rows = _pattern_event_rows_for_session(db_path, session_id)
    if pattern_rows:
        # Grouped by source (SUT first, then each emitter) instead of
        # the raw wall_time order fetch_session_pattern_events returns -
        # same "nothing jumbled, in order" treatment the CSV companion
        # above gets; plain text has no sheets either, so row order is
        # the only lever this format has.
        pattern_rows = [row for _source, source_rows in _pattern_event_rows_by_source(pattern_rows) for row in source_rows]
        p_widths = {col: len(col) for col in PATTERN_EVENT_COLUMNS}
        str_pattern_rows = [
            ["" if row[col] is None else row[col] for col in PATTERN_EVENT_COLUMNS] for row in pattern_rows
        ]
        for row in str_pattern_rows:
            for col, v in zip(PATTERN_EVENT_COLUMNS, row):
                p_widths[col] = max(p_widths[col], len(str(v)))
        patterns_path = out_path.with_name(f"{out_path.stem}_patterns{out_path.suffix}")
        with open(patterns_path, "w", encoding="utf-8") as f:
            f.write(format_row(PATTERN_EVENT_COLUMNS, PATTERN_EVENT_COLUMNS, p_widths) + "\n")
            f.write("  ".join("-" * p_widths[col] for col in PATTERN_EVENT_COLUMNS) + "\n")
            for row in str_pattern_rows:
                f.write(format_row(row, PATTERN_EVENT_COLUMNS, p_widths) + "\n")
        result.pattern_event_count = len(pattern_rows)
        result.extra_files.append(str(patterns_path))
    return result
