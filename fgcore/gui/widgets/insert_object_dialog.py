"""InsertObjectDialog - Insert > Insert Object... (docs/superpowers/specs/
2026-12-06-stk-style-workspace-design.md, section 7), laid out like STK's
Insert STK Objects dialog: object types on the left, insert methods on
the right.

Left, Scenario Objects: Aircraft (airborne emitter), Facility (ground
radar site), Ship, Marine craft, Waypoint, Destination. Left, Attached
Objects: Radar and Sensor, each with an "Attach to" combo listing the SUT
and every platform. Right, Select a Method:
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

An attached Radar or Sensor has its own three methods: Insert Default
(attach the platform type's default, Properties stay closed), Define
Properties (attach it and open Properties) and From File... (attach a
copy of a saved *.fcatt.json). The dialog validates a chosen file itself
and, if it is missing, unreadable or holds the other type, stays open with
the message under the file box.

The dialog only collects the choice. MainWindow._insert_object creates
the object."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QCompleter, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGroupBox, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QRadioButton,
    QStackedWidget, QVBoxLayout, QWidget,
)

from fgcore.gui.unit_widgets import UnitSpin
from fgcore.units import unit_of
from fgcore.attachments import library
from fgcore.attachments.model import ROLE_JAMMER, Attachment, AttachmentType
from fgcore.gui.icons import icon
from fgcore.gui.widgets.attachment_forms import select_data
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.object_browser_panel import SUT_OBJECT_ID
from fgcore.gui.widgets.scenario_forms import AirportChoice
from fgcore.mapping.models import MarkerKind

METHOD_MAP_CLICK = "map_click"
METHOD_DEFINE = "define"
METHOD_AIRPORT = "airport"
METHOD_DEFAULT = "default"
DEFAULT_AIRBORNE_ALTITUDE_FT = 3000.0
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
# The attached-object types the dialog's "Attached Objects" list and the
# Insert menu offer: (type, label, icon name, role). role is None, or
# ROLE_JAMMER for Jammer: a Transmitter with role jammer (C3 spec 4.7).
ATTACHED_TYPES = ((AttachmentType.RADAR, "Radar", "radar", None), (AttachmentType.SENSOR, "Sensor", "sensor", None),
                  (AttachmentType.ANTENNA, "Antenna", "antenna", None),
                  (AttachmentType.TRANSMITTER, "Transmitter", "transmitter", None),
                  (AttachmentType.RECEIVER, "Receiver", "receiver", None),
                  (AttachmentType.TRANSMITTER, "Jammer", "transmitter", ROLE_JAMMER))
# The list item data role holding an attached row's role (None or ROLE_JAMMER).
_ROLE_ATTACHMENT_ROLE = Qt.UserRole + 1
_METHODS = (
    (METHOD_MAP_CLICK, "Click on 2D Map", "After Insert, click the 2D map where the object goes. Esc cancels."),
    (METHOD_DEFINE, "Define Properties", "Type the position. The Properties window opens next."),
    (METHOD_AIRPORT, "From Airport Database", "Place it at an airport from FlightCore's airport list."),
    (METHOD_DEFAULT, "Insert Default",
     "Place it at the centre of the 2D map with the Platform Library's defaults. Properties don't open."),
)
METHOD_ATTACH_DEFAULT = "attach_default"
METHOD_ATTACH_DEFINE = "attach_define"
METHOD_ATTACH_FILE = "attach_file"
_ATTACH_METHOD_ROWS = (
    (METHOD_ATTACH_DEFAULT, "Insert Default",
     "Attach a default radar, sensor or antenna (a radar or sensor uses the platform type's Platform "
     "Library defaults). Properties don't open."),
    (METHOD_ATTACH_DEFINE, "Define Properties", "Attach a default one, then open its Properties window."),
    (METHOD_ATTACH_FILE, "From File...", "Attach a copy of a saved radar, sensor or antenna (*.fcatt.json) from the "
     "attachment library."),
)
ATTACH_METHODS = tuple(key for key, _text, _description in _ATTACH_METHOD_ROWS)
_METHOD_DESCRIPTIONS = {key: description for key, _text, description in _METHODS + _ATTACH_METHOD_ROWS}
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
    types, then the Radar, Sensor and Antenna attachment types); the right side holds
    one radio button per insert method (four for object types, three for
    attachments), a page of inputs for the chosen method (a QStackedWidget),
    the Attach to choice and the aircraft altitude. Choosing a type shows
    and enables only the methods that fit it. Insert checks the chosen method's
    inputs and closes the dialog with Accepted; the caller then reads
    selected_kind (or selected_attachment_type), method, position,
    altitude_ft, airport, attach_owner_id and loaded_attachment."""

    def __init__(
        self,
        airports: list[AirportChoice],
        default_position: tuple[float, float],
        initial_kind: MarkerKind | None = None,
        parent=None,
        *,
        attach_targets: list[tuple[str, int]] | None = None,
        initial_owner: int | None = None,
        initial_attachment_type: AttachmentType | None = None,
        initial_attachment_role: str | None = None,
    ):
        """airports fills the From Airport Database box,
        default_position (lat, lon) pre-fills the Define Properties
        spin boxes (MainWindow passes the 2D map's centre), and
        initial_kind is the type chosen when the dialog opens (Aircraft if
        None), so the Insert menu's per-type entries can open it with
        their type already chosen. attach_targets holds (label, object id)
        pairs for the Attach to combo, the SUT first (just the SUT if
        None); initial_owner is the one chosen when the dialog opens;
        initial_attachment_type, when given, opens the dialog on that
        attached type instead of an object type (with
        initial_attachment_role ROLE_JAMMER, on Jammer)."""
        super().__init__(parent)
        self.setWindowTitle("Insert Object")
        self.setObjectName("insertObjectDialog")
        self.resize(640, 420)
        self._airports = airports

        # -- left: object types ------------------------------------------------
        self._kind_list = QListWidget()
        self._kind_list.setObjectName("insertObjectList")
        self._kind_items: dict[MarkerKind, QListWidgetItem] = {}
        self._attached_items: dict[tuple[AttachmentType, str | None], QListWidgetItem] = {}
        self._loaded_attachment: Attachment | None = None
        self._add_header("Scenario Objects")
        for kind, label, icon_name in OBJECT_TYPES:
            item = QListWidgetItem(icon(icon_name), label)
            item.setData(Qt.UserRole, kind)
            self._kind_list.addItem(item)
            self._kind_items[kind] = item
        self._add_header("Attached Objects")
        for attachment_type, label, icon_name, role in ATTACHED_TYPES:
            item = QListWidgetItem(icon(icon_name), label)
            item.setData(Qt.UserRole, attachment_type)
            item.setData(_ROLE_ATTACHMENT_ROLE, role)
            self._kind_list.addItem(item)
            self._attached_items[(attachment_type, role)] = item
        self._kind_list.currentItemChanged.connect(self._on_kind_changed)
        self._kind_list.itemDoubleClicked.connect(self._on_item_double_clicked)

        # -- right: methods and their inputs -----------------------------------
        method_box = QGroupBox("Select a Method")
        method_layout = QVBoxLayout(method_box)
        self._method_group = QButtonGroup(self)
        self._method_buttons: dict[str, QRadioButton] = {}
        for key, text, description in _METHODS + _ATTACH_METHOD_ROWS:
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

        self._file_edit = QLineEdit()
        self._file_edit.setPlaceholderText("Choose a .fcatt.json file")
        browse_button = QPushButton("Browse...")
        browse_button.clicked.connect(self._on_browse_file)
        file_row = QHBoxLayout()
        file_row.addWidget(self._file_edit, stretch=1)
        file_row.addWidget(browse_button)
        self._file_error = make_error_label()
        file_page = QWidget()
        file_form = QFormLayout(file_page)
        file_form.addRow("File:", file_row)
        file_form.addRow("", self._file_error)

        # One page of inputs per method; the methods that need none beyond
        # the description (Click on 2D Map, Insert Default and the two
        # attach ones besides From File...) get an empty page.
        self._pages = QStackedWidget()
        self._page_index: dict[str, int] = {}
        for key, page in ((METHOD_MAP_CLICK, QWidget()), (METHOD_DEFINE, define_page),
                          (METHOD_AIRPORT, airport_page), (METHOD_DEFAULT, QWidget()),
                          (METHOD_ATTACH_DEFAULT, QWidget()), (METHOD_ATTACH_DEFINE, QWidget()),
                          (METHOD_ATTACH_FILE, file_page)):
            self._page_index[key] = self._pages.addWidget(page)

        # Shown in the scenario's altitude unit, stored in ft.
        self._altitude_spin = UnitSpin("altitude", "ft", 100.0, 60000.0)
        self._altitude_spin.setSingleStep(500.0 if unit_of("altitude") == "ft" else 100.0)
        self._altitude_spin.set_value_stored(DEFAULT_AIRBORNE_ALTITUDE_FT)
        self._altitude_spin.setToolTip(_ALTITUDE_TOOLTIP)
        self._attach_combo = QComboBox()
        for label, object_id in attach_targets or [("SUT", SUT_OBJECT_ID)]:
            self._attach_combo.addItem(label, object_id)
        select_data(self._attach_combo, initial_owner)
        self._altitude_form = QFormLayout()
        self._altitude_form.addRow("Attach to:", self._attach_combo)
        self._altitude_form.addRow("Altitude (aircraft):", self._altitude_spin)

        right = QVBoxLayout()
        right.addWidget(method_box)
        right.addWidget(self._pages)
        right.addLayout(self._altitude_form)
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

        if initial_attachment_type is not None:
            self.select_attachment_type(initial_attachment_type, initial_attachment_role)
        else:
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

    def select_attachment_type(self, attachment_type: AttachmentType, role: str | None = None) -> None:
        """Makes an attached type's row current, as a click would (role
        ROLE_JAMMER: the Jammer row)."""
        self._kind_list.setCurrentItem(self._attached_items[(attachment_type, role)])

    def selected_attachment_type(self) -> AttachmentType | None:
        """The attached type of the current row (Jammer: Transmitter), else None."""
        item = self._kind_list.currentItem()
        data = item.data(Qt.UserRole) if item is not None else None
        return data if isinstance(data, AttachmentType) else None

    def selected_role(self) -> str | None:
        """ROLE_JAMMER while the Jammer row is current, else None."""
        item = self._kind_list.currentItem()
        return item.data(_ROLE_ATTACHMENT_ROLE) if item is not None and self.selected_attachment_type() else None

    def attach_owner_id(self) -> int | None:
        """The Attach to choice: SUT_OBJECT_ID or a platform's marker id."""
        return self._attach_combo.currentData()

    def loaded_attachment(self) -> Attachment | None:
        """From File...: the attachment read from the chosen file by accept()."""
        return self._loaded_attachment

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
        return self._altitude_spin.value_stored()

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
        header it disables Insert, with a tooltip saying why, and leaves
        the methods as they were. On an attachment type (Radar/Sensor) it
        enables Insert, shows only the three attach methods and the Attach
        to row (hiding Altitude), and falls back to Insert Default if the
        checked method isn't an attach one. On an object type it enables
        Insert, shows the four object methods and Altitude (hiding Attach
        to), enables only the methods that fit this type (falling back to
        its first method if the checked one doesn't fit), and enables
        Altitude for aircraft only; every disabled control's tooltip says
        why it is disabled."""
        kind = self.selected_kind()
        is_attachment = self.selected_attachment_type() is not None
        chosen = kind is not None or is_attachment
        self._insert_button.setEnabled(chosen)
        self._insert_button.setToolTip("" if chosen else "Insert - choose an object type first")
        if not chosen:
            return
        for key, button in self._method_buttons.items():
            button.setHidden(is_attachment != (key in ATTACH_METHODS))
        self._altitude_form.setRowVisible(self._attach_combo, is_attachment)
        self._altitude_form.setRowVisible(self._altitude_spin, not is_attachment)
        if is_attachment:
            for key in ATTACH_METHODS:
                self._method_buttons[key].setEnabled(True)
                self._method_buttons[key].setToolTip(_METHOD_DESCRIPTIONS[key])
            if self.method() not in ATTACH_METHODS:
                self.set_method(METHOD_ATTACH_DEFAULT)
            return
        allowed = methods_for_kind(kind)
        for key, button in self._method_buttons.items():
            if key in ATTACH_METHODS:
                continue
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
        if isinstance(item.data(Qt.UserRole), (MarkerKind, AttachmentType)):
            self.accept()

    def accept(self) -> None:
        """Insert (and a double-click on a type). Does nothing while a
        section header is current, so the caller never gets an Accepted
        dialog without an object or attachment type. For From Airport
        Database it shows "Choose an airport from the list." under the
        airport box and keeps the dialog open until the text matches an
        airport. For From File... it reads the chosen file (_load_chosen_file)
        and stays open on a problem. Otherwise it clears the messages and
        closes the dialog with Accepted."""
        if self.selected_kind() is None and self.selected_attachment_type() is None:
            return
        if self.method() == METHOD_AIRPORT and self.airport() is None:
            set_field_error(self._airport_combo, self._airport_error, "Choose an airport from the list.")
            return
        set_field_error(self._airport_combo, self._airport_error, None)
        if self.method() == METHOD_ATTACH_FILE and not self._load_chosen_file():
            return
        super().accept()

    def _on_browse_file(self) -> None:
        """Browse...: a file picker opened on the attachment library folder
        (created if missing); the chosen path goes into the file box. If
        the folder can't be created (OSError: a read-only location, a full
        disk), the reason is shown under the file box and the picker still
        opens, so a file elsewhere can be chosen."""
        try:
            library.LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            set_field_error(
                self._file_edit, self._file_error, f"Could not create the library folder {library.LIBRARY_DIR}: {exc}",
            )
        path, _filter = QFileDialog.getOpenFileName(
            self, "Attach from file", str(library.LIBRARY_DIR), f"FlightCore attachment (*{library.FILE_SUFFIX})",
        )
        if path:
            self._file_edit.setText(path)

    def _load_chosen_file(self) -> bool:
        """From File...: reads the chosen file into _loaded_attachment.
        On a missing path, an unreadable/invalid file (LibraryFileError's
        message) or a file holding the other type, shows the message under
        the file box and returns False, so the dialog stays open."""
        text = self._file_edit.text().strip()
        message = None
        if not text:
            message = "Choose a .fcatt.json file."
        else:
            try:
                loaded = library.load_from_file(Path(text))
            except library.LibraryFileError as exc:
                message = str(exc)
            else:
                wanted = self.selected_attachment_type()
                if loaded.type is not wanted:
                    message = (f"That file holds a {loaded.type.display_name}, not a {wanted.display_name}. "
                               f"Choose {wanted.display_name} on the left or another file.")
                elif self.selected_role() == ROLE_JAMMER and loaded.transmitter.role != ROLE_JAMMER:
                    message = ("That file holds a communication Transmitter, not a Jammer. Choose Transmitter "
                               "on the left or another file.")
                else:
                    self._loaded_attachment = loaded
        set_field_error(self._file_edit, self._file_error, message)
        return message is None
