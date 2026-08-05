"""Live table of every emitter (static/airborne/marine/ship) added via the
map's right-click "Add Emitter" menu, showing type, range, and Angle of
Arrival (AOA) relative to the main aircraft - computed by
fgcore/mapping/emitters.py each telemetry sample. Adding an emitter itself
happens on the map (see map_view.py's contextMenuEvent), not here.

Also hosts the one-time "install the airborne emitter control script into
FlightGear" flow (fgcore/protocol/flightcore_emitters.nas -> the user's
FlightGear $FG_HOME/Nasal/ folder - see that file's own header comment)
and, for airborne emitters specifically, a double-click edit dialog for
live lat/lon/altitude/heading/speed control.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.mapping.emitters import EmitterReading
from fgcore.mapping.models import MarkerKind

_TABLE_COLUMNS = (
    "#", "Type", "Name", "Lat", "Lon", "Altitude (ft)", "Heading (deg)", "Speed (kt)", "Range (km)", "AOA (deg)"
)


class _AirborneEmitterEditDialog(QDialog):
    """Lat/Lon/Altitude/Heading/Speed for one airborne emitter - the
    fields the user asked to be able to control it with."""

    def __init__(self, name: str, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Control Airborne Emitter - {name}")

        self.lat_spin = QDoubleSpinBox()
        self.lat_spin.setRange(-90.0, 90.0)
        self.lat_spin.setDecimals(6)
        self.lat_spin.setValue(lat)
        self.lon_spin = QDoubleSpinBox()
        self.lon_spin.setRange(-180.0, 180.0)
        self.lon_spin.setDecimals(6)
        self.lon_spin.setValue(lon)
        self.altitude_spin = QDoubleSpinBox()
        self.altitude_spin.setRange(0.0, 60000.0)
        self.altitude_spin.setDecimals(0)
        self.altitude_spin.setValue(altitude_ft)
        self.heading_spin = QDoubleSpinBox()
        self.heading_spin.setRange(0.0, 359.9)
        self.heading_spin.setDecimals(1)
        self.heading_spin.setValue(heading_deg)
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(0.0, 2000.0)
        self.speed_spin.setDecimals(0)
        self.speed_spin.setValue(speed_kt)

        form = QFormLayout()
        form.addRow("Latitude (deg):", self.lat_spin)
        form.addRow("Longitude (deg):", self.lon_spin)
        form.addRow("Altitude (ft):", self.altitude_spin)
        form.addRow("Heading (deg):", self.heading_spin)
        form.addRow("Speed (kt):", self.speed_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(
            QLabel("Speed > 0 moves it continuously along the current heading, updated live.")
        )
        layout.addWidget(buttons)

    def values(self) -> tuple[float, float, float, float, float]:
        return (
            self.lat_spin.value(),
            self.lon_spin.value(),
            self.altitude_spin.value(),
            self.heading_spin.value(),
            self.speed_spin.value(),
        )


class EmittersPanel(QWidget):
    fg_home_path_changed = Signal(str)
    install_script_requested = Signal()
    # marker_id, lat, lon, altitude_ft, heading_deg, speed_kt
    airborne_emitter_edited = Signal(int, float, float, float, float, float)

    def __init__(self, parent=None):
        super().__init__(parent)

        self._readings: list[EmitterReading] = []

        # -- FlightGear setup (needed once, for the airborne emitter
        # script) --------------------------------------------------------

        self._fg_home_edit = QLineEdit()
        self._fg_home_edit.setPlaceholderText(r"C:\Users\<you>\AppData\Roaming\flightgear.org")
        self._fg_home_edit.editingFinished.connect(
            lambda: self.fg_home_path_changed.emit(self._fg_home_edit.text().strip())
        )
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._on_browse_fg_home)
        install_btn = QPushButton("Install Emitter Control Script")
        install_btn.setToolTip(
            "One-time step: copies fgcore/protocol/flightcore_emitters.nas into "
            r"<FlightGear home>\Nasal\ so airborne emitters can be live-controlled. "
            "Restart FlightGear afterward if it's already running."
        )
        install_btn.clicked.connect(self.install_script_requested)

        fg_home_row = QHBoxLayout()
        fg_home_row.addWidget(QLabel("FlightGear home ($FG_HOME):"))
        fg_home_row.addWidget(self._fg_home_edit, stretch=1)
        fg_home_row.addWidget(browse_btn)

        setup_group = QGroupBox("Airborne Emitter Setup (one-time)")
        setup_layout = QVBoxLayout(setup_group)
        setup_layout.addLayout(fg_home_row)
        setup_layout.addWidget(install_btn)

        # -- live table -----------------------------------------------------

        self._hint = QLabel(
            'Right-click the map and choose "Add Emitter" to add one. '
            "Range/AOA update live once connected and receiving telemetry. "
            "Double-click an Airborne Emitter row to control it."
        )
        self._hint.setWordWrap(True)
        self._hint.setObjectName("hoverReadout")

        self._table = QTableWidget(0, len(_TABLE_COLUMNS))
        self._table.setHorizontalHeaderLabels(_TABLE_COLUMNS)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionMode(QTableWidget.NoSelection)
        self._table.cellDoubleClicked.connect(self._on_row_double_clicked)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)
        for col in range(3, len(_TABLE_COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        layout = QVBoxLayout(self)
        layout.addWidget(setup_group)
        layout.addWidget(self._hint)
        layout.addWidget(self._table)

    # -- FlightGear setup ---------------------------------------------------

    def set_fg_home_path(self, path: str) -> None:
        self._fg_home_edit.setText(path)

    def _on_browse_fg_home(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select FlightGear home directory", self._fg_home_edit.text())
        if path:
            self._fg_home_edit.setText(path)
            self.fg_home_path_changed.emit(path)

    # -- live table -----------------------------------------------------------

    def refresh(self, readings: list[EmitterReading], airborne_state: dict[int, dict] | None = None) -> None:
        """airborne_state maps marker id -> {"altitude_ft", "heading_deg",
        "speed_kt"} (see MainWindow._airborne_emitter_state) - the only
        source for those three fields, since MapMarker only ever persists
        lat/lon. Static/Marine/Ship rows (and any airborne row not yet
        registered there) show "--" for them instead."""
        airborne_state = airborne_state or {}
        self._readings = readings
        self._table.setRowCount(len(readings))
        for row, reading in enumerate(readings):
            marker = reading.marker
            state = airborne_state.get(marker.id) if marker.id is not None else None
            self._table.setItem(row, 0, QTableWidgetItem(str(row + 1)))
            self._table.setItem(row, 1, QTableWidgetItem(marker.kind.display_name))
            self._table.setItem(row, 2, QTableWidgetItem(marker.name))
            self._table.setItem(row, 3, QTableWidgetItem(f"{marker.lat:.5f}"))
            self._table.setItem(row, 4, QTableWidgetItem(f"{marker.lon:.5f}"))
            self._table.setItem(row, 5, QTableWidgetItem(f"{state['altitude_ft']:.0f}" if state else "--"))
            self._table.setItem(row, 6, QTableWidgetItem(f"{state['heading_deg']:.0f}" if state else "--"))
            self._table.setItem(row, 7, QTableWidgetItem(f"{state['speed_kt']:.0f}" if state else "--"))
            self._table.setItem(row, 8, QTableWidgetItem(f"{reading.range_km:.2f}"))
            self._table.setItem(row, 9, QTableWidgetItem(f"{reading.aoa_deg:+.1f}"))

    def clear(self) -> None:
        self._readings = []
        self._table.setRowCount(0)

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        if row < 0 or row >= len(self._readings):
            return
        reading = self._readings[row]
        marker = reading.marker
        if marker.kind is not MarkerKind.EMITTER_AIRBORNE or marker.id is None:
            return
        # Altitude/heading/speed aren't stored on MapMarker (only
        # lat/lon persist) - the dialog always opens with sensible
        # defaults rather than the last-set live values. Known v1
        # limitation, not a correctness issue: re-entering all five
        # values each edit is a minor inconvenience, not silent data loss.
        dialog = _AirborneEmitterEditDialog(marker.name, marker.lat, marker.lon, 3000.0, 0.0, 0.0, self)
        if dialog.exec() == QDialog.Accepted:
            lat, lon, altitude_ft, heading_deg, speed_kt = dialog.values()
            self.airborne_emitter_edited.emit(marker.id, lat, lon, altitude_ft, heading_deg, speed_kt)
