"""Writes a table (a header row and text rows) to Excel (.xlsx, openpyxl, every value as text, columns
sized to their contents) or CSV (UTF-8, any other extension). Used by the Emitters panel's Export
Results button (E3 spec section 6)."""

import csv
from pathlib import Path

from openpyxl import Workbook


def write_table(path, headers: list[str], rows: list[list[str]]) -> None:
    """Writes headers then rows to path; .xlsx by extension, else CSV. Raises OSError on a write failure
    (the caller shows it)."""
    path = Path(path)
    if path.suffix.lower() == ".xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Results"
        ws.append(list(headers))
        for row in rows:
            ws.append(list(row))
        for column in ws.columns:
            width = max(len(str(cell.value or "")) for cell in column)
            ws.column_dimensions[column[0].column_letter].width = min(60, width + 2)
        wb.save(path)
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(rows)
