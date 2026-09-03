from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fgcore.autopilot.controller import (
    ALTITUDE_LOCK_PATH,
    ALTITUDE_MODES,
    HEADING_LOCK_PATH,
    HEADING_MODES,
    SPEED_LOCK_PATH,
    SPEED_MODES,
)

# Polled live so each row's status line reflects what FlightGear's
# autopilot is actually doing, not just the last command we sent - see
# MainWindow._poll_autopilot_state. Only the lock (mode) properties are
# polled, not every mode's target property - which one is even meaningful
# depends on which mode is active, and the value the row already shows is
# what we last commanded, which is enough without adding a poll path per
# mode per axis.
LIVE_POLL_PATHS = (HEADING_LOCK_PATH, ALTITUDE_LOCK_PATH, SPEED_LOCK_PATH)


class _AxisModeRow(QWidget):
    """One autopilot axis (Heading / Altitude / Speed): a dropdown of the
    real, mutually-exclusive modes FlightGear's own generic autopilot
    offers for that axis (matches its actual Autopilot Settings dialog -
    see controller.py's HEADING_MODES/ALTITUDE_MODES/SPEED_MODES), a
    target value, Apply, and a live status line."""

    apply_clicked = Signal(str, object, float)  # mode_value ("" = Off), target_path (str|None), target_value

    def __init__(self, label: str, modes: dict[str, tuple[str, str | None]], parent=None):
        super().__init__(parent)
        self._modes = modes

        self._mode_combo = QComboBox()
        self._mode_combo.addItem("Off", ("", None))
        for name, (mode_value, target_path) in modes.items():
            self._mode_combo.addItem(name, (mode_value, target_path))

        self._value_widget = QDoubleSpinBox()
        self._value_widget.setRange(-99999, 99999)
        self._value_widget.setDecimals(1)

        self._apply_button = QPushButton("Apply")
        self._apply_button.clicked.connect(self._on_apply)

        self._live_label = QLabel("FG: --")
        self._live_label.setObjectName("apLiveReadout")

        # Two lines rather than one long row: the mode names are wordy
        # ("NAV1 CDI Course", "Mach (Pitch)") and a single-row layout with
        # label+combo+spinbox+button+status needed more width than the side
        # panel had, forcing the splitter to be dragged wider just to see
        # Apply/the live readout. Wrapping keeps every row inside the
        # panel's normal width with nothing to drag into view.
        mode_line = QHBoxLayout()
        mode_line.setContentsMargins(0, 0, 0, 0)
        axis_label = QLabel(label)
        axis_label.setObjectName("apAxisLabel")
        axis_label.setMinimumWidth(56)
        mode_line.addWidget(axis_label)
        mode_line.addWidget(self._mode_combo, stretch=1)

        value_line = QHBoxLayout()
        value_line.setContentsMargins(0, 0, 0, 0)
        value_line.addWidget(self._value_widget)
        value_line.addWidget(self._apply_button)
        value_line.addWidget(self._live_label, stretch=1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(mode_line)
        layout.addLayout(value_line)

    def _on_apply(self) -> None:
        mode_value, target_path = self._mode_combo.currentData()
        self.apply_clicked.emit(mode_value, target_path, self._value_widget.value())

    def set_value_display(self, value: float) -> None:
        """Updates just the target-value spinbox, without touching the mode
        dropdown or sending anything - used when a value is set out-of-band
        (e.g. Fly To setting the heading bug) and the row should reflect it
        without implying a mode got engaged."""
        self._value_widget.setValue(value)

    def set_mode_selection(self, name: str, target_value: float) -> None:
        """Syncs this row's OWN dropdown+value fields to reflect a mode
        engaged OUT-OF-BAND (Fly To / a SUT pattern engaging Heading Bug
        or Speed Hold on this row's behalf, not the user pressing this
        row's own Apply button) - session 41, user ask: "set it up
        everything in the autopilot for the sut so people dont get
        confused with whats happening". Without this, the dropdown stayed
        wherever a human last left it (often "Off") even while the "FG:"
        readout right next to it (set_live_lock_value, polled from
        FlightGear's own real state) correctly showed the real engaged
        mode - a real, confirmed source of "why does this say Off but
        it's clearly doing something" confusion. blockSignals so this
        never re-fires apply_clicked (would otherwise silently re-submit
        the same command - harmless, but pointless and easy to mistake
        for an infinite loop if it ever wasn't)."""
        index = self._mode_combo.findText(name)
        if index < 0:
            return
        self._mode_combo.blockSignals(True)
        self._mode_combo.setCurrentIndex(index)
        self._mode_combo.blockSignals(False)
        self._value_widget.setValue(target_value)

    def set_live_lock_value(self, raw_lock: str) -> None:
        raw_lock = raw_lock.strip()
        if not raw_lock:
            self._live_label.setText("FG: OFF")
            return
        for name, (mode_value, _target_path) in self._modes.items():
            if mode_value == raw_lock:
                self._live_label.setText(f"FG: {name}")
                return
        self._live_label.setText(f"FG: {raw_lock}")  # unrecognized mode string - show it raw

    def clear_live_state(self) -> None:
        self._live_label.setText("FG: --")


class AutopilotPanel(QGroupBox):
    heading_apply = Signal(str, object, float)
    altitude_apply = Signal(str, object, float)
    speed_apply = Signal(str, object, float)
    custom_get_requested = Signal(str)
    custom_set_requested = Signal(str, str)

    def __init__(self, parent=None):
        # No title here - the enclosing CollapsibleSection header already
        # shows "Autopilot"; a QGroupBox title would just duplicate it.
        super().__init__(parent)

        heading_row = _AxisModeRow("Heading", HEADING_MODES)
        heading_row.apply_clicked.connect(self.heading_apply)

        altitude_row = _AxisModeRow("Altitude", ALTITUDE_MODES)
        altitude_row.apply_clicked.connect(self.altitude_apply)

        speed_row = _AxisModeRow("Speed", SPEED_MODES)
        speed_row.apply_clicked.connect(self.speed_apply)

        self._rows = {
            HEADING_LOCK_PATH: heading_row,
            ALTITUDE_LOCK_PATH: altitude_row,
            SPEED_LOCK_PATH: speed_row,
        }
        self._heading_row = heading_row

        # -- custom property: raw get/set against any FlightGear property,
        # not just the modes above. Escape hatch for anything without a
        # dedicated control - NAV/flight-director specifics, per-aircraft
        # custom autopilot properties (e.g. the KAP 140's own tree), or just
        # reading any property to sanity-check the telnet link. -----------

        self._custom_query_path: str | None = None

        self._custom_path_edit = QLineEdit()
        self._custom_path_edit.setPlaceholderText("/autopilot/locks/heading")
        self._custom_value_edit = QLineEdit()
        self._custom_value_edit.setPlaceholderText("value (for Set)")
        self._custom_get_button = QPushButton("Get")
        self._custom_get_button.clicked.connect(self._on_custom_get)
        self._custom_set_button = QPushButton("Set")
        self._custom_set_button.clicked.connect(self._on_custom_set)
        self._custom_result_label = QLabel("--")
        self._custom_result_label.setObjectName("apLiveReadout")
        self._custom_result_label.setWordWrap(True)

        custom_row = QHBoxLayout()
        custom_row.addWidget(QLabel("Path:"))
        custom_row.addWidget(self._custom_path_edit, stretch=2)
        custom_row.addWidget(QLabel("Value:"))
        custom_row.addWidget(self._custom_value_edit, stretch=1)
        custom_row.addWidget(self._custom_get_button)
        custom_row.addWidget(self._custom_set_button)

        custom_group = QGroupBox("Custom Property (any FlightGear path)")
        custom_layout = QVBoxLayout(custom_group)
        custom_layout.addLayout(custom_row)
        custom_layout.addWidget(self._custom_result_label)

        layout = QVBoxLayout(self)
        layout.addWidget(heading_row)
        layout.addWidget(altitude_row)
        layout.addWidget(speed_row)
        layout.addWidget(custom_group)

    def _on_custom_get(self) -> None:
        path = self._custom_path_edit.text().strip()
        if not path:
            return
        self._custom_query_path = path
        self._custom_result_label.setText("Waiting for reply...")
        self.custom_get_requested.emit(path)

    def _on_custom_set(self) -> None:
        path = self._custom_path_edit.text().strip()
        if not path:
            return
        value = self._custom_value_edit.text().strip()
        self.custom_set_requested.emit(path, value)
        self._custom_result_label.setText(f"Sent: set {path} {value}")

    def set_custom_path(self, path: str) -> None:
        """Loads a path (e.g. from PropertyTreePanel double-click) into the
        Custom Property Path field, ready for Get/Set - doesn't touch the
        Value field or fire a query itself."""
        self._custom_path_edit.setText(path)

    def apply_custom_result(self, path: str, value: str) -> None:
        if path == self._custom_query_path:
            self._custom_result_label.setText(f"{path} = {value}")

    def apply_live_value(self, path: str, raw_value: str) -> None:
        """Routes one polled telnet property value to the row that displays it."""
        row = self._rows.get(path)
        if row is not None:
            row.set_live_lock_value(raw_value)

    def set_mode_selection(self, lock_path: str, name: str, target_value: float) -> None:
        """Routes an out-of-band mode engagement (Fly To / a SUT pattern,
        via lock_path - HEADING_LOCK_PATH/ALTITUDE_LOCK_PATH/
        SPEED_LOCK_PATH) to the matching row's own set_mode_selection -
        see that method's docstring for why this exists."""
        row = self._rows.get(lock_path)
        if row is not None:
            row.set_mode_selection(name, target_value)

    def clear_live_state(self) -> None:
        for row in self._rows.values():
            row.clear_live_state()

    def display_heading_bug(self, heading_deg: float) -> None:
        """Reflects a heading-bug value set out-of-band (Fly To) in the
        Heading row's spinbox, without touching the mode dropdown or
        sending anything - see AutopilotController.set_heading_bug for why."""
        self._heading_row.set_value_display(heading_deg % 360.0)
