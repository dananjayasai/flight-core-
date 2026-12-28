"""Dedicated "Patterns" section for authoring the three preset
airborne-emitter flight patterns - Circle, Racetrack, Figure-8 - plus a
Custom Waypoints card for a hand-built route, all from custom lat/long,
rather than needing to first place an emitter on the map, open its
control dialog, and click "Generate..." (fgcore/gui/widgets/
emitters_panel.py's _PatternGeneratorDialog, still there for editing an
existing emitter's route in place - this tab is for *starting* a new one
in one step, that dialog is for *editing* one already flying).

Each pattern kind gets its own always-visible card showing exactly the
dimensions that define its shape - height (altitude), length, diameter -
rather than one generic form that hides the other kinds' fields in a
QStackedWidget. "Start Pattern"/"Start Custom Route" creates a brand-new
airborne emitter and immediately flies the route in one click.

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
    QAbstractItemView,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitColumn, UnitSpin, unit_label
from fgcore.gui.widgets.table_utils import set_cell
from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.emitters import bank_to_turn_radius_km, format_cycle_duration
from fgcore.units import fmt_position

# The live table's numeric columns shown in the scenario's units (group D),
# by column index; the header strings below are replaced by their titles.
_LIVE_UNIT_COLUMNS = {
    3: UnitColumn("Altitude", "altitude", "ft"),
    5: UnitColumn("Diameter", "distance", "km", 2),
    6: UnitColumn("Length", "distance", "km", 2),
    8: UnitColumn("Speed", "speed", "kt"),
    10: UnitColumn("Distance to Next", "distance", "km", 2),
    12: UnitColumn("Turn Radius", "distance", "km", 3),
}
_LIVE_COLUMNS = (
    "Name", "Pattern", "Center", "Altitude", "Dimensions", "Diameter", "Length",
    "Orientation (deg)", "Speed", "Waypoint", "Distance to Next", "Bank (deg)", "Turn Radius",
    # Cycle timing - see MainWindow._on_airborne_emitter_tick's own
    # pattern_cycle_status call for where this is actually computed.
    "Cycle", "Status", "Elapsed", "Last Duration", "Completed Cycles",
)
_WAYPOINT_TABLE_COLUMNS = ("Lat", "Lon")


# Single source of truth for default pattern dimensions/altitude/speed -
# MainWindow._DEFAULT_PATTERN_PARAMS (used by the map's "Fly Pattern
# Here" shortcut) builds from these same values instead of keeping its
# own separate copy, so the two entry points can't silently drift apart.
DEFAULT_PATTERN_DIMENSIONS: dict[str, dict[str, float]] = {
    "circle": {"diameter_km": 10.0},
    "racetrack": {"length_km": 15.0, "diameter_km": 8.0, "orientation_deg": 0.0},
    "figure8": {"loop_diameter_km": 8.0, "orientation_deg": 0.0},
    "standoff_orbit": {"radius_km": 10.0},
    "s_turn": {"base_heading_deg": 0.0, "sweep_deg": 30.0, "radius_km": 5.0, "repeat_count": 4.0},
}
DEFAULT_PATTERN_ALTITUDE_FT = 3000.0
DEFAULT_PATTERN_SPEED_KT = 80.0
PATTERN_KIND_TITLES = {
    "circle": "Circle", "racetrack": "Racetrack", "figure8": "Figure-8",
    "standoff_orbit": "Standoff Orbit", "s_turn": "S-Turn",
}

# Pattern kinds whose generated path does NOT end where it started, so
# the generic "Repeat" toggle is not offered for them. Repeat works by
# flying the whole path, then jumping back to its literal start point and
# flying it again. That is seamless for Circle/Racetrack/Figure-8/Standoff
# Orbit, which all end where they began. An S-Turn ends repeat_count
# weave cycles ahead of its start (see emitters.s_turn_flight_path), so
# Repeat would teleport the aircraft tens of km back to the start at the
# end of every run. Its own "Weave cycles" field is how you get more
# S-Turn. For these kinds _PatternCard hides its Repeat row,
# MapPatternParamsDialog hides its Repeat checkbox, both always report
# "repeat": False, and main_window.py's _DEFAULT_PATTERN_PARAMS defaults
# "repeat" to False.
NON_REPEATABLE_PATTERN_KINDS = frozenset({"s_turn"})

# (params_key, label, min, max, decimals) per kind - shared by the
# Patterns panel's own cards AND MapPatternParamsDialog (the map's
# "Fly Pattern Here" shortcut), so field ranges/precision can't drift
# between the two UIs.
DIMENSION_FIELD_SPECS: dict[str, list[tuple[str, str, float, float, int]]] = {
    "circle": [("diameter_km", "Diameter (km):", 0.1, 500.0, 2)],
    "racetrack": [
        ("length_km", "Length (km):", 0.1, 500.0, 2),
        ("diameter_km", "Diameter (km):", 0.1, 200.0, 2),
        ("orientation_deg", "Orientation (deg):", 0.0, 359.9, 1),
    ],
    "figure8": [
        ("loop_diameter_km", "Loop diameter (km):", 0.1, 200.0, 2),
        ("orientation_deg", "Orientation (deg):", 0.0, 359.9, 1),
    ],
    "standoff_orbit": [("radius_km", "Standoff radius (km):", 0.1, 500.0, 2)],
    "s_turn": [
        ("base_heading_deg", "Base heading (deg):", 0.0, 359.9, 1),
        ("sweep_deg", "Sweep (deg):", 1.0, 90.0, 1),
        ("radius_km", "Turn radius (km):", 0.1, 200.0, 2),
        ("repeat_count", "Weave cycles:", 1.0, 50.0, 0),
    ],
}


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


def _unit_spin(quantity: str, stored_in: str, maximum: float, value: float, minimum: float = 0.0) -> UnitSpin:
    """A box shown in the scenario's units holding value (in stored_in)."""
    s = UnitSpin(quantity, stored_in, minimum, maximum)
    s.set_value_stored(value)
    return s


def _stored(spin) -> float:
    """A field's value in its stored unit (km for the UnitSpin distance
    fields, the plain number for degrees and counts)."""
    return spin.value_stored() if isinstance(spin, UnitSpin) else spin.value()


def _dimension_fields_for(kind: str, values: dict[str, float] | None = None) -> list[tuple[str, object, QDoubleSpinBox]]:
    """Builds (key, label, spinbox) triples for kind from DIMENSION_FIELD_
    SPECS, pre-filled from `values` (falling back to DEFAULT_PATTERN_
    DIMENSIONS[kind] for any key values doesn't cover) - shared field
    construction for _PatternCard and MapPatternParamsDialog. The km
    fields are UnitSpins in the scenario's distance unit, with a label
    that follows it; read them with _stored()."""
    values = values or {}
    defaults = DEFAULT_PATTERN_DIMENSIONS[kind]
    fields = []
    for key, label, mn, mx, dec in DIMENSION_FIELD_SPECS[kind]:
        value = values.get(key, defaults[key])
        if key.endswith("_km"):
            fields.append((key, unit_label(label.replace(" (km):", ""), "distance"),
                           _unit_spin("distance", "km", mx, value, mn)))
        else:
            fields.append((key, label, _spin(mn, mx, dec, value)))
    return fields


def _teleport_checkbox(checked: bool = False) -> QCheckBox:
    """The "Teleport aircraft to start" option every way of flying a pattern
    or route with the main aircraft offers: FlightCore pauses FlightGear,
    places the SUT at the start facing along the path at the set altitude
    and speed, and waits for Start Pattern (MainWindow._on_pattern_fly_with_
    sut_requested)."""
    box = QCheckBox("Teleport aircraft to start")
    box.setChecked(checked)
    box.setToolTip(
        "Pause FlightGear and place the aircraft at the start, facing along the path, at this altitude "
        "and speed. Press Start Pattern on the toolbar to fly it."
    )
    return box


class _PatternCard(QGroupBox):
    """One pattern kind's always-visible dimension form. dimension_fields is
    an ordered list of (params_key, label, spinbox) specific to this kind -
    Circle gets just Diameter, Racetrack gets Length/Diameter/Orientation,
    Figure-8 gets Loop Diameter/Orientation - added to the shared
    center/altitude/speed/repeat fields every kind needs. params_key is a
    stable snake_case dict key (not the display label, which is free text
    that shouldn't double as an identifier) read back by MainWindow's
    pattern handler to build the matching generate_*_waypoints() call."""

    start_requested = Signal(str, dict)  # kind, params - fly with a new airborne emitter
    fly_with_sut_requested = Signal(str, dict)  # kind, params - fly with the main aircraft instead

    def __init__(self, title: str, kind: str, dimension_fields: list[tuple[str, str, QDoubleSpinBox]], parent=None):
        super().__init__(title, parent)
        self._kind = kind
        self._dimension_fields = dimension_fields

        self.center_lat_spin = _spin(-90.0, 90.0, 6, 0.0)
        self.center_lon_spin = _spin(-180.0, 180.0, 6, 0.0)
        use_aircraft_btn = QPushButton("Use Aircraft Position")
        use_aircraft_btn.setToolTip("Fill the center from the main aircraft's current position, if connected.")
        use_aircraft_btn.clicked.connect(self._request_aircraft_position)

        self.altitude_spin = _unit_spin("altitude", "ft", 60000.0, DEFAULT_PATTERN_ALTITUDE_FT)
        self.speed_spin = _unit_spin("speed", "kt", 2000.0, DEFAULT_PATTERN_SPEED_KT)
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
        form.addRow(unit_label("Height / altitude", "altitude"), self.altitude_spin)
        for _key, label, spin in dimension_fields:
            form.addRow(label, spin)
        form.addRow(unit_label("Speed", "speed"), self.speed_spin)
        # Not added to the form at all for a kind that doesn't end where it
        # started (see NON_REPEATABLE_PATTERN_KINDS) - its value is set to
        # 0 and _collect_params reports "repeat": False regardless.
        if kind in NON_REPEATABLE_PATTERN_KINDS:
            self.repeat_spin.setValue(0)
            self.repeat_spin.setEnabled(False)
        else:
            form.addRow("Repeat:", self.repeat_spin)
        # Only used by Fly With Main Aircraft (a new emitter has no flight dynamics to teleport).
        self.teleport_checkbox = _teleport_checkbox()
        form.addRow("", self.teleport_checkbox)

        start_btn = QPushButton(f"Start {title} Pattern Here (New Emitter)")
        start_btn.setObjectName("primaryButton")
        start_btn.clicked.connect(lambda: self.start_requested.emit(*self._collect_params()))
        fly_sut_btn = QPushButton(f"Fly {title} With Main Aircraft (SUT)")
        fly_sut_btn.setToolTip("Sends the main aircraft (not a new airborne emitter) around this pattern's waypoints.")
        fly_sut_btn.clicked.connect(lambda: self.fly_with_sut_requested.emit(*self._collect_params()))

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(start_btn)
        buttons_row.addWidget(fly_sut_btn)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(buttons_row)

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

    def _collect_params(self) -> tuple[str, dict]:
        params = {
            "center_lat": self.center_lat_spin.value(),
            "center_lon": self.center_lon_spin.value(),
            "altitude_ft": self.altitude_spin.value_stored(),
            "speed_kt": self.speed_spin.value_stored(),
            "repeat": bool(self.repeat_spin.value()) and self._kind not in NON_REPEATABLE_PATTERN_KINDS,
            "teleport": self.teleport_checkbox.isChecked(),
        }
        for key, _label, spin in self._dimension_fields:
            params[key] = _stored(spin)
        return self._kind, params


class _CustomWaypointsCard(QGroupBox):
    """A hand-built waypoint route, separate from the three generated
    presets above. Provides the same add-waypoint-rows-by-hand mechanism as
    an emitter's own control dialog Route section, but as a first-class
    entry point that creates the emitter and starts the route in one step,
    matching how the three preset cards work."""

    start_requested = Signal(str, dict)  # always "custom", params - fly with a new airborne emitter
    fly_with_sut_requested = Signal(str, dict)  # always "custom", params - fly with the main aircraft

    def __init__(self, parent=None):
        super().__init__("Custom Waypoints", parent)

        self._add_lat_spin = _spin(-90.0, 90.0, 6, 0.0)
        self._add_lon_spin = _spin(-180.0, 180.0, 6, 0.0)
        use_aircraft_btn = QPushButton("Use Aircraft Position")
        use_aircraft_btn.setToolTip("Fill lat/lon from the main aircraft's current position, if connected.")
        use_aircraft_btn.clicked.connect(self._on_use_aircraft_position)
        add_btn = QPushButton("Add Waypoint")
        add_btn.clicked.connect(self._on_add_waypoint)

        add_row = QHBoxLayout()
        add_row.addWidget(QLabel("Lat/lon (deg):"))
        add_row.addWidget(self._add_lat_spin)
        add_row.addWidget(self._add_lon_spin)
        add_row.addWidget(use_aircraft_btn)
        add_row.addWidget(add_btn)

        self._waypoint_table = QTableWidget(0, len(_WAYPOINT_TABLE_COLUMNS))
        self._waypoint_table.setHorizontalHeaderLabels(_WAYPOINT_TABLE_COLUMNS)
        self._waypoint_table.verticalHeader().setVisible(False)
        self._waypoint_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        remove_btn = QPushButton("Remove Selected")
        remove_btn.clicked.connect(self._on_remove_waypoint)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(lambda: self._waypoint_table.setRowCount(0))

        table_buttons_row = QHBoxLayout()
        table_buttons_row.addWidget(remove_btn)
        table_buttons_row.addWidget(clear_btn)
        table_buttons_row.addStretch(1)

        self.altitude_spin = _unit_spin("altitude", "ft", 60000.0, DEFAULT_PATTERN_ALTITUDE_FT)
        self.speed_spin = _unit_spin("speed", "kt", 2000.0, DEFAULT_PATTERN_SPEED_KT)
        self.repeat_spin = QSpinBox()
        self.repeat_spin.setRange(0, 1)
        self.repeat_spin.setValue(1)
        self.repeat_spin.setToolTip("1 = repeat the route indefinitely, 0 = fly it once and stop.")

        settings_form = QFormLayout()
        settings_form.addRow(unit_label("Height / altitude", "altitude"), self.altitude_spin)
        settings_form.addRow(unit_label("Speed", "speed"), self.speed_spin)
        settings_form.addRow("Repeat:", self.repeat_spin)
        # Only used by Fly With Main Aircraft (a new emitter has no flight dynamics to teleport).
        self.teleport_checkbox = _teleport_checkbox()
        settings_form.addRow("", self.teleport_checkbox)

        start_btn = QPushButton("Start Custom Route Here (New Emitter)")
        start_btn.setObjectName("primaryButton")
        start_btn.clicked.connect(self._on_start_clicked)
        fly_sut_btn = QPushButton("Fly Custom Route With Main Aircraft (SUT)")
        fly_sut_btn.setToolTip("Sends the main aircraft (not a new airborne emitter) through these waypoints in order.")
        fly_sut_btn.clicked.connect(self._on_fly_with_sut_clicked)

        buttons_row = QHBoxLayout()
        buttons_row.addWidget(start_btn)
        buttons_row.addWidget(fly_sut_btn)

        layout = QVBoxLayout(self)
        layout.addLayout(add_row)
        layout.addWidget(self._waypoint_table)
        layout.addLayout(table_buttons_row)
        layout.addLayout(settings_form)
        layout.addLayout(buttons_row)

        self._position_provider = None

    def set_position_provider(self, provider) -> None:
        self._position_provider = provider

    def _on_use_aircraft_position(self) -> None:
        if self._position_provider is None:
            return
        position = self._position_provider()
        if position is None:
            return
        lat, lon = position
        self._add_lat_spin.setValue(lat)
        self._add_lon_spin.setValue(lon)

    def _on_add_waypoint(self) -> None:
        row = self._waypoint_table.rowCount()
        self._waypoint_table.insertRow(row)
        self._waypoint_table.setItem(row, 0, QTableWidgetItem(f"{self._add_lat_spin.value():.6f}"))
        self._waypoint_table.setItem(row, 1, QTableWidgetItem(f"{self._add_lon_spin.value():.6f}"))

    def _on_remove_waypoint(self) -> None:
        for index in sorted({idx.row() for idx in self._waypoint_table.selectedIndexes()}, reverse=True):
            self._waypoint_table.removeRow(index)

    def _collect_params(self) -> dict | None:
        waypoints = [
            (float(self._waypoint_table.item(row, 0).text()), float(self._waypoint_table.item(row, 1).text()))
            for row in range(self._waypoint_table.rowCount())
        ]
        if not waypoints:
            QMessageBox.warning(self, "Custom Route", "Add at least one waypoint first.")
            return None
        return {
            "waypoints": waypoints,
            "altitude_ft": self.altitude_spin.value_stored(),
            "speed_kt": self.speed_spin.value_stored(),
            "repeat": bool(self.repeat_spin.value()),
            "teleport": self.teleport_checkbox.isChecked(),
        }

    def _on_start_clicked(self) -> None:
        params = self._collect_params()
        if params is not None:
            self.start_requested.emit("custom", params)

    def _on_fly_with_sut_clicked(self) -> None:
        params = self._collect_params()
        if params is not None:
            self.fly_with_sut_requested.emit("custom", params)


class MapPatternParamsDialog(QDialog):
    """Lets "Fly Pattern Here" (map right-click) set pattern size without a
    trip to the Patterns panel. Asks for the same dimension/altitude/speed/
    repeat fields _PatternCard already does (via the same
    DIMENSION_FIELD_SPECS - can't drift out of sync in range/precision
    either), pre-filled from an optional `initial` dict (falling back to
    the shared defaults), for whichever kind was actually right-clicked.
    Center lat/lon comes from the click itself, not asked here."""

    def __init__(self, kind: str, initial: dict | None = None, parent=None, *, fly_with_sut: bool = False):
        super().__init__(parent)
        self._kind = kind
        title = PATTERN_KIND_TITLES[kind]
        self.setWindowTitle(f"Fly {title} Pattern Here - set size")
        initial = initial or {}

        # S-Turn's sweep_deg is signed in `initial` (negative = left first),
        # but the spinbox only holds a positive magnitude in [1.0, 90.0];
        # passing the signed value would make Qt clamp it to 1.0. Feed the
        # spinbox the magnitude only - the sign is read separately from the
        # real `initial` by sweep_left_first_checkbox below.
        dimension_initial = initial
        if kind == "s_turn" and "sweep_deg" in initial:
            dimension_initial = {**initial, "sweep_deg": abs(initial["sweep_deg"])}
        self._dimension_fields = _dimension_fields_for(kind, dimension_initial)
        self.altitude_spin = _unit_spin("altitude", "ft", 60000.0, initial.get("altitude_ft", DEFAULT_PATTERN_ALTITUDE_FT))
        self.speed_spin = _unit_spin("speed", "kt", 2000.0, initial.get("speed_kt", DEFAULT_PATTERN_SPEED_KT))
        self.repeat_checkbox = QCheckBox("Repeat")
        self.repeat_checkbox.setChecked(bool(initial.get("repeat", True)))
        self.repeat_checkbox.setToolTip("Repeat the pattern indefinitely, or fly it once and stop.")
        # Hidden (never added to the form below) for a kind whose path
        # doesn't end where it started - see NON_REPEATABLE_PATTERN_KINDS.
        # Forced unchecked and disabled so dimensions() can only ever
        # report "repeat": False for it.
        self._repeat_offered = kind not in NON_REPEATABLE_PATTERN_KINDS
        if not self._repeat_offered:
            self.repeat_checkbox.setChecked(False)
            self.repeat_checkbox.setEnabled(False)
            self.repeat_checkbox.setToolTip("Repeat - this pattern doesn't end where it starts, so it flies once")

        # Only meaningful for the main aircraft (SUT) - a new airborne
        # emitter has no real flight dynamics to teleport in the first
        # place; its position is just wherever this dialog's own center
        # point already says. See docs/superpowers/specs/2026-10-08-sut-
        # pattern-teleport-design.md.
        if fly_with_sut:
            self.teleport_checkbox = _teleport_checkbox(bool(initial.get("teleport", False)))
        else:
            self.teleport_checkbox = None

        # Direction - circle/racetrack/figure8/standoff_orbit already
        # support a real clockwise/clockwise_first parameter in
        # fgcore/mapping/emitters.py; this is the first UI that exposes
        # it (see docs/superpowers/specs/2026-11-03-pattern-ux-and-route-
        # builder-design.md). Checked (clockwise) by default, matching
        # every existing saved scenario's implicit behavior.
        if kind in ("circle", "racetrack", "figure8", "standoff_orbit"):
            self.clockwise_checkbox = QCheckBox("Clockwise")
            self.clockwise_checkbox.setChecked(bool(initial.get("clockwise", True)))
        else:
            self.clockwise_checkbox = None

        # S-Turn's own direction is the SIGN of sweep_deg (see
        # fgcore.mapping.emitters.s_turn_flight_path's own docstring: a
        # positive sweep bends right-then-left-then-right, negative is
        # the mirror image) - DIMENSION_FIELD_SPECS' sweep_deg spinbox
        # only ever holds a positive magnitude (range 1.0-90.0), so this
        # checkbox is what actually supplies the sign in dimensions()
        # below, not a separate stored key.
        if kind == "s_turn":
            self.sweep_left_first_checkbox = QCheckBox("Sweep left first")
            self.sweep_left_first_checkbox.setChecked(float(initial.get("sweep_deg", 1.0)) < 0.0)
        else:
            self.sweep_left_first_checkbox = None

        form = QFormLayout()
        for _key, label, spin in self._dimension_fields:
            form.addRow(label, spin)
        form.addRow(unit_label("Height / altitude", "altitude"), self.altitude_spin)
        form.addRow(unit_label("Speed", "speed"), self.speed_spin)
        if self._repeat_offered:
            form.addRow("Repeat:", self.repeat_checkbox)
        if self.teleport_checkbox is not None:
            form.addRow("", self.teleport_checkbox)
        if self.clockwise_checkbox is not None:
            form.addRow("Direction:", self.clockwise_checkbox)
        if self.sweep_left_first_checkbox is not None:
            form.addRow("", self.sweep_left_first_checkbox)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def dimensions(self) -> dict:
        """Just the size/shape fields (params still needs center_lat/lon
        merged in by the caller, same as DEFAULT_PATTERN_DIMENSIONS[kind]
        already required) plus altitude/speed/repeat/teleport/clockwise.
        For s_turn, sweep_deg's sign is set here from the "Sweep left
        first" checkbox rather than stored as its own key - the spinbox
        itself only ever holds a positive magnitude."""
        dims = {key: _stored(spin) for key, _label, spin in self._dimension_fields}
        if self.sweep_left_first_checkbox is not None:
            dims["sweep_deg"] = -abs(dims["sweep_deg"]) if self.sweep_left_first_checkbox.isChecked() else abs(dims["sweep_deg"])
        return {
            **dims,
            "altitude_ft": self.altitude_spin.value_stored(),
            "speed_kt": self.speed_spin.value_stored(),
            "repeat": self.repeat_checkbox.isChecked() and self._repeat_offered,
            "teleport": self.teleport_checkbox.isChecked() if self.teleport_checkbox is not None else False,
            "clockwise": self.clockwise_checkbox.isChecked() if self.clockwise_checkbox is not None else True,
        }


class PatternsPanel(QWidget):
    """Three pattern cards (Circle/Racetrack/Figure-8) plus a live table of
    every pattern-tagged airborne emitter currently flying, each shown with
    the dimensions it was created with - independent from any other
    pattern or manually driven emitter."""

    pattern_start_requested = Signal(str, dict)  # kind ("circle"/"racetrack"/"figure8"/"custom"), params
    # Same params, but "fly it with the main aircraft" instead of a new
    # airborne emitter - see MainWindow._on_pattern_fly_with_sut_requested.
    pattern_fly_with_sut_requested = Signal(str, dict)
    pattern_stop_requested = Signal(int)  # marker_id
    # Row double-clicked - PatternsPanel doesn't own the control dialog
    # (EmittersPanel does, so there's still exactly one dialog per emitter
    # no matter which tab you reach it from); MainWindow bridges this.
    open_control_dialog_requested = Signal(int)
    # Two distinct, independent stop actions rather than one shared/
    # ambiguous "Clear" that's unclear which side it affects.
    sut_pattern_stop_requested = Signal()
    all_emitter_patterns_clear_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._active_patterns: list[dict] = []
        # The single shared EmitterIdentityRegistry MainWindow owns (see
        # fgcore/mapping/emitter_identity.py's own module docstring). None
        # until MainWindow calls set_identity_registry.
        self._identity_registry: EmitterIdentityRegistry | None = None

        # Default dimensions give comfortable margin for an aircraft's real
        # achievable turn radius at typical pattern speeds, which is on the
        # order of 1-3km even at a fairly steep bank - a smaller default
        # radius leaves too little margin for the SUT's pursuit-guidance
        # curve tracking to follow accurately (see
        # MainWindow._update_sut_pattern_guidance).
        circle_card = _PatternCard("Circle", "circle", _dimension_fields_for("circle"))
        racetrack_card = _PatternCard("Racetrack", "racetrack", _dimension_fields_for("racetrack"))
        figure8_card = _PatternCard("Figure-8", "figure8", _dimension_fields_for("figure8"))
        standoff_orbit_card = _PatternCard("Standoff Orbit", "standoff_orbit", _dimension_fields_for("standoff_orbit"))
        s_turn_card = _PatternCard("S-Turn", "s_turn", _dimension_fields_for("s_turn"))

        self._custom_card = _CustomWaypointsCard()

        self._cards = (circle_card, racetrack_card, figure8_card, standoff_orbit_card, s_turn_card)
        for card in self._cards:
            card.start_requested.connect(self.pattern_start_requested)
            card.fly_with_sut_requested.connect(self.pattern_fly_with_sut_requested)
        self._custom_card.start_requested.connect(self.pattern_start_requested)
        self._custom_card.fly_with_sut_requested.connect(self.pattern_fly_with_sut_requested)

        hint = QLabel(
            "Set a center position and dimensions, then Start - creates a new airborne emitter "
            "flying that pattern immediately (or build a route by hand in Custom Waypoints below). "
            "Double-click a row below to control it (same live-tracking dialog as the Emitters panel)."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hoverReadout")

        # Stacked vertically, not side-by-side, so the Patterns dock (a
        # right-hand dock, usually narrow) shows every card without
        # scrolling sideways.
        cards_column = QVBoxLayout()
        for card in self._cards:
            cards_column.addWidget(card)
        cards_column.addWidget(self._custom_card)

        self._live_table = QTableWidget(0, len(_LIVE_COLUMNS))
        self._set_live_headers()
        UNITS_NOTIFIER.changed.connect(self._set_live_headers)
        self._live_table.verticalHeader().setVisible(False)
        self._live_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._live_table.setSelectionMode(QTableWidget.NoSelection)
        self._live_table.cellDoubleClicked.connect(self._on_row_double_clicked)
        header = self._live_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, len(_LIVE_COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)

        # SUT pattern status + its own dedicated stop button - separate
        # from the emitter live table below since the SUT isn't a
        # marker/row in that table at all (see MainWindow._sut_pattern's
        # own comment for why it's tracked independently).
        self._sut_pattern_label = QLabel("SUT: not flying a pattern")
        self._sut_pattern_label.setObjectName("hoverReadout")
        sut_stop_btn = QPushButton("Stop SUT Pattern")
        sut_stop_btn.setToolTip("Stops the main aircraft's pattern-following - it holds its last commanded heading.")
        sut_stop_btn.clicked.connect(self.sut_pattern_stop_requested)
        sut_row = QHBoxLayout()
        sut_row.addWidget(self._sut_pattern_label, 1)
        sut_row.addWidget(sut_stop_btn)
        sut_group = QGroupBox("SUT Pattern")
        sut_group_layout = QVBoxLayout(sut_group)
        sut_group_layout.addLayout(sut_row)

        clear_emitters_btn = QPushButton("Clear All Emitter Patterns")
        clear_emitters_btn.setToolTip(
            "Stops every airborne emitter currently flying a pattern (sets its speed to 0) - "
            "doesn't remove the emitters themselves, use the Emitters panel (View menu) or the map's right-click "
            "Remove for that."
        )
        clear_emitters_btn.clicked.connect(self.all_emitter_patterns_clear_requested)

        live_group = QGroupBox("Active Patterns (airborne emitters)")
        live_layout = QVBoxLayout(live_group)
        live_layout.addWidget(self._live_table)
        live_layout.addWidget(clear_emitters_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(hint)
        layout.addLayout(cards_column)
        layout.addWidget(sut_group)
        layout.addWidget(live_group)

    def set_sut_pattern_status(self, text: str) -> None:
        self._sut_pattern_label.setText(text)

    def clear_sut_pattern_status(self) -> None:
        self._sut_pattern_label.setText("SUT: not flying a pattern")

    def set_aircraft_position_provider(self, provider) -> None:
        """provider is a zero-arg callable returning (lat, lon) or None -
        wired by MainWindow to the last-known telemetry sample so "Use
        Aircraft Position" reflects reality without this panel needing to
        subscribe to the telemetry stream itself."""
        for card in self._cards:
            card.set_position_provider(provider)
        self._custom_card.set_position_provider(provider)

    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        """Called once by MainWindow right after constructing both this
        panel and its shared EmitterIdentityRegistry."""
        self._identity_registry = registry

    def refresh_active_patterns(self, active_patterns: list[dict]) -> None:
        """active_patterns is a list of {"marker_id", "name", "kind_label",
        "center_lat", "center_lon", "altitude_ft", "dimensions_text",
        "diameter_km", "length_km", "orientation_deg", "speed_kt",
        "route_index", "route_len", "distance_to_next_km", "bank_deg",
        "cycle_status"} dicts, rebuilt by MainWindow every airborne-emitter
        tick (1Hz) - same cadence/shape as EmittersPanel.refresh_active_
        routes, filtered to only pattern-tagged emitters.

        diameter_km/length_km/orientation_deg are shown as their own
        numeric columns alongside the existing combined dimensions_text -
        not a replacement for it, since the free-text column still reads
        naturally at a glance ("Diameter 10.00 km"), while these separate
        columns are what actually let the values be scanned/compared
        across many active patterns at once, or sorted, without parsing
        text. Not every column applies to every kind (a circle has no
        length/orientation) - entry.get() leaves those blank rather than
        showing a fabricated 0.

        cycle_status (a PatternCycleStatus or None - see
        fgcore.mapping.emitters.pattern_cycle_status's own docstring) adds
        Cycle/Status/Elapsed/Last Duration/Completed Cycles. None only for
        a route not yet evaluated once (the very first tick after Start
        Pattern) - shown as blanks, not fabricated zeros.

        Uses the same in-place set_cell (see table_utils.py) as
        EmittersPanel's own tables, for the same reason - this table is
        rebuilt every airborne-emitter tick (4Hz) regardless of whether
        anything in it actually changed."""
        self._active_patterns = active_patterns
        if self._live_table.rowCount() != len(active_patterns):
            self._live_table.setRowCount(len(active_patterns))
        for row, entry in enumerate(active_patterns):
            identity = (
                self._identity_registry.get(entry["marker_id"]) if self._identity_registry is not None else None
            )
            set_cell(self._live_table, row, 0, entry["name"], identity.color_rgb if identity else None)
            set_cell(self._live_table, row, 1, entry["kind_label"])
            set_cell(self._live_table, row, 2, fmt_position(entry["center_lat"], entry["center_lon"]))
            columns = _LIVE_UNIT_COLUMNS
            set_cell(self._live_table, row, 3, columns[3].text(entry["altitude_ft"]))
            set_cell(self._live_table, row, 4, entry["dimensions_text"])
            diameter_km = entry.get("diameter_km")
            length_km = entry.get("length_km")
            orientation_deg = entry.get("orientation_deg")
            set_cell(self._live_table, row, 5, columns[5].text(diameter_km) if diameter_km is not None else "--")
            set_cell(self._live_table, row, 6, columns[6].text(length_km) if length_km is not None else "--")
            set_cell(self._live_table, row, 7, f"{orientation_deg:.0f}" if orientation_deg is not None else "--")
            set_cell(self._live_table, row, 8, columns[8].text(entry["speed_kt"]))
            set_cell(self._live_table, row, 9, f"{entry['route_index'] + 1} of {entry['route_len']}")
            distance = entry["distance_to_next_km"]
            set_cell(self._live_table, row, 10, columns[10].text(distance) if distance is not None else "--")
            bank_deg = entry.get("bank_deg", 0.0)
            set_cell(self._live_table, row, 11, f"{bank_deg:+.0f}" if abs(bank_deg) > 0.05 else "level")
            turn_radius_km = bank_to_turn_radius_km(bank_deg, entry["speed_kt"])
            set_cell(self._live_table, row, 12, columns[12].text(turn_radius_km) if turn_radius_km is not None else "--")

            cycle_status = entry.get("cycle_status")
            if cycle_status is None:
                for col in (13, 14, 15, 16, 17):
                    set_cell(self._live_table, row, col, "--")
            else:
                set_cell(self._live_table, row, 13, str(cycle_status.cycle_number))
                set_cell(self._live_table, row, 14, "RUNNING" if entry["speed_kt"] > 0 else "STOPPED")
                set_cell(self._live_table, row, 15, format_cycle_duration(cycle_status.elapsed_in_cycle_sec))
                set_cell(self._live_table, row, 16, format_cycle_duration(cycle_status.last_cycle_duration_sec))
                set_cell(self._live_table, row, 17, str(cycle_status.completed_cycles))

    def _set_live_headers(self, _units=None) -> None:
        """The live table's titles, the numeric ones with the current units
        (the cells follow on the next tick)."""
        self._live_table.setHorizontalHeaderLabels(
            [_LIVE_UNIT_COLUMNS[i].header() if i in _LIVE_UNIT_COLUMNS else title
             for i, title in enumerate(_LIVE_COLUMNS)])

    def _on_row_double_clicked(self, row: int, _column: int) -> None:
        if row < 0 or row >= len(self._active_patterns):
            return
        self.open_control_dialog_requested.emit(self._active_patterns[row]["marker_id"])
