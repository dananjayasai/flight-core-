"""InsertObjectDialog - Insert > Insert Object... (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 7), laid out like STK's
Insert STK Objects dialog: object types on the left, insert methods on
the right.

Left, Scenario Objects: Aircraft (airborne emitter), Facility (ground
radar site), Ship, Marine craft, Waypoint, Destination. Left, Attached
Objects: Radar and EOIR Sensor, greyed out until Phase 0b. Right, Select
a Method:
- Click on 2D Map (default): the dialog closes and the next click on the
  2D map places the object.
- Define Properties: latitude and longitude typed in.
- From Airport Database: at an airport from FlightCore's offline list.
- Insert Default: at the centre of the 2D map with the Platform Library's
  defaults, without opening Properties.
Aircraft also take an altitude. Not every method fits every type
(methods_for_kind): Waypoint has no Insert Default, because it always
asks for the altitude and speed to fly to it (ruling 27), and a
Destination is always an airport (ruling 28).

The dialog only collects the choice. MainWindow._insert_object creates
the object."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QCompleter, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QRadioButton, QStackedWidget, QVBoxLayout, QWidget,
)

from fgcore.gui.icons import icon
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.scenario_forms import AirportChoice
from fgcore.mapping.models import MarkerKind

METHOD_MAP_CLICK = "map_click"
METHOD_DEFINE = "define"
METHOD_AIRPORT = "airport"
METHOD_DEFAULT = "default"
DEFAULT_AIRBORNE_ALTITUDE_FT = 3000.0
PHASE_0B_TOOLTIP = "Coming in the next update (Phase 0b)"
_ALTITUDE_TOOLTIP = "Altitude the aircraft starts at"

# (kind, label, icon name), in list order. The label is also the base of
# new object names ("Facility 1").
OBJECT_TYPES = (
    (MarkerKind.EMITTER_AIRBORNE, "Aircraft", "aircraft"),
    (MarkerKind.EMITTER_STATIC, "Facility", "facility"),
    (MarkerKind.EMITTER_SHIP, "Ship", "ship"),
    (MarkerKind.EMITTER_MARINE, "Marine craft", "marine"),
    (MarkerKind.WAYPOINT, "Waypoint", "waypoint"),
    (MarkerKind.DESTINATION, "Destination", "destination"),
)
KIND_LABELS = {kind: label for kind, label, _icon_name in OBJECT_TYPES}
_ATTACHED_TYPES = (("radar", "Radar", "radar"), ("eoir", "EOIR Sensor", "sensor"))
_METHODS = (
    (METHOD_MAP_CLICK, "Click on 2D Map", "After Insert, click the 2D map where the object goes. Esc cancels."),
    (METHOD_DEFINE, "Define Properties", "Type the position. The Properties window opens next."),
    (METHOD_AIRPORT, "From Airport Database", "Place it at an airport from FlightCore's airport list."),
    (METHOD_DEFAULT, "Insert Default",
     "Place it at the centre of the 2D map with the Platform Library's defaults. Properties don't open."),
)
_METHOD_DESCRIPTIONS = {key: description for key, _text, description in _METHODS}
_ALL_METHODS = tuple(key for key, _text, _description in _METHODS)
_METHODS_BY_KIND = {
    MarkerKind.WAYPOINT: (METHOD_MAP_CLICK, METHOD_DEFINE, METHOD_AIRPORT),
    MarkerKind.DESTINATION: (METHOD_AIRPORT,),
}


def unique_object_name(base: str, existing_names) -> str:
    """base plus the lowest number not already used: "Facility 1",
    "Facility 2", ... (ruling 29)."""
    taken = set(existing_names)
    number = 1
    while f"{base} {number}" in taken:
        number += 1
    return f"{base} {number}"


def methods_for_kind(kind: MarkerKind) -> tuple[str, ...]:
    """The insert methods offered for kind, in dialog order."""
    return _METHODS_BY_KIND.get(kind, _ALL_METHODS)


def _coordinate_spin(minimum: float, maximum: float, value: float) -> QDoubleSpinBox:
    """A latitude or longitude spin box for the Define Properties page:
    limited to minimum..maximum degrees, six decimals (about 0.1 m), a
    0.01 degree arrow step, and value filled in to start with."""
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(6)
    spin.setSingleStep(0.01)
    spin.setValue(value)
    return spin


class InsertObjectDialog(QDialog):
    """The Insert Object dialog. The left list holds the object types
    (two bold, unselectable section headers, the six scenario object
    types, then the greyed-out Phase 0b attachments); the right side holds
    one radio button per insert method, a page of inputs for the chosen
    method (a QStackedWidget), and the aircraft altitude. Choosing a type
    enables only the methods that fit it. Insert checks the chosen method's
    inputs and closes the dialog with Accepted; the caller then reads
    selected_kind, method, position, altitude_ft and airport."""

    def __init__(
        self,
        airports: list[AirportChoice],
        default_position: tuple[float, float],
        initial_kind: MarkerKind | None = None,
        parent=None,
    ):
        """airports fills the From Airport Database box,
        default_position (lat, lon) pre-fills the Define Properties
        spin boxes (MainWindow passes the 2D map's centre), and
        initial_kind is the type chosen when the dialog opens (Aircraft if
        None), so the Insert menu's per-type entries can open it with
        their type already chosen."""
        super().__init__(parent)
        self.setWindowTitle("Insert Object")
        self.setObjectName("insertObjectDialog")
        self.resize(640, 420)
        self._airports = airports

        # -- left: object types ------------------------------------------------
        self._kind_list = QListWidget()
        self._kind_list.setObjectName("insertObjectList")
        self._kind_items: dict[MarkerKind, QListWidgetItem] = {}
        self._attached_items: dict[str, QListWidgetItem] = {}
        self._add_header("Scenario Objects")
        for kind, label, icon_name in OBJECT_TYPES:
            item = QListWidgetItem(icon(icon_name), label)
            item.setData(Qt.UserRole, kind)
            self._kind_list.addItem(item)
            self._kind_items[kind] = item
        self._add_header("Attached Objects")
        for key, label, icon_name in _ATTACHED_TYPES:
            item = QListWidgetItem(icon(icon_name), label)
            # Disabled, so it is greyed and can't be chosen; item views
            # still show a disabled item's tooltip.
            item.setFlags(Qt.NoItemFlags)
            item.setToolTip(PHASE_0B_TOOLTIP)
            self._kind_list.addItem(item)
            self._attached_items[key] = item
        self._kind_list.currentItemChanged.connect(self._on_kind_changed)
        self._kind_list.itemDoubleClicked.connect(self._on_item_double_clicked)

        # -- right: methods and their inputs -----------------------------------
        method_box = QGroupBox("Select a Method")
        method_layout = QVBoxLayout(method_box)
        self._method_group = QButtonGroup(self)
        self._method_buttons: dict[str, QRadioButton] = {}
        for key, text, description in _METHODS:
            button = QRadioButton(text)
            button.setToolTip(description)
            button.toggled.connect(self._on_method_toggled)
            self._method_group.addButton(button)
            self._method_buttons[key] = button
            method_layout.addWidget(button)
        self._method_description = QLabel()
        self._method_description.setObjectName("mutedLabel")
        self._method_description.setWordWrap(True)
        method_layout.addWidget(self._method_description)

        lat, lon = default_position
        self._lat_spin = _coordinate_spin(-90.0, 90.0, lat)
        self._lon_spin = _coordinate_spin(-180.0, 180.0, lon)
        define_page = QWidget()
        define_form = QFormLayout(define_page)
        define_form.addRow("Latitude (deg):", self._lat_spin)
        define_form.addRow("Longitude (deg):", self._lon_spin)

        self._airport_combo = QComboBox()
        self._airport_combo.setEditable(True)
        self._airport_combo.setInsertPolicy(QComboBox.NoInsert)
        for choice in airports:
            self._airport_combo.addItem(choice.label, choice)
        completer = QCompleter([choice.label for choice in airports], self._airport_combo)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        self._airport_combo.setCompleter(completer)
        self._airport_combo.setCurrentIndex(-1)
        self._airport_error = make_error_label()
        airport_page = QWidget()
        airport_form = QFormLayout(airport_page)
        airport_form.addRow("Airport:", self._airport_combo)
        airport_form.addRow("", self._airport_error)

        # One page of inputs per method; Click on 2D Map and Insert Default
        # need none beyond the description.
        self._pages = QStackedWidget()
        self._page_index: dict[str, int] = {}
        for key, page in ((METHOD_MAP_CLICK, QWidget()), (METHOD_DEFINE, define_page),
                          (METHOD_AIRPORT, airport_page), (METHOD_DEFAULT, QWidget())):
            self._page_index[key] = self._pages.addWidget(page)

        self._altitude_spin = QDoubleSpinBox()
        self._altitude_spin.setRange(100.0, 60000.0)
        self._altitude_spin.setDecimals(0)
        self._altitude_spin.setSingleStep(500.0)
        self._altitude_spin.setSuffix(" ft")
        self._altitude_spin.setValue(DEFAULT_AIRBORNE_ALTITUDE_FT)
        self._altitude_spin.setToolTip(_ALTITUDE_TOOLTIP)
        altitude_form = QFormLayout()
        altitude_form.addRow("Altitude (aircraft):", self._altitude_spin)

        right = QVBoxLayout()
        right.addWidget(method_box)
        right.addWidget(self._pages)
        right.addLayout(altitude_form)
        right.addStretch(1)
        columns = QHBoxLayout()
        columns.addWidget(self._kind_list, stretch=1)
        columns.addLayout(right, stretch=1)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self._insert_button = buttons.button(QDialogButtonBox.Ok)
        self._insert_button.setText("Insert")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(columns, stretch=1)
        layout.addWidget(buttons)

        self.select_kind(initial_kind or MarkerKind.EMITTER_AIRBORNE)

    def _add_header(self, text: str) -> None:
        """A bold, unselectable section title in the type list."""
        item = QListWidgetItem(text)
        font = QFont(item.font())
        font.setBold(True)
        item.setFont(font)
        item.setFlags(Qt.ItemIsEnabled)
        self._kind_list.addItem(item)

    # -- choice ----------------------------------------------------------------

    def select_kind(self, kind: MarkerKind) -> None:
        """Makes kind's row the current one in the type list, which runs
        _on_kind_changed (allowed methods, altitude) as a click would."""
        self._kind_list.setCurrentItem(self._kind_items[kind])

    def selected_kind(self) -> MarkerKind | None:
        """The object type of the list's current row, or None when the
        current row is a section header (the arrow keys and a click can
        land on one) or nothing is current."""
        item = self._kind_list.currentItem()
        data = item.data(Qt.UserRole) if item is not None else None
        return data if isinstance(data, MarkerKind) else None

    def set_method(self, key: str) -> None:
        """Checks key's radio button (one of the METHOD_* constants). The
        button group unchecks the others, and _on_method_toggled shows
        that method's input page and description."""
        self._method_buttons[key].setChecked(True)

    def method(self) -> str | None:
        """The METHOD_* key of the checked radio button, or None if none
        is checked (only possible before the first select_kind)."""
        return next((key for key, button in self._method_buttons.items() if button.isChecked()), None)

    def position(self) -> tuple[float, float]:
        """The Define Properties latitude and longitude."""
        return self._lat_spin.value(), self._lon_spin.value()

    def altitude_ft(self) -> float:
        """The Altitude (aircraft) value in feet. The caller uses it only
        for an aircraft; it keeps its value while greyed out for other
        types."""
        return self._altitude_spin.value()

    def airport(self) -> AirportChoice | None:
        """The airport whose list label, or just ICAO code, is typed in the
        airport box; None if it matches none."""
        text = self._airport_combo.currentText().strip()
        if not text:
            return None
        index = self._airport_combo.findText(text, Qt.MatchFixedString)
        if index >= 0:
            return self._airport_combo.itemData(index)
        return next((choice for choice in self._airports if choice.icao.upper() == text.upper()), None)

    # -- reactions -------------------------------------------------------------

    def _on_kind_changed(self, current, _previous) -> None:
        """Runs whenever the list's current row changes. On a section
        header (no object type) it disables Insert, with a tooltip saying
        why, and leaves the methods as they were. On an object type it
        enables Insert, enables only the methods that fit this type
        (falling back to its first method if the checked one doesn't fit),
        and enables Altitude for aircraft only; every disabled control's
        tooltip says why it is disabled."""
        kind = self.selected_kind()
        self._insert_button.setEnabled(kind is not None)
        self._insert_button.setToolTip("" if kind is not None else "Insert - choose an object type first")
        if kind is None:
            return
        allowed = methods_for_kind(kind)
        for key, button in self._method_buttons.items():
            enabled = key in allowed
            button.setEnabled(enabled)
            button.setToolTip(_METHOD_DESCRIPTIONS[key] if enabled else f"Not available for {KIND_LABELS[kind]}")
        if self.method() not in allowed:
            self.set_method(allowed[0])
        is_aircraft = kind is MarkerKind.EMITTER_AIRBORNE
        self._altitude_spin.setEnabled(is_aircraft)
        self._altitude_spin.setToolTip(_ALTITUDE_TOOLTIP if is_aircraft else f"{_ALTITUDE_TOOLTIP} - aircraft only")

    def _on_method_toggled(self, checked: bool) -> None:
        """Connected to every method radio button's toggled signal. On the
        newly checked button (checked is True) it shows that method's
        input page and its description; the matching unchecked call from
        the previous button is ignored."""
        if not checked:
            return
        key = self.method()
        self._pages.setCurrentIndex(self._page_index[key])
        self._method_description.setText(_METHOD_DESCRIPTIONS[key])

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        """Double-clicking an object type inserts it with the chosen method, as in STK."""
        if isinstance(item.data(Qt.UserRole), MarkerKind):
            self.accept()

    def accept(self) -> None:
        """Insert (and a double-click on a type). Does nothing while a
        section header is current, so the caller never gets an Accepted
        dialog without an object type. For From Airport Database it shows
        "Choose an airport from the list." under the airport box and keeps
        the dialog open until the text matches an airport; otherwise it
        clears that message and closes the dialog with Accepted."""
        if self.selected_kind() is None:
            return
        if self.method() == METHOD_AIRPORT and self.airport() is None:
            set_field_error(self._airport_combo, self._airport_error, "Choose an airport from the list.")
            return
        set_field_error(self._airport_combo, self._airport_error, None)
        super().accept()
