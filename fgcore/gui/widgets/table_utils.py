"""Shared in-place QTableWidgetItem update helper.

Several live tables in this app (EmittersPanel's main/Active Routes/
Cross-Reference tables, PatternsPanel's Active Patterns table) are
rebuilt on every telemetry tick or airborne-emitter tick (up to 10Hz).
Calling QTableWidgetItem(...) fresh for every cell of every row on each
tick would mean 8 rows x 13 columns allocating 104 new items every call,
10 times a second - a real cost that scales with refresh rate and row
count. set_cell updates a cell's text/background in place instead - a
no-op when the displayed value hasn't actually changed - so a table can
be refreshed as often as needed without that scaling problem. Factored
out here so every table needing this shares the exact same logic instead
of risking multiple copies drifting apart.
"""

from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QTreeWidgetItem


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


def set_tree_cell(
    item: QTreeWidgetItem, col: int, text: str, bg_rgb: tuple[int, int, int] | None = None,
) -> None:
    """set_cell for a QTreeWidget row: rewrites the text and background of
    one column only when they differ from what is shown, so a refresh that
    changes nothing costs no repaint."""
    if item.text(col) != text:
        item.setText(col, text)
    if bg_rgb is not None:
        color = QColor(*bg_rgb)
        if item.background(col).color() != color:
            item.setBackground(col, QBrush(color))
            item.setForeground(col, readable_text_color(bg_rgb))
    elif item.background(col) != QBrush():
        item.setBackground(col, QBrush())
        item.setForeground(col, QBrush())
