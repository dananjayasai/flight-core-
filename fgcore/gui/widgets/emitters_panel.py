"""Live table of every emitter (static/airborne/marine/ship) added via the
map's right-click "Add Emitter" menu, showing type, range, and Angle of
Arrival (AOA) relative to the main aircraft - computed by
fgcore/mapping/emitters.py each telemetry sample. Adding an emitter itself
happens on the map (see map_view.py's contextMenuEvent), not here - this
panel is read-only, purely a live readout.
"""

from PySide6.QtWidgets import QHeaderView, QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from fgcore.mapping.emitters import EmitterReading

_TABLE_COLUMNS = ("#", "Type", "Name", "Range (km)", "AOA (deg)")


class EmittersPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self._hint = QLabel(
            'Right-click the map and choose "Add Emitter" to add one. '
            "Range/AOA update live once connected and receiving telemetry."
        )
        self._hint.setWordWrap(True)
        self._hint.setObjectName("hoverReadout")

        self._table = QTableWidget(0, len(_TABLE_COLUMNS))
        self._table.setHorizontalHeaderLabels(_TABLE_COLUMNS)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionMode(QTableWidget.NoSelection)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.ResizeToContents)

        layout = QVBoxLayout(self)
        layout.addWidget(self._hint)
        layout.addWidget(self._table)

    def refresh(self, readings: list[EmitterReading]) -> None:
        self._table.setRowCount(len(readings))
        for row, reading in enumerate(readings):
            self._table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
            self._table.setItem(row, 1, QTableWidgetItem(reading.marker.kind.display_name))
            self._table.setItem(row, 2, QTableWidgetItem(reading.marker.name))
            self._table.setItem(row, 3, QTableWidgetItem(f"{reading.range_km:.2f}"))
            self._table.setItem(row, 4, QTableWidgetItem(f"{reading.aoa_deg:+.1f}"))

    def clear(self) -> None:
        self._table.setRowCount(0)
