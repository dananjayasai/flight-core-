"""ScenarioRouteForm - SUT Properties > Basic > Scenario Route (docs/
superpowers/specs/2026-12-23-scenario-route-start-design.md, section 2).

A table of the SUT's route waypoints after the airborne start: latitude,
longitude, altitude and speed (both may be blank; shown in the scenario's
units, group D), plus a read-only Climb
column showing the climb or descent rate each leg needs (red when steeper
than MAX_COMFORTABLE_CLIMB_FPM). Rows can be added, removed, reordered,
typed in, or replaced by clicking points on the 2D Map (Pick on Map).

Same interface as the other scenario forms (set_values, apply_to,
show_errors, changed), so scenario_property_pages binds it with
_InfoFormBinding like the Start Position form."""

import math
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitColumn
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.mapping.geo import destination_point_deg, initial_bearing_deg
from fgcore.mapping.scenario_info import ScenarioInfo
from fgcore.mapping.scenario_route import (
    MAX_COMFORTABLE_CLIMB_FPM,
    RouteWaypoint,
    leg_climb_rates_fpm,
    route_profile,
)
from fgcore.units import fmt

# Table columns.
COL_LAT, COL_LON, COL_ALT, COL_SPEED, COL_CLIMB = range(5)
# Altitude and speed are shown in the scenario's units (stored ft, kt).
_ALT_COLUMN = UnitColumn("Altitude", "altitude", "ft")
_SPEED_COLUMN = UnitColumn("Speed", "speed", "kt")
# The read-only Climb column of this table and the planned route table.
CLIMB_COLUMN = UnitColumn("Climb", "climb", "ft/min")


def signed_climb_text(climb_fpm: float | None) -> str:
    """A leg's climb (ft/min) as Climb-column text in the current units,
    with + for climbing; "" for None."""
    if climb_fpm is None:
        return ""
    return ("+" if climb_fpm >= 0 else "") + CLIMB_COLUMN.text(climb_fpm)


def _headers() -> list[str]:
    return ["Lat (°)", "Lon (°)", _ALT_COLUMN.header(), _SPEED_COLUMN.header(), CLIMB_COLUMN.header()]
# How far past the last point Add puts a new waypoint.
_ADD_STEP_KM = 5.0
_WARNING_BRUSH = QBrush(QColor("#d9534f"))


def _cell_number(text: str) -> float | None:
    """A cell's value: None when blank, the number when it reads as one,
    NaN otherwise (validate_route reports NaN as out of range)."""
    text = text.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return math.nan


def _format(value: float | None, decimals: int) -> str:
    return "" if value is None else f"{value:.{decimals}f}"


class ScenarioRouteForm(QWidget):
    changed = Signal()
    # Pick on Map was pressed: MainWindow arms the map's route builder and
    # sends the clicked points back through set_picked_points.
    pick_on_map_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        # The scenario's start point, altitude, speed and heading, kept from
        # set_values for the Climb column and for where Add puts a point.
        self._start = None
        self._filling = False

        self.table = QTableWidget(0, COL_CLIMB + 1)
        self.table.setHorizontalHeaderLabels(_headers())
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self.table.verticalHeader().setVisible(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.itemChanged.connect(self._on_item_changed)

        self.add_button = QPushButton("Add")
        self.remove_button = QPushButton("Remove")
        self.up_button = QPushButton("Move Up")
        self.down_button = QPushButton("Move Down")
        self.pick_button = QPushButton("Pick on Map...")
        self.pick_button.setToolTip("Click the points on the 2D Map, then right-click > Finish Route")
        self.add_button.clicked.connect(self._on_add)
        self.remove_button.clicked.connect(self._on_remove)
        self.up_button.clicked.connect(lambda: self._move_selected(-1))
        self.down_button.clicked.connect(lambda: self._move_selected(1))
        self.pick_button.clicked.connect(self.pick_on_map_requested)

        buttons = QHBoxLayout()
        for button in (self.add_button, self.remove_button, self.up_button, self.down_button):
            buttons.addWidget(button)
        buttons.addStretch(1)
        buttons.addWidget(self.pick_button)

        hint = QLabel(
            "Blank altitude: filled in evenly between its neighbours. Blank speed: the previous leg's speed. "
            "The last waypoint is the end; its altitude is the end altitude."
        )
        hint.setWordWrap(True)
        self._error_label = make_error_label()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(hint)
        layout.addWidget(self.table, 1)
        layout.addWidget(self._error_label)
        layout.addLayout(buttons)

    # --- the scenario form interface -----------------------------------

    def set_values(self, info: ScenarioInfo) -> None:
        """Fills the table from info.route without emitting `changed`."""
        position = info.start_position
        self._start = position
        self._fill_rows(
            [(w.lat, w.lon, w.altitude_ft, w.speed_kt) for w in info.route]
        )

    def apply_to(self, info: ScenarioInfo) -> ScenarioInfo:
        """A copy of info with the table's route."""
        return replace(info, route=self.route())

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.table, self._error_label, errors.get("route"))

    # --- used by MainWindow --------------------------------------------

    def set_picked_points(self, points: list[tuple[float, float]]) -> None:
        """Replaces every row with the points clicked on the map (altitude
        and speed blank), then emits `changed`."""
        self._fill_rows([(lat, lon, None, None) for lat, lon in points])
        self.changed.emit()

    def route(self) -> tuple[RouteWaypoint, ...]:
        """The table read as waypoints. Unreadable numbers become NaN, which
        validation reports; a blank lat or lon is NaN too."""
        waypoints = []
        for row in range(self.table.rowCount()):
            lat, lon = (_cell_number(self._text(row, col)) for col in (COL_LAT, COL_LON))
            altitude = _ALT_COLUMN.value(self.table.item(row, COL_ALT))
            speed = _SPEED_COLUMN.value(self.table.item(row, COL_SPEED))
            waypoints.append(RouteWaypoint(
                math.nan if lat is None else lat, math.nan if lon is None else lon, altitude, speed,
            ))
        return tuple(waypoints)

    # --- internals -----------------------------------------------------

    def _text(self, row: int, col: int) -> str:
        item = self.table.item(row, col)
        return item.text() if item is not None else ""

    def _on_units_changed(self, _units=None) -> None:
        """The scenario's units changed: new headers, altitude and speed
        re-shown (stored numbers unchanged), Climb rewritten."""
        self.table.setHorizontalHeaderLabels(_headers())
        self._filling = True
        try:
            for row in range(self.table.rowCount()):
                _ALT_COLUMN.rerender(self.table.item(row, COL_ALT))
                _SPEED_COLUMN.rerender(self.table.item(row, COL_SPEED))
        finally:
            self._filling = False
        self._refresh_climb()

    def _fill_rows(self, rows: list[tuple[float, float, float | None, float | None]]) -> None:
        """Rebuilds the table from (lat, lon, altitude, speed) rows without
        emitting `changed`, then refreshes the Climb column."""
        self._filling = True
        try:
            self.table.setRowCount(0)
            for lat, lon, altitude, speed in rows:
                self._append_row(lat, lon, altitude, speed)
        finally:
            self._filling = False
        self._refresh_climb()

    def _append_row(self, lat: float, lon: float, altitude: float | None, speed: float | None) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        self.table.setItem(row, COL_LAT, QTableWidgetItem(_format(lat, 5)))
        self.table.setItem(row, COL_LON, QTableWidgetItem(_format(lon, 5)))
        self.table.setItem(row, COL_ALT, _ALT_COLUMN.item(altitude))
        self.table.setItem(row, COL_SPEED, _SPEED_COLUMN.item(speed))
        climb = QTableWidgetItem("")
        # Read-only: computed from the other columns.
        climb.setFlags(climb.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(row, COL_CLIMB, climb)

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        """A typed edit: refresh the Climb column and report the change.
        Ignores the Climb column's own updates and table rebuilds."""
        if self._filling or item.column() == COL_CLIMB:
            return
        self._refresh_climb()
        self.changed.emit()

    def _refresh_climb(self) -> None:
        """Fills the Climb column from the route profile, red when a leg is
        steeper than MAX_COMFORTABLE_CLIMB_FPM. Blank for every row while
        any position is unreadable or there is no airborne start point."""
        route = self.route()
        rates: list[float] = []
        start = self._start
        readable = all(math.isfinite(w.lat) and math.isfinite(w.lon) for w in route) and all(
            v is None or math.isfinite(v) for w in route for v in (w.altitude_ft, w.speed_kt)
        )
        if start is not None and start.lat is not None and start.lon is not None and readable:
            profile = route_profile(start.lat, start.lon, start.altitude_ft, start.speed_kt, route)
            rates = leg_climb_rates_fpm(profile)
        self._filling = True
        try:
            for row in range(self.table.rowCount()):
                item = self.table.item(row, COL_CLIMB)
                if row < len(rates):
                    item.setText(signed_climb_text(rates[row]))
                    steep = abs(rates[row]) > MAX_COMFORTABLE_CLIMB_FPM
                    item.setForeground(_WARNING_BRUSH if steep else QBrush())
                    item.setToolTip(
                        f"Steeper than {fmt(MAX_COMFORTABLE_CLIMB_FPM, 'climb', 'ft/min')}: "
                        "the aircraft may arrive off its altitude"
                        if steep else ""
                    )
                else:
                    item.setText("")
                    item.setToolTip("")
        finally:
            self._filling = False

    def _on_add(self) -> None:
        """Adds a waypoint _ADD_STEP_KM past the last point, continuing the
        last leg's direction (the start heading for the first waypoint)."""
        route = [w for w in self.route() if math.isfinite(w.lat) and math.isfinite(w.lon)]
        start = self._start
        if start is None or start.lat is None or start.lon is None:
            return
        previous = (start.lat, start.lon)
        bearing = start.heading_deg
        if route:
            before = (route[-2].lat, route[-2].lon) if len(route) > 1 else previous
            previous = (route[-1].lat, route[-1].lon)
            bearing = initial_bearing_deg(*before, *previous)
        lat, lon = destination_point_deg(*previous, bearing, _ADD_STEP_KM)
        self._filling = True
        try:
            self._append_row(lat, lon, None, None)
        finally:
            self._filling = False
        self.table.selectRow(self.table.rowCount() - 1)
        self._refresh_climb()
        self.changed.emit()

    def _on_remove(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        self.table.removeRow(row)
        self._refresh_climb()
        self.changed.emit()

    def _move_selected(self, step: int) -> None:
        """Swaps the selected row with the one above (-1) or below (+1)."""
        row = self.table.currentRow()
        target = row + step
        if row < 0 or not 0 <= target < self.table.rowCount():
            return
        # Swap the cells themselves, so altitude/speed keep their exact stored numbers.
        self._filling = True
        try:
            for c in (COL_LAT, COL_LON, COL_ALT, COL_SPEED):
                a, b = self.table.takeItem(row, c), self.table.takeItem(target, c)
                self.table.setItem(row, c, b)
                self.table.setItem(target, c, a)
        finally:
            self._filling = False
        self.table.selectRow(target)
        self._refresh_climb()
        self.changed.emit()
