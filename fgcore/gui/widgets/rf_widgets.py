"""Shared editors for the detailed RF settings of STK group C (spec
docs/superpowers/specs/2026-12-25-detailed-rf-design.md section 6), used by
the radar, transmitter and receiver Properties pages:

- PolarizationBox: None / Linear (with tilt) / Right-hand / Left-hand
  circular, plus the cross-pol leakage floor for ends that receive;
- GainsLossesTable: STK's "Additional Gains and Losses" - name + dB rows;
- WaveformBox: a radar's pulses per look (a number, or Auto from the scan
  with a dwell time), integration, target model and false-alarm rate;
- ClutterBox: a radar's ground clutter (ground type, gamma, cancellation);
- RfEnvironmentBox: the scenario's rain (on/off, rate, rain top).

Each has a changed signal, value() / set_value() in the plain-dict shapes
of fgcore.attachments.rf_detail, and returns None when left at "not
modelled", so opening and applying an object never adds settings to it.
"""

from __future__ import annotations


from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
    QSpinBox, QTableWidget, QVBoxLayout, QWidget,
)

from fgcore.gui.unit_widgets import UnitSpin
from fgcore.attachments.rf_detail import (
    CLUTTER_RANGES, GROUND_GAMMA_DB, GROUND_LABELS, clutter_value, DEFAULT_POLARIZATION, DEFAULT_WAVEFORM, GAIN_LOSS_RANGE, INTEGRATION_COHERENT, INTEGRATION_NONCOHERENT,
    MAX_GAIN_LOSS_NAME, MAX_GAINS_LOSSES, POL_LHC, POL_LINEAR, POL_RHC, POLARIZATION_RANGES, WAVEFORM_RANGES,
    gains_losses_total, polarization_value, waveform_value,
)
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.attachments.rf_detail import GROUND_SCENARIO, SCENARIO_DEFAULT_GROUND
from fgcore.los.rcs_presets import DEFAULT_SCENARIO_RCS, RCS_PRESETS, SCENARIO_RCS_M2_RANGE
from fgcore.los.rf_environment import DEFAULT_RF_ENVIRONMENT, RF_ENVIRONMENT_RANGES

_POL_CHOICES = ((None, "Not modelled"), (POL_LINEAR, "Linear"), (POL_RHC, "Right-hand circular"),
                (POL_LHC, "Left-hand circular"))
_SWERLING_CHOICES = (
    (0, "Swerling 0 - steady target"),
    (1, "Swerling 1 - slow, many scatterers (aircraft)"),
    (2, "Swerling 2 - fast, many scatterers"),
    (3, "Swerling 3 - slow, one big scatterer"),
    (4, "Swerling 4 - fast, one big scatterer"),
)
_INTEGRATION_CHOICES = ((INTEGRATION_NONCOHERENT, "Non-coherent"), (INTEGRATION_COHERENT, "Coherent"))


def _spin(minimum: float, maximum: float, decimals: int, value: float, tooltip: str, suffix: str = "") -> QDoubleSpinBox:
    """A QDoubleSpinBox with range, decimals, start value, tooltip and unit suffix."""
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setValue(value)
    spin.setToolTip(tooltip)
    if suffix:
        spin.setSuffix(suffix)
    return spin


def _select(combo: QComboBox, data) -> None:
    """Selects the item whose data is data (the first item when none is)."""
    index = combo.findData(data)
    combo.setCurrentIndex(index if index >= 0 else 0)


class PolarizationBox(QWidget):
    """Polarization type, linear tilt (from the horizon) and, when
    show_floor, the cross-pol leakage floor used when this end receives."""

    changed = Signal()

    def __init__(self, show_floor: bool, parent=None):
        super().__init__(parent)
        self._show_floor = show_floor
        self.type_combo = QComboBox()
        for data, text in _POL_CHOICES:
            self.type_combo.addItem(text, data)
        self.type_combo.setToolTip(
            "How the antenna's electric field is oriented. A mismatch with the other end costs signal: "
            "horizontal vs vertical loses almost everything, linear vs circular 3 dB. "
            "Not modelled = no polarization loss (as before).")
        self.tilt_spin = _spin(*POLARIZATION_RANGES["tilt_deg"], 1, 0.0,
                               "Linear polarization angle from the horizon: 0 = horizontal, 90 = vertical.", " °")
        self.floor_spin = _spin(*POLARIZATION_RANGES["floor_db"], 1, DEFAULT_POLARIZATION["floor_db"],
                                "Cross-pol leakage floor: the deepest a polarization mismatch can cut the "
                                "received signal (real antennas always leak a little).", " dB")
        self._form = QFormLayout(self)
        self._form.setContentsMargins(0, 0, 0, 0)
        self._form.addRow("Polarization:", self.type_combo)
        self._form.addRow("Tilt:", self.tilt_spin)
        self._form.addRow("Cross-pol leakage floor:", self.floor_spin)
        self.type_combo.currentIndexChanged.connect(self._on_edit)
        self.tilt_spin.valueChanged.connect(self._on_edit)
        self.floor_spin.valueChanged.connect(self._on_edit)
        self._refresh()

    def _refresh(self) -> None:
        """Shows the tilt only for linear and the floor only when modelled."""
        kind = self.type_combo.currentData()
        self._form.setRowVisible(self.tilt_spin, kind == POL_LINEAR)
        self._form.setRowVisible(self.floor_spin, self._show_floor and kind is not None)

    def _on_edit(self, *_args) -> None:
        self._refresh()
        self.changed.emit()

    def value(self) -> dict | None:
        """None for Not modelled, else {"type", "tilt_deg", "floor_db"}."""
        kind = self.type_combo.currentData()
        if kind is None:
            return None
        return {"type": kind, "tilt_deg": self.tilt_spin.value(), "floor_db": self.floor_spin.value()}

    def set_value(self, polarization: dict | None) -> None:
        """Shows a polarization dict (missing keys = the defaults) without emitting changed."""
        self.blockSignals(True)
        for widget in (self.type_combo, self.tilt_spin, self.floor_spin):
            widget.blockSignals(True)
        try:
            _select(self.type_combo, polarization_value(polarization, "type") if polarization is not None else None)
            self.tilt_spin.setValue(polarization_value(polarization, "tilt_deg"))
            self.floor_spin.setValue(polarization_value(polarization, "floor_db"))
        finally:
            for widget in (self.type_combo, self.tilt_spin, self.floor_spin):
                widget.blockSignals(False)
            self.blockSignals(False)
        self._refresh()


class GainsLossesTable(QWidget):
    """STK's "Additional Gains and Losses": rows of name and dB (negative =
    a loss), Add / Remove, and the total underneath. note: one line of text
    above the table saying where the total applies."""

    changed = Signal()

    def __init__(self, note: str, parent=None):
        super().__init__(parent)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Name", "Gain (dB, negative = loss)"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setMinimumHeight(120)
        self.add_button = QPushButton("Add")
        self.remove_button = QPushButton("Remove")
        self.add_button.setToolTip(f"Add a row (at most {MAX_GAINS_LOSSES}).")
        self.remove_button.setToolTip("Remove the selected row.")
        self.total_label = QLabel()
        self.error_label = make_error_label()
        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        note_label = QLabel(note)
        note_label.setWordWrap(True)
        note_label.setObjectName("mutedLabel")
        layout.addWidget(note_label)
        layout.addWidget(self.table)
        layout.addLayout(buttons)
        layout.addWidget(self.total_label)
        layout.addWidget(self.error_label)
        self.add_button.clicked.connect(lambda: self._add_row("", 0.0, emit=True))
        self.remove_button.clicked.connect(self._remove_row)
        self._refresh()

    def _add_row(self, name: str, db: float, emit: bool) -> None:
        """Appends one row: a name box (at most 40 characters) and a dB spin."""
        if self.table.rowCount() >= MAX_GAINS_LOSSES:
            return
        row = self.table.rowCount()
        self.table.insertRow(row)
        name_edit = QLineEdit(name)
        name_edit.setMaxLength(MAX_GAIN_LOSS_NAME)
        name_edit.setPlaceholderText("e.g. Radome")
        db_spin = _spin(*GAIN_LOSS_RANGE, 2, db, "Gain in dB; a loss is negative.")
        name_edit.textChanged.connect(self._on_edit)
        db_spin.valueChanged.connect(self._on_edit)
        self.table.setCellWidget(row, 0, name_edit)
        self.table.setCellWidget(row, 1, db_spin)
        self._refresh()
        if emit:
            self.changed.emit()

    def _remove_row(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            row = self.table.rowCount() - 1
        if row >= 0:
            self.table.removeRow(row)
            self._refresh()
            self.changed.emit()

    def _on_edit(self, *_args) -> None:
        self._refresh()
        self.changed.emit()

    def _refresh(self) -> None:
        """Rewrites the total and enables Add / Remove."""
        rows = self.value()
        self.total_label.setText(f"Total: {gains_losses_total(rows):+.2f} dB")
        self.add_button.setEnabled(self.table.rowCount() < MAX_GAINS_LOSSES)
        self.remove_button.setEnabled(self.table.rowCount() > 0)

    def value(self) -> list | None:
        """The rows as [{"name", "db"}], or None when there are none."""
        rows = [{"name": self.table.cellWidget(row, 0).text().strip(), "db": self.table.cellWidget(row, 1).value()}
                for row in range(self.table.rowCount())]
        return rows or None

    def set_value(self, rows: list | None) -> None:
        """Shows rows (None = empty) without emitting changed."""
        self.table.setRowCount(0)
        for row in rows or []:
            self._add_row(row["name"], row["db"], emit=False)
        self._refresh()

    def show_error(self, message: str | None) -> None:
        set_field_error(self.table, self.error_label, message)


class WaveformBox(QWidget):
    """A radar's pulses per look, integration, target model and false-alarm
    rate (spec 3.1). The pulse rate and length inputs live in RadarForm,
    beside the RF values they write. auto_available(False) greys out Auto
    (it needs the radar's real RF PRF)."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pulses_spin = QSpinBox()
        self.pulses_spin.setRange(*WAVEFORM_RANGES["n_pulses"])
        self.pulses_spin.setToolTip("Pulses added together for each detection decision (STK's Number of Pulses).")
        self.auto_checkbox = QCheckBox("Auto from the scan")
        self._auto_tip = ("Work the pulse count out as time on target x PRF: beamwidth / scan speed for a "
                          "rotating or sector-scanning antenna, the dwell time otherwise.")
        self.auto_checkbox.setToolTip(self._auto_tip)
        self.dwell_spin = _spin(*WAVEFORM_RANGES["dwell_ms"], 2, DEFAULT_WAVEFORM["dwell_ms"],
                                "Time on target for Auto when the antenna doesn't scan (fixed, tracking).", " ms")
        self.n_used_label = QLabel()
        self.integration_combo = QComboBox()
        for data, text in _INTEGRATION_CHOICES:
            self.integration_combo.addItem(text, data)
        self.integration_combo.setToolTip(
            "Non-coherent: pulse powers are added after detection. Coherent: pulse voltages are added first "
            "(N pulses act like one pulse with N times the SNR).")
        self.swerling_combo = QComboBox()
        for data, text in _SWERLING_CHOICES:
            self.swerling_combo.addItem(text, data)
        self.swerling_combo.setToolTip("How the target's echo fluctuates. Swerling 1 is the usual aircraft model "
                                       "and what FlightCore always used.")
        self.pfa_preset_checkbox = QCheckBox("From the radar type")
        self.pfa_preset_checkbox.setToolTip("Use the radar type preset's false-alarm probability.")
        self.pfa_edit = QLineEdit()
        self.pfa_edit.setToolTip("Probability of false alarm, e.g. 1e-6 (between 1e-12 and 0.1).")
        self.pfa_error = make_error_label()
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        self._form = form
        form.addRow("Number of pulses:", self.pulses_spin)
        form.addRow("", self.auto_checkbox)
        form.addRow("Dwell time:", self.dwell_spin)
        form.addRow("Pulses in use:", self.n_used_label)
        form.addRow("Integration:", self.integration_combo)
        form.addRow("Target model:", self.swerling_combo)
        pfa_row = QHBoxLayout()
        pfa_row.addWidget(self.pfa_preset_checkbox)
        pfa_row.addWidget(self.pfa_edit, 1)
        form.addRow("False-alarm probability:", pfa_row)
        form.addRow("", self.pfa_error)
        for signal in (self.pulses_spin.valueChanged, self.auto_checkbox.toggled, self.dwell_spin.valueChanged,
                       self.integration_combo.currentIndexChanged, self.swerling_combo.currentIndexChanged,
                       self.pfa_preset_checkbox.toggled, self.pfa_edit.textChanged):
            signal.connect(self._on_edit)
        self._prf_input = DEFAULT_WAVEFORM["prf_input"]
        self._pw_input = DEFAULT_WAVEFORM["pw_input"]
        self._auto_available = True
        self.set_value(None)

    def _refresh(self) -> None:
        auto = self.auto_checkbox.isChecked() and self._auto_available
        self.pulses_spin.setEnabled(not auto)
        self.dwell_spin.setEnabled(auto)
        self.pfa_edit.setEnabled(not self.pfa_preset_checkbox.isChecked())

    def _on_edit(self, *_args) -> None:
        self._refresh()
        self.changed.emit()

    def auto_available(self, available: bool) -> None:
        """Greys out Auto (with the reason in its tooltip) when the radar has no real RF values."""
        self._auto_available = available
        self.auto_checkbox.setEnabled(available)
        self.auto_checkbox.setToolTip(self._auto_tip if available else
                                      f"{self._auto_tip} Needs real RF values (the PRF) - turn on Use real RF values.")
        self._refresh()

    def set_inputs(self, prf_input: str, pw_input: str) -> None:
        """RadarForm's pulse rate / length choices, stored with the waveform."""
        self._prf_input, self._pw_input = prf_input, pw_input

    def set_pulses_in_use(self, n: int) -> None:
        self.n_used_label.setText(str(n))

    def pfa(self) -> tuple[float | None, str | None]:
        """(Pfa or None for the preset's, error message or None)."""
        if self.pfa_preset_checkbox.isChecked():
            return None, None
        try:
            value = float(self.pfa_edit.text())
        except ValueError:
            return None, "Enter a number such as 1e-6."
        if not WAVEFORM_RANGES["pfa"][0] <= value <= WAVEFORM_RANGES["pfa"][1]:
            return None, "Must be between 1e-12 and 0.1."
        return value, None

    def value(self) -> dict | None:
        """The waveform dict, or None when every setting is at its default
        (one pulse, non-coherent, Swerling 1, the preset's Pfa)."""
        pfa, _error = self.pfa()
        waveform = {
            "n_pulses": self.pulses_spin.value(),
            "pulses_auto": self.auto_checkbox.isChecked(),
            "dwell_ms": self.dwell_spin.value(),
            "integration": self.integration_combo.currentData(),
            "swerling": self.swerling_combo.currentData(),
            "pfa": pfa,
            "prf_input": self._prf_input,
            "pw_input": self._pw_input,
        }
        return None if waveform == DEFAULT_WAVEFORM else waveform

    def set_value(self, waveform: dict | None) -> None:
        """Shows a waveform dict (None / missing keys = the defaults) without emitting changed."""
        widgets = (self.pulses_spin, self.auto_checkbox, self.dwell_spin, self.integration_combo,
                   self.swerling_combo, self.pfa_preset_checkbox, self.pfa_edit)
        for widget in widgets:
            widget.blockSignals(True)
        try:
            self.pulses_spin.setValue(waveform_value(waveform, "n_pulses"))
            self.auto_checkbox.setChecked(waveform_value(waveform, "pulses_auto"))
            self.dwell_spin.setValue(waveform_value(waveform, "dwell_ms"))
            _select(self.integration_combo, waveform_value(waveform, "integration"))
            _select(self.swerling_combo, waveform_value(waveform, "swerling"))
            pfa = waveform_value(waveform, "pfa")
            self.pfa_preset_checkbox.setChecked(pfa is None)
            self.pfa_edit.setText(f"{pfa:g}" if pfa is not None else "1e-06")
            self._prf_input = waveform_value(waveform, "prf_input")
            self._pw_input = waveform_value(waveform, "pw_input")
        finally:
            for widget in widgets:
                widget.blockSignals(False)
        self._refresh()

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.pfa_edit, self.pfa_error, errors.get("waveform.pfa"))


class ClutterBox(QWidget):
    """A radar's ground clutter (group C spec 3.1): on/off, the kind of
    ground around it (each with a typical reflectivity gamma that can be
    overridden) and the clutter cancellation of its Doppler/MTI processing."""

    changed = Signal()

    def __init__(self, scenario: bool = False, parent=None):
        """scenario=True is the scenario's Radar Clutter page (group D2):
        just the ground and its gamma, always on, no "Scenario default"
        entry and no cancellation (that stays per radar)."""
        super().__init__(parent)
        self._scenario = scenario
        self.enabled_checkbox = QCheckBox("Ground clutter")
        self.enabled_checkbox.setToolTip(
            "On: echoes from the ground in the target's range cell compete with the target, worst for "
            "low-flying targets. Needs real RF values (it uses the pulse width).")
        self.ground_combo = QComboBox()
        if not scenario:
            self.ground_combo.addItem("Scenario default (RF > Radar Clutter)", GROUND_SCENARIO)
        for key, label in GROUND_LABELS.items():
            self.ground_combo.addItem(f"{label} ({GROUND_GAMMA_DB[key]:g} dB)", key)
        self.ground_combo.setToolTip("The ground around the radar; the figure is its typical reflectivity gamma.")
        self.gamma_checkbox = QCheckBox("Own gamma (dB):")
        self.gamma_checkbox.setToolTip("Ticked: use this reflectivity instead of the ground type's.")
        self.gamma_spin = _spin(*CLUTTER_RANGES["gamma_db"], 1, -15.0, "Ground reflectivity gamma, in dB.")
        self.cancellation_spin = _spin(*CLUTTER_RANGES["cancellation_db"], 1, 0.0,
                                       "How much the radar's Doppler/MTI processing suppresses clutter.", " dB")
        gamma_row = QWidget()
        row = QHBoxLayout(gamma_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.gamma_checkbox)
        row.addWidget(self.gamma_spin, 1)
        self._form = QFormLayout(self)
        self._form.setContentsMargins(0, 0, 0, 0)
        self._form.addRow("", self.enabled_checkbox)
        self._form.addRow("Ground:", self.ground_combo)
        self._form.addRow("Reflectivity:", gamma_row)
        self._form.addRow("Clutter cancellation:", self.cancellation_spin)
        if scenario:
            # Always on, and the cancellation is each radar's own.
            self.enabled_checkbox.setChecked(True)
            self._form.setRowVisible(self.enabled_checkbox, False)
            self._form.setRowVisible(self.cancellation_spin, False)
        self._widgets = (self.enabled_checkbox, self.ground_combo, self.gamma_checkbox, self.gamma_spin,
                         self.cancellation_spin)
        self.enabled_checkbox.toggled.connect(self._on_edit)
        self.ground_combo.currentIndexChanged.connect(self._on_edit)
        self.gamma_checkbox.toggled.connect(self._on_edit)
        self.gamma_spin.valueChanged.connect(self._on_edit)
        self.cancellation_spin.valueChanged.connect(self._on_edit)
        self._refresh()

    def _refresh(self) -> None:
        """Greys the settings while clutter is off, and the gamma box while
        the ground type's own gamma is used."""
        on = self.enabled_checkbox.isChecked()
        for widget in (self.ground_combo, self.gamma_checkbox, self.cancellation_spin):
            widget.setEnabled(on)
        self.gamma_spin.setEnabled(on and self.gamma_checkbox.isChecked())

    def _on_edit(self, *_args) -> None:
        self._refresh()
        self.changed.emit()

    def value(self) -> dict | None:
        """None while off, else {"ground", "gamma_db" (None = the ground's),
        "cancellation_db"}; the scenario page leaves out cancellation_db."""
        if not self.enabled_checkbox.isChecked():
            return None
        value = {"ground": self.ground_combo.currentData(),
                 "gamma_db": self.gamma_spin.value() if self.gamma_checkbox.isChecked() else None}
        if not self._scenario:
            value["cancellation_db"] = self.cancellation_spin.value()
        return value

    def set_value(self, clutter: dict | None) -> None:
        """Shows a clutter dict (None = off; missing keys = the defaults) without emitting changed."""
        for widget in self._widgets:
            widget.blockSignals(True)
        try:
            self.enabled_checkbox.setChecked(self._scenario or clutter is not None)
            ground = clutter_value(clutter, "ground")
            _select(self.ground_combo, SCENARIO_DEFAULT_GROUND if self._scenario and ground == GROUND_SCENARIO
                    else ground)
            gamma = clutter_value(clutter, "gamma_db")
            self.gamma_checkbox.setChecked(gamma is not None)
            self.gamma_spin.setValue(gamma if gamma is not None else GROUND_GAMMA_DB[SCENARIO_DEFAULT_GROUND])
            self.cancellation_spin.setValue(clutter_value(clutter, "cancellation_db"))
        finally:
            for widget in self._widgets:
                widget.blockSignals(False)
        self._refresh()


class RfEnvironmentBox(QWidget):
    """The scenario's RF Environment (Scenario Properties > RF Environment):
    rain on/off, the rain rate and the height the rain reaches. One rate
    applies over the whole scenario: every radar, link, jammer and ESM path
    loses signal over the part of it below the rain top (above 1 GHz)."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rain_checkbox = QCheckBox("Rain")
        self.rain_checkbox.setToolTip("On: signals above 1 GHz lose strength in rain (ITU-R P.838-3).")
        self.rate_spin = _spin(*RF_ENVIRONMENT_RANGES["rain_rate_mm_h"], 1, DEFAULT_RF_ENVIRONMENT["rain_rate_mm_h"],
                               "Rain rate. About 2 = light, 10 = moderate, 25 = heavy, 50+ = a storm cell. "
                               "It applies along the whole path, so widespread rain is best given a modest rate.",
                               " mm/h")
        # The rain top is a flight-altitude figure, shown in the scenario's
        # altitude unit and stored in km.
        self.top_spin = UnitSpin("altitude", "km", *RF_ENVIRONMENT_RANGES["rain_top_km"])
        self.top_spin.set_value_stored(DEFAULT_RF_ENVIRONMENT["rain_top_km"])
        self.top_spin.setToolTip("Height above sea level the rain reaches (roughly the freezing level). "
                                 "Only the part of a path below it is in rain.")
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("", self.rain_checkbox)
        form.addRow("Rain rate:", self.rate_spin)
        form.addRow("Rain top:", self.top_spin)
        self._widgets = (self.rain_checkbox, self.rate_spin, self.top_spin)
        self.rain_checkbox.toggled.connect(self._on_edit)
        self.rate_spin.valueChanged.connect(self._on_edit)
        self.top_spin.valueChanged.connect(self._on_edit)
        self._refresh()

    def _refresh(self) -> None:
        for widget in (self.rate_spin, self.top_spin):
            widget.setEnabled(self.rain_checkbox.isChecked())

    def _on_edit(self, *_args) -> None:
        self._refresh()
        self.changed.emit()

    def value(self) -> dict:
        """{"rain", "rain_rate_mm_h", "rain_top_km"} (kept with rain off too,
        so turning it back on restores the rate)."""
        return {"rain": self.rain_checkbox.isChecked(), "rain_rate_mm_h": self.rate_spin.value(),
                "rain_top_km": self.top_spin.value_stored()}

    def set_value(self, environment: dict | None) -> None:
        """Shows a scenario's rf_environment (None = the defaults, rain off) without emitting changed."""
        data = {**DEFAULT_RF_ENVIRONMENT, **(environment or {})}
        for widget in self._widgets:
            widget.blockSignals(True)
        try:
            self.rain_checkbox.setChecked(bool(data["rain"]))
            self.rate_spin.setValue(data["rain_rate_mm_h"])
            self.top_spin.set_value_stored(data["rain_top_km"])
        finally:
            for widget in self._widgets:
                widget.blockSignals(False)
        self._refresh()


class RcsDefaultBox(QWidget):
    """The scenario's Radar Cross Section (Scenario Properties > RF > Radar
    Cross Section, group D2): an RCS preset, or a constant RCS in m2 at
    every aspect. Used by the SUT and every platform type whose RCS is
    "Scenario default" (or a preset FlightCore no longer knows)."""

    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.preset_combo = QComboBox()
        self.preset_combo.addItem("Constant (same at every aspect)", None)
        for name in RCS_PRESETS:
            self.preset_combo.addItem(name, name)
        self.preset_combo.setToolTip("An aspect-dependent RCS preset, or one constant value.")
        self.m2_spin = _spin(*SCENARIO_RCS_M2_RANGE, 4, DEFAULT_SCENARIO_RCS["m2"],
                             "The constant radar cross-section. About 0.01 = small drone, 1 = small aircraft, "
                             "10 = fighter side-on, 100 = airliner.", " m²")
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow("RCS:", self.preset_combo)
        form.addRow("Constant RCS:", self.m2_spin)
        self.preset_combo.currentIndexChanged.connect(self._on_edit)
        self.m2_spin.valueChanged.connect(self._on_edit)
        self._refresh()

    def _refresh(self) -> None:
        """The m2 box is only used for a constant RCS."""
        self.m2_spin.setEnabled(self.preset_combo.currentData() is None)

    def _on_edit(self, *_args) -> None:
        self._refresh()
        self.changed.emit()

    def value(self) -> dict:
        """{"preset": None (constant) or a preset name, "m2": the constant}."""
        return {"preset": self.preset_combo.currentData(), "m2": self.m2_spin.value()}

    def set_value(self, rcs: dict | None) -> None:
        """Shows a scenario RCS dict (None = constant 1 m2) without emitting changed."""
        rcs = {**DEFAULT_SCENARIO_RCS, **(rcs or {})}
        for widget in (self.preset_combo, self.m2_spin):
            widget.blockSignals(True)
        try:
            _select(self.preset_combo, rcs["preset"])
            self.m2_spin.setValue(rcs["m2"])
        finally:
            for widget in (self.preset_combo, self.m2_spin):
                widget.blockSignals(False)
        self._refresh()
