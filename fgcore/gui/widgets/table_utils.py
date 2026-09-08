"""Shared in-place QTableWidgetItem update helper (session 54).

Several live tables in this app (EmittersPanel's main/Active Routes/
Cross-Reference tables, PatternsPanel's Active Patterns table) are rebuilt
from scratch on every telemetry tick or airborne-emitter tick (up to
10Hz) by calling QTableWidgetItem(...) fresh for every cell of every row,
regardless of whether anything actually changed - a real, measured
performance problem reported by the user ("with approximately 8
emitters: scrolling becomes slow... controls respond with noticeable
delay"): 8 rows x 13 columns is 104 new QTableWidgetItem allocations
every call, 10 times a second. set_cell updates a cell's text/background
in place instead - a no-op when the displayed value hasn't actually
changed - so every one of those tables can be refreshed as often as
needed without the cost scaling with refresh rate the way full teardown/
rebuild did. Factored out once here (rather than kept as a private copy
in emitters_panel.py, which is where it was first written) so every
table that needs this fix shares the exact same logic instead of risking
two copies quietly drifting apart.
"""

from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem


def readable_text_color(rgb: tuple[int, int, int]) -> QColor:
    """Black or white, whichever contrasts better against rgb - standard
    relative-luminance threshold, used so a colored badge/cell's own text
    stays legible regardless of how bright/dark that color happens to
    be."""
    r, g, b = rgb
    luminance = 0.299 * r + 0.587 * g + 0.114 * b
    return QColor(20, 20, 20) if luminance > 140 else QColor(245, 245, 245)


def set_cell(table: QTableWidget, row: int, col: int, text: str, bg_rgb: tuple[int, int, int] | None = None) -> None:
    """Updates one cell in place instead of replacing its QTableWidgetItem
    every call - see this module's own docstring for the performance
    problem this fixes. Only touches .setText()/.setBackground() when the
    new value actually differs from what's already displayed -
    QTableWidgetItem has no cheap way to ask "would this change
    anything", so the comparison happens here instead."""
    item = table.item(row, col)
    if item is None:
        item = QTableWidgetItem(text)
        table.setItem(row, col, item)
    elif item.text() != text:
        item.setText(text)
    if bg_rgb is not None:
        color = QColor(*bg_rgb)
        if item.background().color() != color:
            item.setBackground(QBrush(color))
            item.setForeground(readable_text_color(bg_rgb))
    elif item.background() != QBrush():
        item.setBackground(QBrush())
        item.setForeground(QBrush())
