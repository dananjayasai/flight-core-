"""The two scenario forms shared by the New Scenario wizard and the
Properties window (docs/superpowers/specs/2026-12-06-stk-style-workspace-
design.md, sections 2 and 4), so neither form is ever built twice:

- ScenarioBasicForm: name, description, folder (optional) and the time
  period in UTC.
- StartPositionForm: the SUT aircraft and where the SUT starts, either on
  a runway at an airport from our offline airport list, or airborne at a
  position, altitude, speed and heading.

Both forms only read and write ScenarioInfo values (apply_to returns an
updated copy). Validation is fgcore.mapping.scenario_info.
validate_scenario_info; show_errors puts each message under its field."""

from dataclasses import dataclass, replace
from datetime import datetime, timezone

from PySide6.QtCore import QDateTime, Qt, QTimeZone, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QCompleter, QDateTimeEdit, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
    QLabel, QLineEdit, QPlainTextEdit, QPushButton, QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from fgcore.gui.unit_widgets import UnitSpin
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.mapping.airports import load_major_airports
from fgcore.mapping.scenario_info import ScenarioInfo, StartPosition

_UTC = QTimeZone.utc()
_DATETIME_FORMAT = "dd MMM yyyy  HH:mm:ss 'UTC'"
DEFAULT_AIRBORNE_ALTITUDE_FT = 3000.0
DEFAULT_AIRBORNE_SPEED_KT = 250.0


@dataclass(frozen=True)
class AirportChoice:
    icao: str
    name: str
    lat: float
    lon: float

    @property
    def label(self) -> str:
        return f"{self.icao}  {self.name}"


def airport_choices() -> list[AirportChoice]:
    """Our offline airport list (fgcore/data/major_airports.csv through
    load_major_airports, whose marker names are "ICAO Name"), sorted by
    ICAO code."""
    choices = []
    for marker in load_major_airports():
        icao, _, name = marker.name.partition(" ")
        choices.append(AirportChoice(icao.strip(), name.strip(), marker.lat, marker.lon))
    return sorted(choices, key=lambda c: c.icao)


def to_qdatetime(dt: datetime) -> QDateTime:
    """A Python aware datetime as a UTC QDateTime (whole seconds)."""
    return QDateTime.fromSecsSinceEpoch(int(dt.timestamp()), _UTC)


def from_qdatetime(qdt: QDateTime) -> datetime:
    """A QDateTime as an aware UTC Python datetime (whole seconds)."""
    return datetime.fromtimestamp(qdt.toSecsSinceEpoch(), tz=timezone.utc)


def _utc_edit() -> QDateTimeEdit:
    """A date/time editor that shows and edits UTC, with a calendar popup."""
    edit = QDateTimeEdit()
    edit.setTimeZone(_UTC)
    edit.setDisplayFormat(_DATETIME_FORMAT)
    edit.setCalendarPopup(True)
    return edit


def _spin(minimum: float, maximum: float, decimals: int, suffix: str, value: float = 0.0) -> QDoubleSpinBox:
    """A double spin box with the given range, decimals, unit suffix and start value."""
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setSuffix(suffix)
    spin.setValue(value)
    return spin


def _with_error(field: QWidget, error_label: QLabel) -> QWidget:
    """field with its error label directly under it, as one form cell."""
    cell = QWidget()
    layout = QVBoxLayout(cell)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(2)
    layout.addWidget(field)
    layout.addWidget(error_label)
    return cell


class ScenarioBasicForm(QWidget):
    """Name, description, folder and UTC start/stop. show_folder=False
    hides the folder row (the Properties window: an open scenario's
    folder is its file's folder, changed only by Save As).

    The fields sit in two groups, stacked in this widget: group("description")
    (name, description, folder) and group("time") (start, stop). The
    Scenario Properties window puts each group on its own page (Basic >
    Description, Basic > Time); the New Scenario wizard shows the form
    whole."""

    changed = Signal()

    def __init__(self, show_folder: bool = True, parent=None):
        super().__init__(parent)
        self._show_folder = show_folder
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("For example: Western sector run 1")
        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText("Optional notes about this scenario")
        self.description_edit.setFixedHeight(64)
        self.folder_edit = QLineEdit()
        browse_button = QPushButton("Browse...")
        browse_button.clicked.connect(self._on_browse_folder)
        self.start_edit = _utc_edit()
        self.stop_edit = _utc_edit()
        self._error_labels = {key: make_error_label() for key in ("name", "folder", "stop_utc")}

        folder_row = QWidget()
        folder_layout = QHBoxLayout(folder_row)
        folder_layout.setContentsMargins(0, 0, 0, 0)
        folder_layout.setSpacing(8)
        folder_layout.addWidget(self.folder_edit, stretch=1)
        folder_layout.addWidget(browse_button)

        self._groups = {name: QWidget() for name in ("description", "time")}
        form = QFormLayout(self._groups["description"])
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("Name:", _with_error(self.name_edit, self._error_labels["name"]))
        form.addRow("Description:", self.description_edit)
        if show_folder:
            form.addRow("Location:", _with_error(folder_row, self._error_labels["folder"]))
        else:
            # The folder row is never laid out, so give it (and the folder
            # edit inside it) a parent: without one Python frees it as soon
            # as __init__ returns and set_values would hit a deleted widget.
            folder_row.setParent(self)
            folder_row.hide()
        form = QFormLayout(self._groups["time"])
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("Start (UTC):", self.start_edit)
        form.addRow("Stop (UTC):", _with_error(self.stop_edit, self._error_labels["stop_utc"]))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self._groups["description"])
        layout.addWidget(self._groups["time"])

        self.name_edit.textChanged.connect(self.changed)
        self.description_edit.textChanged.connect(self.changed)
        self.folder_edit.textChanged.connect(self.changed)
        self.start_edit.dateTimeChanged.connect(self.changed)
        self.stop_edit.dateTimeChanged.connect(self.changed)

    def group(self, name: str) -> QWidget:
        """The "description" or "time" group widget (see the class
        docstring). Adding it to another layout moves it out of this form."""
        return self._groups[name]

    def _on_browse_folder(self) -> None:
        """Lets the user pick the scenario folder in a directory chooser."""
        path = QFileDialog.getExistingDirectory(self, "Choose the scenario folder", self.folder_edit.text())
        if path:
            self.folder_edit.setText(path)

    def set_values(self, info: ScenarioInfo) -> None:
        """Fills every field from info without emitting `changed`."""
        widgets = (self.name_edit, self.description_edit, self.folder_edit, self.start_edit, self.stop_edit)
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self.name_edit.setText(info.name)
            self.description_edit.setPlainText(info.description)
            self.folder_edit.setText(info.folder)
            self.start_edit.setDateTime(to_qdatetime(info.start_utc))
            self.stop_edit.setDateTime(to_qdatetime(info.stop_utc))
        finally:
            for widget in widgets:
                widget.blockSignals(False)

    def apply_to(self, info: ScenarioInfo) -> ScenarioInfo:
        """A copy of info with this form's fields. The folder is only taken
        from the form when the folder row is shown."""
        return replace(
            info,
            name=self.name_edit.text().strip(),
            description=self.description_edit.toPlainText().strip(),
            folder=self.folder_edit.text().strip() if self._show_folder else info.folder,
            start_utc=from_qdatetime(self.start_edit.dateTime()),
            stop_utc=from_qdatetime(self.stop_edit.dateTime()),
        )

    def show_errors(self, errors: dict[str, str]) -> None:
        """Shows each message under its field and clears fields not in errors."""
        set_field_error(self.name_edit, self._error_labels["name"], errors.get("name"))
        set_field_error(self.folder_edit, self._error_labels["folder"], errors.get("folder"))
        set_field_error(self.stop_edit, self._error_labels["stop_utc"], errors.get("stop_utc"))


class StartPositionForm(QWidget):
    """SUT aircraft plus the start position. The runway page takes an
    airport (typed or picked, matched against our airport list by ICAO or
    name) and an optional runway; the airborne page takes lat/lon (filled
    from the chosen airport until edited), altitude, speed and heading."""

    changed = Signal()

    def __init__(self, aircraft_ids: list[str], airports: list[AirportChoice], parent=None):
        super().__init__(parent)
        self._airports = list(airports)
        self.aircraft_combo = QComboBox()
        self.aircraft_combo.setEditable(True)
        self.aircraft_combo.setInsertPolicy(QComboBox.NoInsert)
        self.aircraft_combo.addItems(aircraft_ids)

        self.runway_radio = QRadioButton("On a runway")
        self.airborne_radio = QRadioButton("Airborne")
        self.runway_radio.setChecked(True)
        mode_group = QButtonGroup(self)
        mode_group.addButton(self.runway_radio)
        mode_group.addButton(self.airborne_radio)

        self.airport_combo = QComboBox()
        self.airport_combo.setEditable(True)
        self.airport_combo.setInsertPolicy(QComboBox.NoInsert)
        for choice in self._airports:
            self.airport_combo.addItem(choice.label, choice)
        completer = QCompleter([c.label for c in self._airports], self.airport_combo)
        completer.setFilterMode(Qt.MatchContains)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.airport_combo.setCompleter(completer)
        self.runway_edit = QLineEdit()
        self.runway_edit.setPlaceholderText("Active runway (FlightGear chooses)")

        self.lat_spin = _spin(-90.0, 90.0, 5, " °")
        self.lon_spin = _spin(-180.0, 180.0, 5, " °")
        # Start altitude and speed follow the scenario's units (stored in ft and kt).
        self.altitude_spin = UnitSpin("altitude", "ft", 0.0, 60000.0)
        self.altitude_spin.set_value_stored(DEFAULT_AIRBORNE_ALTITUDE_FT)
        self.speed_spin = UnitSpin("speed", "kt", 0.0, 2000.0)
        self.speed_spin.set_value_stored(DEFAULT_AIRBORNE_SPEED_KT)
        self.heading_spin = _spin(0.0, 359.9, 1, " °")
        self._error_labels = {
            key: make_error_label() for key in ("airport", "start_point", "altitude_ft", "speed_kt", "heading_deg")
        }
        # The airborne lat/lon follow the chosen airport until the user
        # edits either spin box by hand.
        self._airborne_point_edited = False
        # An airport ICAO loaded from a scenario that isn't in our airport
        # list; see set_values and selected_airport.
        self._fallback_airport: AirportChoice | None = None
        self._fallback_point_known = False

        runway_page = QWidget()
        runway_form = QFormLayout(runway_page)
        runway_form.setContentsMargins(0, 0, 0, 0)
        runway_form.setSpacing(8)
        runway_form.addRow("Runway:", self.runway_edit)

        airborne_page = QWidget()
        airborne_form = QFormLayout(airborne_page)
        airborne_form.setContentsMargins(0, 0, 0, 0)
        airborne_form.setSpacing(8)
        point_row = QWidget()
        point_layout = QHBoxLayout(point_row)
        point_layout.setContentsMargins(0, 0, 0, 0)
        point_layout.setSpacing(8)
        point_layout.addWidget(QLabel("Lat"))
        point_layout.addWidget(self.lat_spin)
        point_layout.addWidget(QLabel("Lon"))
        point_layout.addWidget(self.lon_spin)
        airborne_form.addRow("Position:", _with_error(point_row, self._error_labels["start_point"]))
        airborne_form.addRow("Altitude:", _with_error(self.altitude_spin, self._error_labels["altitude_ft"]))
        airborne_form.addRow("Speed:", _with_error(self.speed_spin, self._error_labels["speed_kt"]))
        airborne_form.addRow("Heading:", _with_error(self.heading_spin, self._error_labels["heading_deg"]))

        self._mode_stack = QStackedWidget()
        self._mode_stack.addWidget(runway_page)
        self._mode_stack.addWidget(airborne_page)

        mode_row = QWidget()
        mode_layout = QHBoxLayout(mode_row)
        mode_layout.setContentsMargins(0, 0, 0, 0)
        mode_layout.setSpacing(16)
        mode_layout.addWidget(self.runway_radio)
        mode_layout.addWidget(self.airborne_radio)
        mode_layout.addStretch(1)

        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(8)
        form.addRow("SUT aircraft:", self.aircraft_combo)
        form.addRow("Airport:", _with_error(self.airport_combo, self._error_labels["airport"]))
        form.addRow("Start:", mode_row)
        form.addRow(self._mode_stack)

        self.runway_radio.toggled.connect(self._on_mode_toggled)
        self.airport_combo.currentIndexChanged.connect(self._on_airport_changed)
        # Typing an ICAO by hand changes the text without changing the index.
        self.airport_combo.currentTextChanged.connect(self._on_airport_text_changed)
        self.lat_spin.valueChanged.connect(self._on_point_edited)
        self.lon_spin.valueChanged.connect(self._on_point_edited)
        for signal in (
            self.aircraft_combo.currentTextChanged, self.airport_combo.currentTextChanged,
            self.runway_edit.textChanged, self.altitude_spin.valueChanged, self.speed_spin.valueChanged,
            self.heading_spin.valueChanged,
        ):
            signal.connect(self.changed)

    def _on_mode_toggled(self, runway_checked: bool) -> None:
        """Shows the runway or airborne page to match the chosen mode."""
        self._mode_stack.setCurrentIndex(0 if runway_checked else 1)
        self.changed.emit()

    def _on_point_edited(self, _value: float) -> None:
        """Remembers that the user typed their own airborne point."""
        self._airborne_point_edited = True
        self.changed.emit()

    def _on_airport_changed(self, _index: int) -> None:
        """Re-fills the airborne point from the newly chosen airport."""
        self._fill_point_from_airport()
        self.changed.emit()

    def _on_airport_text_changed(self, _text: str) -> None:
        """Re-fills the airborne point when typed text resolves to an airport."""
        self._fill_point_from_airport()

    def _fill_point_from_airport(self) -> None:
        """Copies the chosen airport's reference point into the airborne
        lat/lon, unless the user has already typed their own point."""
        airport = self.selected_airport()
        if airport is None or self._airborne_point_edited:
            return
        if airport is self._fallback_airport and not self._fallback_point_known:
            return
        for spin, value in ((self.lat_spin, airport.lat), (self.lon_spin, airport.lon)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

    def selected_airport(self) -> AirportChoice | None:
        """The airport matching the combo's text: an exact item label, or a
        leading ICAO code typed by hand (case-insensitive). An ICAO that
        set_values loaded but our list lacks is kept as a fallback entry and
        still resolves while the text names it, so editing such a scenario
        doesn't erase its airport. None when nothing matches."""
        text = self.airport_combo.currentText().strip()
        if not text:
            return None
        index = self.airport_combo.findText(text)
        if index >= 0:
            return self.airport_combo.itemData(index)
        code = text.split()[0].upper()
        listed = next((c for c in self._airports if c.icao == code), None)
        if listed is None and self._fallback_airport is not None and code == self._fallback_airport.icao.upper():
            return self._fallback_airport
        return listed

    def set_values(self, info: ScenarioInfo) -> None:
        """Fills every field from info without emitting `changed`."""
        position = info.start_position
        self._fallback_airport = None
        self._fallback_point_known = False
        icao = position.airport_icao.strip()
        if icao and not any(c.icao == icao for c in self._airports):
            self._fallback_point_known = position.lat is not None and position.lon is not None
            self._fallback_airport = AirportChoice(
                icao, icao, position.lat if self._fallback_point_known else 0.0,
                position.lon if self._fallback_point_known else 0.0,
            )
        self.blockSignals(True)
        try:
            self.aircraft_combo.setCurrentText(info.sut_aircraft)
            match = next((c for c in self._airports if c.icao == position.airport_icao), None)
            self.airport_combo.setCurrentText(match.label if match is not None else position.airport_icao)
            self.runway_edit.setText(position.runway)
            (self.runway_radio if position.mode == "runway" else self.airborne_radio).setChecked(True)
            self._mode_stack.setCurrentIndex(0 if position.mode == "runway" else 1)
            if position.mode == "airborne" and position.lat is not None and position.lon is not None:
                for spin, value in ((self.lat_spin, position.lat), (self.lon_spin, position.lon)):
                    spin.blockSignals(True)
                    spin.setValue(value)
                    spin.blockSignals(False)
                self._airborne_point_edited = True
                self.altitude_spin.set_value_stored(position.altitude_ft)
                self.speed_spin.set_value_stored(position.speed_kt)
                self.heading_spin.setValue(position.heading_deg)
            else:
                self._airborne_point_edited = False
                self._fill_point_from_airport()
        finally:
            self.blockSignals(False)

    def apply_to(self, info: ScenarioInfo) -> ScenarioInfo:
        """A copy of info with this form's aircraft and start position."""
        airport = self.selected_airport()
        icao = airport.icao if airport is not None else ""
        known_point = airport is not None and (airport is not self._fallback_airport or self._fallback_point_known)
        if self.runway_radio.isChecked():
            position = StartPosition(
                mode="runway", airport_icao=icao, runway=self.runway_edit.text().strip().upper(),
                lat=airport.lat if known_point else None, lon=airport.lon if known_point else None,
            )
        else:
            position = StartPosition(
                mode="airborne", airport_icao=icao, lat=self.lat_spin.value(), lon=self.lon_spin.value(),
                altitude_ft=self.altitude_spin.value_stored(), speed_kt=self.speed_spin.value_stored(),
                heading_deg=self.heading_spin.value(),
            )
        return replace(info, sut_aircraft=self.aircraft_combo.currentText().strip(), start_position=position)

    def show_errors(self, errors: dict[str, str]) -> None:
        """Shows each message under its field and clears fields not in errors."""
        set_field_error(self.airport_combo, self._error_labels["airport"], errors.get("airport"))
        set_field_error(self.lat_spin, self._error_labels["start_point"], errors.get("start_point"))
        set_field_error(self.altitude_spin, self._error_labels["altitude_ft"], errors.get("altitude_ft"))
        set_field_error(self.speed_spin, self._error_labels["speed_kt"], errors.get("speed_kt"))
        set_field_error(self.heading_spin, self._error_labels["heading_deg"], errors.get("heading_deg"))
