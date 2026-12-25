"""PlannedRouteForm - an airborne emitter's Properties > Basic > Route page
(docs/superpowers/specs/2026-12-23-routes-and-positions-design.md,
section 6), and PlannedRouteBinding, which commits it to the marker.

Route type None / Waypoints / Pattern:
- Waypoints: a table of latitude, longitude, altitude, speed, turn radius
  and acceleration (all but the position may be blank; the numbers in the
  scenario's units, group D), plus read-only Climb (red when steeper than
  MAX_COMFORTABLE_CLIMB_FPM) and
  Arrival (mm:ss from Start Scenario) columns worked out by the planned
  route's own timeline; "At the end" (Repeat / Circle over the last
  waypoint / Stop there) and a total line.
- Pattern: kind, centre (typed or picked on the map), size/altitude/speed
  set in the same dialog the map's "Fly Pattern Here" uses, and Convert to
  waypoints.

MainWindow handles the two map picks (pick_on_map_requested,
pattern_pick_requested) and Open Flight Control (open_flight_control_
requested)."""

import math
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.widgets.attachment_forms import make_spin
from fgcore.gui.widgets.field_errors import make_error_label
from fgcore.gui.widgets.properties_window import EditBinding
from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitColumn
from fgcore.gui.widgets.scenario_route_form import CLIMB_COLUMN, _cell_number, _format, signed_climb_text
from fgcore.mapping.geo import destination_point_deg, initial_bearing_deg
from fgcore.mapping.models import MapMarker
from fgcore.mapping.planned_route import (
    PATTERN_KINDS,
    PlannedRoute,
    PlannedWaypoint,
    build_timeline,
    pattern_to_waypoints,
    validate_planned_route,
)
from fgcore.mapping.scenario_route import MAX_COMFORTABLE_CLIMB_FPM
from fgcore.units import fmt

# Table columns.
COL_LAT, COL_LON, COL_ALT, COL_SPEED, COL_RADIUS, COL_ACCEL, COL_CLIMB, COL_ARRIVAL = range(8)
_ENTERED = (COL_LAT, COL_LON, COL_ALT, COL_SPEED, COL_RADIUS, COL_ACCEL)
# The numeric columns, shown in the scenario's units (stored ft, kt, km, kt/s).
_UNIT_COLUMNS = {
    COL_ALT: UnitColumn("Altitude", "altitude", "ft"),
    COL_SPEED: UnitColumn("Speed", "speed", "kt"),
    COL_RADIUS: UnitColumn("Turn radius", "distance", "km", 2),
    COL_ACCEL: UnitColumn("Accel", "speed", "kt", 1, per="/s"),
}


def _headers() -> list[str]:
    """The column titles, with the current units."""
    return ["Lat (°)", "Lon (°)", *(c.header() for c in _UNIT_COLUMNS.values()), CLIMB_COLUMN.header(), "Arrival"]

_ADD_STEP_KM = 10.0  # how far past the last waypoint Add puts a new one
_DEFAULT_SPEED_KT = 300.0  # waypoint 1's speed when the table had none
_WARNING_BRUSH = QBrush(QColor("#d9534f"))
_ERROR_ROW_BRUSH = QBrush(QColor(217, 83, 79, 60))
_END_CHOICES = (("repeat", "Repeat from waypoint 1"), ("circle", "Circle over the last waypoint"),
                ("stop", "Stop there"))
_PATTERN_TITLES = {"circle": "Circle", "racetrack": "Racetrack", "figure8": "Figure-8",
                   "standoff_orbit": "Standoff Orbit", "s_turn": "S-Turn"}


def _mmss(seconds: float) -> str:
    minutes, rest = divmod(int(round(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{rest:02d}" if hours else f"{minutes}:{rest:02d}"


class PlannedRouteForm(QWidget):
    changed = Signal()
    pick_on_map_requested = Signal()
    pattern_pick_requested = Signal()
    open_flight_control_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._filling = False
        self._pattern_params: dict = {}

        self.type_combo = QComboBox()
        for data, text in ((None, "None (live commands only)"), ("waypoints", "Waypoints"), ("pattern", "Pattern")):
            self.type_combo.addItem(text, data)
        self.type_combo.currentIndexChanged.connect(self._on_type_changed)

        # -- waypoints page --
        self.table = QTableWidget(0, COL_ARRIVAL + 1)
        self.table.setHorizontalHeaderLabels(_headers())
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setMinimumHeight(220)
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self.table.itemChanged.connect(self._on_item_changed)
        self.add_button = QPushButton("Add")
        self.insert_button = QPushButton("Insert")
        self.delete_button = QPushButton("Delete")
        self.clear_button = QPushButton("Clear")
        self.pick_button = QPushButton("Pick on Map...")
        self.pick_button.setToolTip("Click the waypoints on the 2D Map, then right-click > Finish Route (Esc cancels)")
        self.add_button.clicked.connect(lambda: self._add_row(self.table.rowCount()))
        self.insert_button.clicked.connect(lambda: self._add_row(max(0, self.table.currentRow())))
        self.delete_button.clicked.connect(self._on_delete)
        self.clear_button.clicked.connect(lambda: self._replace_rows([]))
        self.pick_button.clicked.connect(self.pick_on_map_requested)
        self.end_combo = QComboBox()
        for data, text in _END_CHOICES:
            self.end_combo.addItem(text, data)
        self.end_combo.currentIndexChanged.connect(self._on_edit)
        self.total_label = QLabel()
        buttons = QHBoxLayout()
        for button in (self.add_button, self.insert_button, self.delete_button, self.clear_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.pick_button)
        end_row = QFormLayout()
        end_row.addRow("At the end:", self.end_combo)
        hint = QLabel(
            "Waypoint 1 is where the aircraft starts; its speed is the starting speed. Blank altitude: spread "
            "evenly between its neighbours. Blank speed: the previous waypoint's. Blank turn radius: the "
            "tightest turn at that speed. Blank acceleration: the speed changes evenly over the next leg."
        )
        hint.setWordWrap(True)
        waypoints_page = QWidget()
        layout = QVBoxLayout(waypoints_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(hint)
        layout.addWidget(self.table, 1)
        layout.addLayout(buttons)
        layout.addLayout(end_row)
        layout.addWidget(self.total_label)

        # -- pattern page --
        self.kind_combo = QComboBox()
        for kind in PATTERN_KINDS:
            self.kind_combo.addItem(_PATTERN_TITLES[kind], kind)
        self.kind_combo.currentIndexChanged.connect(self._on_edit)
        self.center_lat_spin = make_spin(-90.0, 90.0, 6, 0.0, "Pattern centre latitude (decimal degrees).")
        self.center_lon_spin = make_spin(-180.0, 180.0, 6, 0.0, "Pattern centre longitude (decimal degrees).")
        for spin in (self.center_lat_spin, self.center_lon_spin):
            spin.valueChanged.connect(self._on_edit)
        self.center_pick_button = QPushButton("Pick Centre on Map...")
        self.center_pick_button.clicked.connect(self.pattern_pick_requested)
        self.size_button = QPushButton("Size, altitude and speed...")
        self.size_button.clicked.connect(self._on_size_clicked)
        self.pattern_summary = QLabel()
        self.pattern_summary.setWordWrap(True)
        self.convert_button = QPushButton("Convert to waypoints")
        self.convert_button.setToolTip("Turn this pattern into an editable waypoint table")
        self.convert_button.clicked.connect(self._on_convert)
        pattern_page = QWidget()
        form = QFormLayout(pattern_page)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("Pattern:", self.kind_combo)
        form.addRow("Centre latitude:", self.center_lat_spin)
        form.addRow("Centre longitude:", self.center_lon_spin)
        form.addRow("", self.center_pick_button)
        form.addRow("", self.size_button)
        form.addRow("", self.pattern_summary)
        form.addRow("", self.convert_button)

        self.stack = QStackedWidget()
        self.stack.addWidget(QWidget())  # None: nothing to edit
        self.stack.addWidget(waypoints_page)
        self.stack.addWidget(pattern_page)

        self.override_label = QLabel("Under live control (a Flight Control command) until Reset to Start.")
        self.override_label.setObjectName("liveNote")
        self.override_label.setVisible(False)
        self.error_label = make_error_label()
        self.flight_control_button = QPushButton("Open Flight Control...")
        self.flight_control_button.setToolTip("Live commands: fly-to, speed, altitude, a pattern now")
        self.flight_control_button.clicked.connect(self.open_flight_control_requested)

        top = QFormLayout()
        top.addRow("Route type:", self.type_combo)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addLayout(top)
        main_layout.addWidget(self.override_label)
        main_layout.addWidget(self.stack, 1)
        main_layout.addWidget(self.error_label)
        main_layout.addWidget(self.flight_control_button, 0, Qt.AlignLeft)
        self._refresh_computed()

    # --- values ---------------------------------------------------------------

    def set_route(self, route: PlannedRoute | None, live_override: bool = False) -> None:
        """Shows a planned route (None = route type None) without emitting changed."""
        self._filling = True
        try:
            self.type_combo.setCurrentIndex(max(0, self.type_combo.findData(route.route_type if route else None)))
            self.stack.setCurrentIndex(self.type_combo.currentIndex())
            waypoints = route.waypoints if route is not None and route.route_type == "waypoints" else ()
            self.table.setRowCount(0)
            for w in waypoints:
                self._append_row(w)
            self.end_combo.setCurrentIndex(max(0, self.end_combo.findData(route.end_action if route else "repeat")))
            params = dict(route.pattern_params) if route is not None and route.route_type == "pattern" else {}
            self._pattern_params = params
            if route is not None and route.route_type == "pattern":
                self.kind_combo.setCurrentIndex(max(0, self.kind_combo.findData(route.pattern_kind)))
            self.center_lat_spin.setValue(params.get("center_lat", 0.0))
            self.center_lon_spin.setValue(params.get("center_lon", 0.0))
        finally:
            self._filling = False
        self.override_label.setVisible(live_override)
        self.show_errors({})
        self._refresh_computed()

    def route(self) -> PlannedRoute | None:
        """The page read as a planned route (None for route type None).
        Unreadable cells read as NaN, which validation reports."""
        route_type = self.type_combo.currentData()
        if route_type is None:
            return None
        if route_type == "pattern":
            params = dict(self._pattern_params)
            params["center_lat"] = self.center_lat_spin.value()
            params["center_lon"] = self.center_lon_spin.value()
            return PlannedRoute("pattern", pattern_kind=self.kind_combo.currentData(), pattern_params=params)
        return PlannedRoute("waypoints", tuple(self._row_waypoint(r) for r in range(self.table.rowCount())),
                            end_action=self.end_combo.currentData())

    def validation_errors(self) -> dict:
        """validate_planned_route's problems (row index or "route"/"pattern" keys)."""
        route = self.route()
        return {} if route is None else validate_planned_route(route)

    def show_errors(self, errors: dict) -> None:
        """Tints the rows with problems and shows the first message. Keys
        may be ints or digit strings (EditBinding passes strings)."""
        rows = {int(k) for k in errors if str(k).isdigit()}
        self._filling = True
        try:
            for row in range(self.table.rowCount()):
                for col in _ENTERED:
                    item = self.table.item(row, col)
                    if item is not None:
                        item.setBackground(_ERROR_ROW_BRUSH if row in rows else QBrush())
        finally:
            self._filling = False
        message = next(iter(errors.values()), None)
        self.error_label.setText(message or "")
        self.error_label.setVisible(bool(message))

    def set_live_override(self, live_override: bool) -> None:
        self.override_label.setVisible(live_override)

    def set_picked_points(self, points: list[tuple[float, float]]) -> None:
        """Pick on Map finished: the clicked points replace the table
        (altitude and speed blank; waypoint 1 keeps the old first speed, or
        300 kt), switching to Waypoints. Emits changed."""
        old_first_speed = self._row_waypoint(0).speed_kt if self.table.rowCount() else None
        speed = old_first_speed if old_first_speed is not None and math.isfinite(old_first_speed) else _DEFAULT_SPEED_KT
        self.type_combo.setCurrentIndex(self.type_combo.findData("waypoints"))
        self._replace_rows([PlannedWaypoint(lat, lon, None, speed if i == 0 else None)
                            for i, (lat, lon) in enumerate(points)])

    def set_pattern_center(self, lat: float, lon: float) -> None:
        """Pick Centre on Map finished: sets the centre (emits changed)."""
        self.center_lat_spin.setValue(lat)
        self.center_lon_spin.setValue(lon)

    # --- internals ------------------------------------------------------------

    def _on_type_changed(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self._on_edit()

    def _on_edit(self, *_args) -> None:
        if self._filling:
            return
        self._refresh_computed()
        self.changed.emit()

    def _text(self, row: int, col: int) -> str:
        item = self.table.item(row, col)
        return item.text() if item is not None else ""

    def _row_waypoint(self, row: int) -> PlannedWaypoint:
        lat, lon = (_cell_number(self._text(row, col)) for col in (COL_LAT, COL_LON))
        alt, speed, radius, accel = (c.value(self.table.item(row, col)) for col, c in _UNIT_COLUMNS.items())
        return PlannedWaypoint(math.nan if lat is None else lat, math.nan if lon is None else lon,
                               alt, speed, radius, accel)

    def _on_units_changed(self, _units=None) -> None:
        """The scenario's units changed: new headers, every numeric cell
        re-shown (stored numbers unchanged), Climb/total/summary rewritten."""
        self.table.setHorizontalHeaderLabels(_headers())
        self._filling = True
        try:
            for row in range(self.table.rowCount()):
                for col, column in _UNIT_COLUMNS.items():
                    column.rerender(self.table.item(row, col))
        finally:
            self._filling = False
        self._refresh_computed()

    def _append_row(self, w: PlannedWaypoint, row: int | None = None) -> None:
        row = self.table.rowCount() if row is None else row
        self.table.insertRow(row)
        self.table.setItem(row, COL_LAT, QTableWidgetItem(_format(w.lat, 5)))
        self.table.setItem(row, COL_LON, QTableWidgetItem(_format(w.lon, 5)))
        for col, value in zip(_UNIT_COLUMNS, (w.altitude_ft, w.speed_kt, w.turn_radius_km, w.accel_kts)):
            self.table.setItem(row, col, _UNIT_COLUMNS[col].item(value))
        for col in (COL_CLIMB, COL_ARRIVAL):
            item = QTableWidgetItem("")
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)  # worked out, not typed
            self.table.setItem(row, col, item)

    def _replace_rows(self, waypoints: list[PlannedWaypoint]) -> None:
        self._filling = True
        try:
            self.table.setRowCount(0)
            for w in waypoints:
                self._append_row(w)
        finally:
            self._filling = False
        self._on_edit()

    def _add_row(self, row: int) -> None:
        """Add (at the end) / Insert (before the selected row): a waypoint
        10 km on from its neighbour along the previous leg's direction."""
        readable = [self._row_waypoint(r) for r in range(self.table.rowCount())]
        readable = [w for w in readable if math.isfinite(w.lat) and math.isfinite(w.lon)]
        if not readable:
            new = PlannedWaypoint(self.center_lat_spin.value(), self.center_lon_spin.value(), None, _DEFAULT_SPEED_KT)
        else:
            anchor = readable[min(row, len(readable)) - 1] if row > 0 else readable[0]
            index = readable.index(anchor)
            before = readable[index - 1] if index > 0 else None
            bearing = initial_bearing_deg(before.lat, before.lon, anchor.lat, anchor.lon) if before else 90.0
            new = PlannedWaypoint(*destination_point_deg(anchor.lat, anchor.lon, bearing, _ADD_STEP_KM))
        self._filling = True
        try:
            self._append_row(new, row)
        finally:
            self._filling = False
        self.table.selectRow(row)
        self._on_edit()

    def _on_delete(self) -> None:
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)
            self._on_edit()

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if not self._filling and item.column() in _ENTERED:
            self._on_edit()

    def _on_size_clicked(self) -> None:
        """Opens the "Fly Pattern Here" size dialog for the chosen kind,
        filled from the current fields; OK keeps its size, altitude, speed
        and direction."""
        from fgcore.gui.widgets.patterns_panel import (  # Qt dialog; imported when used
            DEFAULT_PATTERN_DIMENSIONS,
            MapPatternParamsDialog,
        )
        kind = self.kind_combo.currentData()
        initial = {**DEFAULT_PATTERN_DIMENSIONS[kind], **self._pattern_params}
        dialog = MapPatternParamsDialog(kind, initial, self)
        if dialog.exec() == QDialog.Accepted:
            self.set_pattern_fields(dialog.dimensions())

    def set_pattern_fields(self, fields: dict) -> None:
        """Merges size/altitude/speed/direction fields into the pattern
        (the size dialog's result). Emits changed."""
        self._pattern_params.update({k: v for k, v in fields.items() if k not in ("repeat", "teleport")})
        self._on_edit()

    def _on_convert(self) -> None:
        route = self.route()
        if route is None or validate_planned_route(route):
            self.show_errors(validate_planned_route(route) if route else {})
            return
        converted = pattern_to_waypoints(route)
        self.type_combo.setCurrentIndex(self.type_combo.findData("waypoints"))
        self.end_combo.setCurrentIndex(self.end_combo.findData(converted.end_action))
        self._replace_rows(list(converted.waypoints))

    def _refresh_computed(self) -> None:
        """Fills Climb and Arrival from the route's timeline and the total
        line (blank while the route has problems other than an acceleration
        that doesn't fit), and the pattern summary."""
        route = self.route()
        self._filling = True
        try:
            timeline = None
            if route is not None:
                errors = validate_planned_route(route)
                fixable = all(isinstance(k, int) and "doesn't fit" in v for k, v in errors.items())
                if not errors or fixable:
                    timeline = build_timeline(route)
            rows = self.table.rowCount()
            for row in range(rows):
                climb_item, arrival_item = self.table.item(row, COL_CLIMB), self.table.item(row, COL_ARRIVAL)
                climb = timeline.leg_climb_fpm[row] if timeline is not None and route.route_type == "waypoints" else None
                arrival = timeline.arrival_times_sec[row] if timeline is not None and route.route_type == "waypoints" else None
                climb_item.setText(signed_climb_text(climb))
                steep = climb is not None and abs(climb) > MAX_COMFORTABLE_CLIMB_FPM
                climb_item.setForeground(_WARNING_BRUSH if steep else QBrush())
                climb_item.setToolTip(f"Steeper than {fmt(MAX_COMFORTABLE_CLIMB_FPM, 'climb', 'ft/min')}"
                                      if steep else "")
                arrival_item.setText("" if arrival is None else _mmss(arrival))
            if timeline is not None and route.route_type == "waypoints":
                lap = "one lap" if route.end_action == "repeat" else "to the last waypoint"
                self.total_label.setText(
                    f"{rows} waypoints · {fmt(timeline.lap_length_km, 'distance', 'km', places=1)} · "
                    f"{_mmss(timeline.lap_time_sec)} {lap}"
                )
            else:
                self.total_label.setText(f"{rows} waypoints")
            params = self._pattern_params
            if route is not None and route.route_type == "pattern" and timeline is not None:
                self.pattern_summary.setText(
                    f"{fmt(params['altitude_ft'], 'altitude', 'ft')}, {fmt(params['speed_kt'], 'speed', 'kt')}, "
                    f"one lap {fmt(timeline.lap_length_km, 'distance', 'km', places=1)} in "
                    f"{_mmss(timeline.lap_time_sec)}"
                )
            else:
                self.pattern_summary.setText("Set the size, altitude and speed.")
        finally:
            self._filling = False


class PlannedRouteBinding(EditBinding):
    """Commits a PlannedRouteForm to one airborne marker as
    on_apply(marker_id, {"planned_route": route}) (MainWindow.
    _apply_marker_fields), so the database, the plan timeline and the map
    all update through the usual Apply path."""

    def __init__(self, form: PlannedRouteForm, marker: MapMarker, on_apply, parent=None):
        super().__init__(parent)
        self._form = form
        self._marker = marker
        self._on_apply = on_apply
        form.set_route(marker.planned_route)
        form.changed.connect(lambda: self.set_dirty(True))

    def validation_errors(self) -> dict[str, str]:
        return {str(k): v for k, v in self._form.validation_errors().items()}

    def show_errors(self, errors: dict[str, str]) -> None:
        self._form.show_errors(errors)

    def apply(self) -> None:
        route = self._form.route()
        self._on_apply(self._marker.id, {"planned_route": route})
        self._marker = replace(self._marker, planned_route=route)
        self.set_dirty(False)

    def revert(self) -> None:
        self._form.set_route(self._marker.planned_route)
        self.set_dirty(False)

    def reload_if_clean(self, marker: MapMarker) -> None:
        """The planned route changed elsewhere (a waypoint dragged on the
        map): shows it unless the page has unapplied edits."""
        self._marker = replace(self._marker, planned_route=marker.planned_route)
        if not self.is_dirty():
            self._form.set_route(marker.planned_route)
