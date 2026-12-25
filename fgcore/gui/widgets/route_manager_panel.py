"""Route Manager: drives FlightGear's own built-in route manager via its
documented property-based command interface - no Nasal, no dialog, no
custom flight-plan engine of our own. See controller.py's ROUTE_MANAGER_*
constants for the exact property paths and the append/@clear/@insertN:/
@deleteN/@pop command language.

The full multi-waypoint table is best-effort (see controller.py's note on
ROUTE_MANAGER_ROUTE_WP_PATH_FMT) - refreshed on demand via the Refresh
button rather than continuously polled, since probing ~10 waypoints x 3
fields on every tick would be a lot of telnet traffic for something that
only changes when you actually edit the route.
"""

import re

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCompleter,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.autopilot.controller import (
    ROUTE_MANAGER_ACTIVE_PATH,
    ROUTE_MANAGER_CRUISE_ALTITUDE_PATH,
    ROUTE_MANAGER_CRUISE_SPEED_PATH,
    ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH,
    ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH,
    ROUTE_MANAGER_DESTINATION_AIRPORT_PATH,
    ROUTE_MANAGER_DESTINATION_RUNWAY_PATH,
    ROUTE_MANAGER_DISTANCE_REMAINING_PATH,
    ROUTE_MANAGER_ETE_PATH,
    ROUTE_MANAGER_FLIGHT_TIME_PATH,
    ROUTE_MANAGER_NEXT_WP_DIST_PATH,
    ROUTE_MANAGER_NEXT_WP_ETA_PATH,
    ROUTE_MANAGER_NEXT_WP_ID_PATH,
    ROUTE_MANAGER_TOTAL_DISTANCE_PATH,
)
from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitColumn, unit_label
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.units import unit_of

# FlightGear's route manager works in kt, ft and nm; these show and read its
# numbers in the scenario's units (group D). FlightGear still gets kt/ft.
_CRUISE_SPEED = UnitColumn("Speed", "speed", "kt")
_CRUISE_ALTITUDE = UnitColumn("Altitude", "altitude", "ft")
_WAYPOINT_DIST = UnitColumn("Dist", "distance", "nmi", 1)
from fgcore.mapping.airports import load_major_airports

_WP_ROW_RE = re.compile(r"/autopilot/route-manager/route/wp\[(\d+)\]/(id|dist|eta)")

_STATUS_LABEL_PATHS = {
    ROUTE_MANAGER_TOTAL_DISTANCE_PATH: "total_distance",
    ROUTE_MANAGER_DISTANCE_REMAINING_PATH: "distance_remaining",
    ROUTE_MANAGER_ETE_PATH: "ete",
    ROUTE_MANAGER_FLIGHT_TIME_PATH: "flight_time",
    ROUTE_MANAGER_NEXT_WP_ID_PATH: "next_id",
    ROUTE_MANAGER_NEXT_WP_DIST_PATH: "next_dist",
    ROUTE_MANAGER_NEXT_WP_ETA_PATH: "next_eta",
    ROUTE_MANAGER_ACTIVE_PATH: "active",
}


class RouteManagerPanel(QWidget):
    departure_set_requested = Signal(str, str)  # airport, runway
    destination_set_requested = Signal(str, str)  # airport, runway
    cruise_set_requested = Signal(float, float)  # speed-kt, altitude-ft
    waypoint_command_requested = Signal(str)  # raw command, see module docstring
    activate_requested = Signal(bool)
    ils_approach_requested = Signal(bool)
    refresh_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._status_labels: dict[str, QLabel] = {}

        # -- airport picker (search-as-you-type). The map's marker-store-
        # backed list stays limited to user-added points and emitters;
        # airports are shown separately as a zoom-gated reference layer
        # (MapView.set_reference_markers()) rather than flooding that list.
        # This search field is the way to find and add an airport to a
        # route. --------------------------------------

        self._airports = load_major_airports()
        airport_labels = [a.name for a in self._airports]  # "ICAO Full Name"
        self._airport_search = QLineEdit()
        self._airport_search.setPlaceholderText("Search airport by name or ICAO...")
        completer = QCompleter(airport_labels, self)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self._airport_search.setCompleter(completer)

        airport_add_route_btn = QPushButton("Add to Route")
        airport_add_route_btn.clicked.connect(self._on_airport_add_to_route)
        airport_set_dest_btn = QPushButton("Set as Destination")
        airport_set_dest_btn.clicked.connect(self._on_airport_set_destination)

        airport_row = QHBoxLayout()
        airport_row.addWidget(self._airport_search, stretch=1)
        airport_row.addWidget(airport_add_route_btn)
        airport_row.addWidget(airport_set_dest_btn)

        # Shown under the search row when Add to Route / Set as Destination
        # finds no usable airport in it (set_field_error), cleared on the
        # next valid use.
        self._airport_error = make_error_label()
        airport_group = QGroupBox(f"Airports ({len(self._airports)} loaded)")
        airport_layout = QVBoxLayout(airport_group)
        airport_layout.addLayout(airport_row)
        airport_layout.addWidget(self._airport_error)
        self._airport_group = airport_group

        # -- departure / destination -----------------------------------------

        self._departure_airport = QLineEdit()
        self._departure_airport.setPlaceholderText("VABB")
        self._departure_runway = QLineEdit()
        self._departure_runway.setPlaceholderText("27")
        departure_set_btn = QPushButton("Set")
        departure_set_btn.clicked.connect(
            lambda: self.departure_set_requested.emit(
                self._departure_airport.text().strip(), self._departure_runway.text().strip()
            )
        )
        departure_row = QHBoxLayout()
        departure_row.addWidget(QLabel("Airport:"))
        departure_row.addWidget(self._departure_airport)
        departure_row.addWidget(QLabel("Rwy:"))
        departure_row.addWidget(self._departure_runway)
        departure_row.addWidget(departure_set_btn)
        departure_group = QGroupBox("Departure")
        departure_group.setLayout(departure_row)

        self._destination_airport = QLineEdit()
        self._destination_airport.setPlaceholderText("VIDP")
        self._destination_runway = QLineEdit()
        self._destination_runway.setPlaceholderText("29")
        destination_set_btn = QPushButton("Set")
        destination_set_btn.clicked.connect(
            lambda: self.destination_set_requested.emit(
                self._destination_airport.text().strip(), self._destination_runway.text().strip()
            )
        )
        destination_row = QHBoxLayout()
        destination_row.addWidget(QLabel("Airport:"))
        destination_row.addWidget(self._destination_airport)
        destination_row.addWidget(QLabel("Rwy:"))
        destination_row.addWidget(self._destination_runway)
        destination_row.addWidget(destination_set_btn)
        destination_group = QGroupBox("Destination")
        destination_group.setLayout(destination_row)

        # -- cruise -------------------------------------------------------------

        self._cruise_speed = QLineEdit()
        self._cruise_altitude = QLineEdit()
        cruise_set_btn = QPushButton("Set")
        cruise_set_btn.clicked.connect(self._on_cruise_set)
        cruise_row = QHBoxLayout()
        cruise_row.addWidget(unit_label("Speed", "speed"))
        cruise_row.addWidget(self._cruise_speed)
        cruise_row.addWidget(unit_label("Altitude", "altitude"))
        cruise_row.addWidget(self._cruise_altitude)
        cruise_row.addWidget(cruise_set_btn)
        # Shown under the cruise row when Set finds a value that isn't a
        # number (set_field_error marks both fields), cleared on the next
        # valid Set.
        self._cruise_error = make_error_label()
        cruise_group = QGroupBox("Cruise")
        cruise_layout = QVBoxLayout(cruise_group)
        cruise_layout.addLayout(cruise_row)
        cruise_layout.addWidget(self._cruise_error)

        # Departure, Destination and Cruise are stacked, not side by side:
        # this panel is shown on the SUT Properties window's Route page,
        # which is about 530 px wide, and three groups in a row need far
        # more than that.
        top_row = QVBoxLayout()
        top_row.addWidget(departure_group)
        top_row.addWidget(destination_group)
        top_row.addWidget(cruise_group)

        # -- status ---------------------------------------------------------------

        status_form = QFormLayout()
        for key, label_text in (
            ("total_distance", "Total distance:"),
            ("distance_remaining", "Distance remaining:"),
            ("ete", "ETE:"),
            ("flight_time", "Flight time:"),
            ("next_id", "Next waypoint:"),
            ("next_dist", "Next waypoint distance:"),
            ("next_eta", "Next waypoint ETA:"),
            ("active", "Route active:"),
        ):
            value_label = QLabel("--")
            value_label.setObjectName("telemetryValue")
            self._status_labels[key] = value_label
            status_form.addRow(label_text, value_label)

        refresh_btn = QPushButton("Refresh Status")
        refresh_btn.clicked.connect(self.refresh_requested)
        self._activate_btn = QPushButton("Activate Route")
        self._activate_btn.setCheckable(True)
        self._activate_btn.toggled.connect(self._on_activate_toggled)
        self._ils_approach_btn = QPushButton("Fly ILS Approach")
        self._ils_approach_btn.setCheckable(True)
        self._ils_approach_btn.setToolTip(
            "Couples the autopilot to the tuned ILS (NAV1 course + glideslope) toward the "
            "destination. Does NOT flare or land - hands control back automatically once "
            "altitude AGL drops below the decision height (see status bar/Console for exactly "
            "when). NAV1 must already be tuned to the destination's ILS frequency/course; most "
            "aircraft (fighters included) have no autoland logic of their own."
        )
        self._ils_approach_btn.toggled.connect(self._on_ils_approach_toggled)

        status_buttons_row = QHBoxLayout()
        status_buttons_row.addWidget(refresh_btn)
        status_buttons_row.addWidget(self._activate_btn)
        status_buttons_row.addWidget(self._ils_approach_btn)
        status_buttons_row.addStretch(1)

        status_group = QGroupBox("Route Status")
        status_layout = QVBoxLayout(status_group)
        status_layout.addLayout(status_form)
        status_layout.addLayout(status_buttons_row)

        # -- waypoint entry + table -------------------------------------------

        self._waypoint_input = QLineEdit()
        self._waypoint_input.setPlaceholderText('e.g. "VABB@900" or "72.3,19.1@2000" - see tooltip')
        self._waypoint_input.setToolTip(
            "Format: airport|fix|nav|lon,lat with optional @alt, e.g. \"VABB@900\".\n"
            "Lon,lat can be signed, NSEW, or degrees/minutes.\n"
            "Any location can be offset by a radial/distance in nm, e.g. DCS/45/10."
        )
        add_btn = QPushButton("Add")
        add_btn.clicked.connect(self._on_add_waypoint)
        clear_btn = QPushButton("Clear All")
        clear_btn.clicked.connect(self._on_clear_all)
        remove_first_btn = QPushButton("Remove First")
        remove_first_btn.clicked.connect(lambda: self.waypoint_command_requested.emit("@pop"))

        waypoint_entry_row = QHBoxLayout()
        waypoint_entry_row.addWidget(QLabel("Waypoint:"))
        waypoint_entry_row.addWidget(self._waypoint_input, stretch=1)
        waypoint_entry_row.addWidget(add_btn)
        waypoint_entry_row.addWidget(remove_first_btn)
        waypoint_entry_row.addWidget(clear_btn)

        self._waypoint_table = QTableWidget(0, 3)
        # The last cruise speed/altitude FlightGear reported (kt, ft), re-shown on a units switch.
        self._cruise_from_fg: dict[QLineEdit, float] = {}
        self._on_units_changed()
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self._waypoint_table.verticalHeader().setVisible(False)
        self._waypoint_table.setEditTriggers(QTableWidget.NoEditTriggers)
        header = self._waypoint_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)

        waypoint_group = QGroupBox("Waypoints (best-effort table - see Refresh Status)")
        waypoint_layout = QVBoxLayout(waypoint_group)
        waypoint_layout.addLayout(waypoint_entry_row)
        waypoint_layout.addWidget(self._waypoint_table)

        layout = QVBoxLayout(self)
        layout.addWidget(airport_group)
        layout.addLayout(top_row)
        layout.addWidget(status_group)
        layout.addWidget(waypoint_group, stretch=1)

    # -- outgoing actions -------------------------------------------------------

    def _selected_airport_icao(self) -> str | None:
        """The ICAO code in the airport search box: the first word of a
        completer entry ("VABB Mumbai...") or a bare ICAO typed directly.
        An empty box or a first word that isn't 3-4 letters/digits shows
        the problem under the search box and returns None; a valid one
        clears that message."""
        text = self._airport_search.text().strip()
        if not text:
            set_field_error(self._airport_search, self._airport_error, "Search for and select an airport first.")
            return None
        icao = text.split(" ", 1)[0].upper()
        if not (icao.isalnum() and 3 <= len(icao) <= 4):
            set_field_error(
                self._airport_search, self._airport_error,
                f"'{text}' doesn't look like a valid airport - pick one from the search list.",
            )
            return None
        set_field_error(self._airport_search, self._airport_error, None)
        return icao

    def _on_airport_add_to_route(self) -> None:
        icao = self._selected_airport_icao()
        if icao is not None:
            self.waypoint_command_requested.emit(icao)
            self._airport_search.clear()

    def _on_airport_set_destination(self) -> None:
        icao = self._selected_airport_icao()
        if icao is not None:
            self.destination_set_requested.emit(icao, "")

    def _on_units_changed(self, _units=None) -> None:
        """The scenario's units changed: placeholders, the Dist header and
        cells, and the cruise fields (from FlightGear's last values) re-shown."""
        self._cruise_speed.setPlaceholderText(unit_of("speed"))
        self._cruise_altitude.setPlaceholderText(unit_of("altitude"))
        self._waypoint_table.setHorizontalHeaderLabels(["#", "Waypoint", _WAYPOINT_DIST.header()])
        for row in range(self._waypoint_table.rowCount()):
            _WAYPOINT_DIST.rerender(self._waypoint_table.item(row, 2))
        for edit, column in ((self._cruise_speed, _CRUISE_SPEED), (self._cruise_altitude, _CRUISE_ALTITUDE)):
            if edit in self._cruise_from_fg:
                edit.setText(column.text(self._cruise_from_fg[edit]))

    def _on_cruise_set(self) -> None:
        """Cruise Set: sends the speed and altitude, typed in the scenario's
        units, as kt and ft (an empty field counts as 0). A field that
        isn't a number gets a red border and the message under the cruise
        row instead, and nothing is sent."""
        values = []
        for edit, column in ((self._cruise_speed, _CRUISE_SPEED), (self._cruise_altitude, _CRUISE_ALTITUDE)):
            try:
                values.append(column.parse(edit.text().strip() or "0"))
            except ValueError:
                values.append(None)
        message = "Speed and altitude must be numbers." if None in values else None
        # Each field's red border follows its own value; the one message
        # label under the row shows whenever either is wrong.
        for edit, value in zip((self._cruise_speed, self._cruise_altitude), values):
            set_field_error(edit, self._cruise_error, message if value is None else None)
        set_field_error(self._cruise_speed if values[0] is None else self._cruise_altitude, self._cruise_error, message)
        if message is None:
            self.cruise_set_requested.emit(*values)

    def _on_add_waypoint(self) -> None:
        text = self._waypoint_input.text().strip()
        if not text:
            return
        self.waypoint_command_requested.emit(text)
        self._waypoint_input.clear()

    def _on_clear_all(self) -> None:
        answer = QMessageBox.question(self, "Clear Route", "Clear the entire route? This cannot be undone.")
        if answer == QMessageBox.Yes:
            self.waypoint_command_requested.emit("@clear")

    def _on_activate_toggled(self, checked: bool) -> None:
        self._activate_btn.setText("Deactivate Route" if checked else "Activate Route")
        self.activate_requested.emit(checked)

    def _on_ils_approach_toggled(self, checked: bool) -> None:
        self._ils_approach_btn.setText("Flying ILS Approach..." if checked else "Fly ILS Approach")
        self.ils_approach_requested.emit(checked)

    def set_ils_approach_active(self, active: bool) -> None:
        """Called by MainWindow when the approach engages/disengages,
        including the automatic decision-height disengage - keeps the
        button's checked state honest without re-emitting the request."""
        self._ils_approach_btn.blockSignals(True)
        self._ils_approach_btn.setChecked(active)
        self._ils_approach_btn.blockSignals(False)
        self._ils_approach_btn.setText("Flying ILS Approach..." if active else "Fly ILS Approach")

    def set_route_active_ui(self, active: bool) -> None:
        """Called by MainWindow when the route is auto-activated (e.g.
        right-click "Add Waypoint Here" - the aircraft should head there on
        its own, not wait for a separate manual Activate click) - keeps the
        button's checked state honest without re-emitting activate_requested."""
        self._activate_btn.blockSignals(True)
        self._activate_btn.setChecked(active)
        self._activate_btn.blockSignals(False)
        self._activate_btn.setText("Deactivate Route" if active else "Activate Route")

    # -- incoming results (routed by MainWindow from AutopilotController) -----

    def apply_result(self, path: str, value: str) -> bool:
        """Returns True if this path belonged to the route manager (so
        MainWindow knows not to also try routing it elsewhere)."""
        status_key = _STATUS_LABEL_PATHS.get(path)
        if status_key is not None:
            self._status_labels[status_key].setText(value if value.strip() else "--")
            return True

        wp_match = _WP_ROW_RE.match(path)
        if wp_match is not None:
            row_index, field = int(wp_match.group(1)), wp_match.group(2)
            self._set_waypoint_cell(row_index, field, value)
            return True

        if path == ROUTE_MANAGER_DEPARTURE_AIRPORT_PATH:
            self._departure_airport.setText(value)
            return True
        if path == ROUTE_MANAGER_DEPARTURE_RUNWAY_PATH:
            self._departure_runway.setText(value)
            return True
        if path == ROUTE_MANAGER_DESTINATION_AIRPORT_PATH:
            self._destination_airport.setText(value)
            return True
        if path == ROUTE_MANAGER_DESTINATION_RUNWAY_PATH:
            self._destination_runway.setText(value)
            return True
        if path == ROUTE_MANAGER_CRUISE_SPEED_PATH:
            self._show_cruise(self._cruise_speed, _CRUISE_SPEED, value)
            return True
        if path == ROUTE_MANAGER_CRUISE_ALTITUDE_PATH:
            self._show_cruise(self._cruise_altitude, _CRUISE_ALTITUDE, value)
            return True
        return False

    def _show_cruise(self, edit: QLineEdit, column: UnitColumn, value: str) -> None:
        """Shows FlightGear's cruise value (kt or ft) in the scenario's
        units; text that isn't a number is shown as it came."""
        try:
            self._cruise_from_fg[edit] = float(value)
        except ValueError:
            self._cruise_from_fg.pop(edit, None)
            edit.setText(value)
            return
        edit.setText(column.text(self._cruise_from_fg[edit]))

    def _set_waypoint_cell(self, row_index: int, field: str, value: str) -> None:
        if not value.strip():
            return
        while self._waypoint_table.rowCount() <= row_index:
            new_row = self._waypoint_table.rowCount()
            self._waypoint_table.insertRow(new_row)
            self._waypoint_table.setItem(new_row, 0, QTableWidgetItem(str(new_row + 1)))
        if field == "id":
            self._waypoint_table.setItem(row_index, 1, QTableWidgetItem(value))
        elif field == "dist":
            try:
                item = _WAYPOINT_DIST.item(float(value))  # FlightGear gives nm
            except ValueError:
                item = QTableWidgetItem(value)
            self._waypoint_table.setItem(row_index, 2, item)

    def clear_waypoint_table(self) -> None:
        self._waypoint_table.setRowCount(0)
