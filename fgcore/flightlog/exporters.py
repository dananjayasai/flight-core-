"""Export a logged flight session out of SQLite into CSV, Excel, or plain text.

The SQLite database is the source of truth (see database.py); these are
one-shot conversions run on demand from the GUI's "Export" buttons, not
part of the live logging path.
"""

import csv
import sqlite3
from pathlib import Path

from openpyxl import Workbook

from fgcore.flightlog import database

EXPORT_COLUMNS = (
    "wall_time",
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
    "fuel_lbs",
    "on_ground",
    "turn_radius_ft",
)


def _rows_for_session(db_path: str | Path, session_id: int) -> list[sqlite3.Row]:
    conn = database.connect(db_path)
    try:
        return database.fetch_session_samples(conn, session_id)
    finally:
        conn.close()


def export_csv(db_path: str | Path, session_id: int, out_path: str | Path) -> int:
    rows = _rows_for_session(db_path, session_id)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(EXPORT_COLUMNS)
        for row in rows:
            writer.writerow(row[col] for col in EXPORT_COLUMNS)
    return len(rows)


def export_excel(db_path: str | Path, session_id: int, out_path: str | Path) -> int:
    rows = _rows_for_session(db_path, session_id)
    wb = Workbook()
    ws = wb.active
    ws.title = "Telemetry"
    ws.append(list(EXPORT_COLUMNS))
    for row in rows:
        ws.append([row[col] for col in EXPORT_COLUMNS])
    for column_cells in ws.columns:
        max_len = max(len(str(cell.value)) for cell in column_cells)
        ws.column_dimensions[column_cells[0].column_letter].width = max(10, max_len + 2)
    wb.save(str(out_path))
    return len(rows)


def export_text(db_path: str | Path, session_id: int, out_path: str | Path) -> int:
    rows = _rows_for_session(db_path, session_id)
    widths = {col: len(col) for col in EXPORT_COLUMNS}
    for row in rows:
        for col in EXPORT_COLUMNS:
            widths[col] = max(widths[col], len(str(row[col])))

    def format_row(values) -> str:
        return "  ".join(str(v).ljust(widths[col]) for col, v in zip(EXPORT_COLUMNS, values))

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(format_row(EXPORT_COLUMNS) + "\n")
        f.write("  ".join("-" * widths[col] for col in EXPORT_COLUMNS) + "\n")
        for row in rows:
            f.write(format_row(row[col] for col in EXPORT_COLUMNS) + "\n")
    return len(rows)
