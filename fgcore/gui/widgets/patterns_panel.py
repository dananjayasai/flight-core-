"""Dedicated "Patterns" section (session 15) for authoring the three preset
airborne-emitter flight patterns - Circle, Racetrack, Figure-8 - from
custom lat/long, rather than needing to first place an emitter on the map,
open its control dialog, and click "Generate..." (fgcore/gui/widgets/
emitters_panel.py's _PatternGeneratorDialog, still there for editing an
existing emitter's route in place).

Each pattern kind gets its own always-visible card showing exactly the
dimensions that define its shape - height (altitude), length, diameter -
per the user's own ask, rather than one generic form that hides the
other two kinds' fields in a QStackedWidget. "Start Pattern" creates a
brand-new airborne emitter at the given center and immediately flies the
generated route - one click instead of the previous three-step flow.

Live data for patterns started here isn't tracked separately from ordinary
airborne-emitter routes - MainWindow tags the same _airborne_emitter_state
entry with the pattern kind/dimensions used to create it (see
MainWindow._on_pattern_start_requested) and this panel's live table is fed
every tick alongside EmittersPanel's Active Routes table, so a pattern
shows its own progress independently of any other pattern or manually
driven emitter.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

_LIVE_COLUMNS = (
    "Name", "Pattern", "Center", "Altitude (ft)", "Dimensions", "Speed (kt)", "Waypoint", "Distance to Next (km)",
)


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


class _PatternCard(QGroupBox):
    """One pattern kind's always-visible dimension form. dimension_fields is
    an ordered list of (params_key, label, spinbox) specific to this kind -
    Circle gets just Diameter, Racetrack gets Length/Diameter/Orientation,
    Figure-8 gets Loop Diameter/Orientation - added to the shared
    center/altitude/speed/repeat fields every kind needs. params_key is a
    stable snake_case dict key (not the display label, which is free text
    that shouldn't double as an identifier) read back by MainWindow's
    pattern handler to build the matching generate_*_waypoints() call."""

    start_requested = Signal(str, dict)  # kind, params

    def __init__(self, title: str, kind: str, dimension_fields: list[tuple[str, str, QDoubleSpinBox]], parent=None):
        super().__init__(title, parent)
        self._kind = kind
        self._dimension_fields = dimension_fields

        self.center_lat_spin = _spin(-90.0, 90.0, 6, 0.0)
        self.center_lon_spin = _spin(-180.0, 180.0, 6, 0.0)
        use_aircraft_btn = QPushButton("Use Aircraft Position")
        use_aircraft_btn.setToolTip("Fill the center from the main aircraft's current position, if connected.")
        use_aircraft_btn.clicked.connect(self._request_aircraft_position)

        self.altitude_spin = _spin(0.0, 60000.0, 0, 3000.0)
        self.speed_spin = _spin(0.0, 2000.0, 0, 80.0)
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(0, 1)
        self.repeat_spin.setValue(1)
        self.repeat_spin.setToolTip("1 = repeat the pattern indefinitely, 0 = fly it once and stop.")

        form = QFormLayout()
        center_row = QHBoxLayout()
        center_row.addWidget(self.center_lat_spin)
        center_row.addWidget(self.center_lon_spin)
        center_row.addWidget(use_aircraft_btn)
        form.addRow("Center lat/lon (deg):", center_row)
        form.addRow("Height / altitude (ft):", self.altitude_spin)
        for _key, label, spin in dimension_fields:
            form.addRow(label, spin)
        form.addRow("Speed (kt):", self.speed_spin)
        form.addRow("Repeat:", self.repeat_spin)

        start_btn = QPushButton(f"Start {title} Pattern Here")
        start_btn.setObjectName("primaryButton")
        start_btn.clicked.connect(self._on_start_clicked)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(start_btn)

        # Filled in by set_position_provider() - kept as a plain callable
        # rather than a Qt signal round-trip since it's a synchronous "give
        # me the latest value" query, not an event.
        self._position_provider = None

    def set_position_provider(self, provider) -> None:
        self._position_provider = provider

    def _request_aircraft_position(self) -> None:
        if self._position_provider is None:
            return
        position = self._position_provider()
        if position is None:
            return
        lat, lon = position
        self.center_lat_spin.setValue(lat)
        self.center_lon_spin.setValue(lon)

    def _on_start_clicked(self) -> None:
        params = {
            "center_lat": self.center_lat_spin.value(),
            "center_lon": self.center_lon_spin.value(),
            "altitude_ft": self.altitude_spin.value(),
            "speed_kt": self.speed_spin.value(),
            "repeat": bool(self.repeat_spin.value()),
        }
        for key, _label, spin in self._dimension_fields:
            params[key] = spin.value()
        self.start_requested.emit(self._kind, params)


class PatternsPanel(QWidget):
    """Three pattern cards (Circle/Racetrack/Figure-8) plus a live table of
    every pattern-tagged airborne emitter currently flying, each shown with
    the dimensions it was created with - independent from any other
    pattern or manually driven emitter."""

    pattern_start_requested = Signal(str, dict)  # kind ("circle"/"racetrack"/"figure8"), params
    pattern_stop_requested = Signal(int)  # marker_id
    # Row double-clicked - PatternsPanel doesn't own the control dialog
    # (EmittersPanel does, so there's still exactly one dialog per emitter
    # no matter which tab you reach it from); MainWindow bridges this.
    open_control_dialog_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active_patterns: list[dict] = []

        circle_card = _PatternCard(
            "Circle", "circle",
            [("diameter_km", "Diameter (km):", _spin(0.1, 500.0, 2, 5.0))],
        )

        racetrack_card = _PatternCard(
            "Racetrack", "racetrack",
            [
                ("length_km", "Length (km):", _spin(0.1, 500.0, 2, 10.0)),
                ("diameter_km", "Diameter (km):", _spin(0.1, 200.0, 2, 4.0)),
                ("orientation_deg", "Orientation (deg):", _spin(0.0, 359.9, 1, 0.0)),
            ],
        )

        figure8_card = _PatternCard(
            "Figure-8", "figure8",
            [
                ("loop_diameter_km", "Loop diameter (km):", _spin(0.1, 200.0, 2, 3.0)),
                ("orientation_deg", "Orientation (deg):", _spin(0.0, 359.9, 1, 0.0)),
            ],
        )

        self._cards = (circle_card, racetrack_card, figure8_card)
        for card in self._cards:
            card.start_requested.connect(self.pattern_start_requested)

        hint = QLabel(
            "Set a center position and dimensions, then Start - creates a new airborne emitter "
            "flying that pattern immediately. Double-click a row below to control it (same live-tracking "
            "dialog as the Emitters tab)."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hoverReadout")

        # Stacked vertically, not side-by-side: the Panels tab's own scroll
        # area (MainWindow._build_panels_tab) explicitly disables horizontal
        # scrolling (ScrollBarAlwaysOff, matching every other section's
        # vertical-only layout) - three full-width dimension forms side by
        # side would just clip off-screen past whatever width the window
        # happens to be, silently losing access to the third card. Found by
        # actually rendering this panel and looking, not assumed.
        cards_column = QVBoxLayout()
        for card in self._cards:
            cards_column.addWidget(card)

        self._live_table = QTableWidget(0, len(_LIVE_COLUMNS))
        self._live_table.setHorizontalHeaderLabels(_LIVE_COLUMNS)
        self._live_table.verticalHeader().setVisible(False)
        self._live_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._live_table.setSelectionMode(QTableWidget.NoSelection)
        self._live_table.cellDoubleClicked.connect(self._on_row_double_clicked)
        header = self._live_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, len(_LIVE_COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        live_group = QGroupBox("Active Patterns")
        live_layout = QVBoxLayout(live_group)
        live_layout.addWidget(self._live_table)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(cards_column)
        layout.addWidget(live_group)

    def set_aircraft_position_provider(self, provider) -> None:
        """provider is a zero-arg callable returning (lat, lon) or None -
        wired by MainWindow to the last-known telemetry sample so "Use
        Aircraft Position" reflects reality without this panel needing to
        subscribe to the telemetry stream itself."""
        for card in self._cards:
            card.set_position_provider(provider)

    def refresh_active_patterns(self, active_patterns: list[dict]) -> None:
        """active_patterns is a list of {"marker_id", "name", "kind_label",
        "center_lat", "center_lon", "altitude_ft", "dimensions_text",
        "speed_kt", "route_index", "route_len", "distance_to_next_km"}
        dicts, rebuilt by MainWindow every airborne-emitter tick (1Hz) -
        same cadence/shape as EmittersPanel.refresh_active_routes, filtered
        to only pattern-tagged emitters."""
        self._active_patterns = active_patterns
        self._live_table.setRowCount(len(active_patterns))
        for row, entry in enumerate(active_patterns):
            self._live_table.setItem(row, 0, QTableWidgetItem(entry["name"]))
            self._live_table.setItem(row, 1, QTableWidgetItem(entry["kind_label"]))
            self._live_table.setItem(row, 2, QTableWidgetItem(f"{entry['center_lat']:.5f}, {entry['center_lon']:.5f}"))
            self._live_table.setItem(row, 3, QTableWidgetItem(f"{entry['altitude_ft']:.0f}"))
            self._live_table.setItem(row, 4, QTableWidgetItem(entry["dimensions_text"]))
            self._live_table.setItem(row, 5, QTableWidgetItem(f"{entry['speed_kt']:.0f}"))
            self._live_table.setItem(row, 6, QTableWidgetItem(f"{entry['route_index'] + 1} of {entry['route_len']}"))
            distance = entry["distance_to_next_km"]
            self._live_table.setItem(row, 7, QTableWidgetItem(f"{distance:.2f}" if distance is not None else "--"))

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        if row < 0 or row >= len(self._active_patterns):
            return
        self.open_control_dialog_requested.emit(self._active_patterns[row]["marker_id"])
