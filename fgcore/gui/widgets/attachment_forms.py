"""Input forms for attached radars and sensors (docs/superpowers/specs/
2026-12-10-attached-objects-c1-design.md, section 3.4).

- RadarForm: every Radar setting, in STK's radar page groups. identity:
  name and Radiating. radar: type preset and "Use real RF values". mode:
  pulse width, PRI, PRF (read-only), Pfa (read-only). antenna: gain,
  facing and sector width. transmitter: frequency and peak power.
  receiver: bandwidth, noise figure and losses. EmitterForm reuses it,
  without the identity group, for the Add Emitter dialog.
- SensorForm: a Sensor's identity, field of view, pointing, constraints
  (range limits) and detection groups.
- antenna_summary_text: the one-line description of an antenna (peak gain,
  beamwidths, first sidelobe).
- AntennaForm: every Antenna setting (model fields, size, pointing, legacy
  sector, pattern import) in groups for Properties pages.
- PatternPlot: two polar cuts (azimuth and elevation) through the beam peak.
- PdRangeGraph: a small QPainter plot of detection probability against
  range.
- RadarPerformancePanel: the Radar Performance page (derived numbers and
  the graph), read-only.

Each form builds its widgets once. group(name) returns one group as a
widget with its own form layout; the host (a dialog, or a Properties
window page) adds it to a layout, which reparents it. `changed` fires on
every user edit, never while set_settings/set_identity fill the fields.
Field errors use field_errors.py (red border plus a message under the
field). Styling comes only from theme.qss."""

import copy
import math
from dataclasses import replace
from typing import Callable

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSpinBox, QVBoxLayout, QWidget,
)

from fgcore.antennas.pattern_files import PatternFileError, read_csv, read_msi
from fgcore.antennas.patterns import (
    beamwidths_deg, first_sidelobe_db, gaussian_diameter_m, grating_lobe_warning, pattern_cuts, peak_gain_dbi,
)
from fgcore.attachments.model import (
    BACK_LOBE_RANGE_DBI,
    ANTENNA_FIELD_RANGES, ANTENNA_MODEL_LABELS, ANTENNA_MODELS, DEFAULT_ANTENNA_FREQUENCY_MHZ, DETECT_EOIR,
    DETECT_GEOMETRY, FOV_CONIC, FOV_RECTANGULAR, GAUSSIAN_INPUT_BEAMWIDTH, GAUSSIAN_INPUT_DIAMETER,
    GAUSSIAN_INPUT_GAIN, MODEL_COSINE, MODEL_CSC2, MODEL_DIPOLE, MODEL_FILE, MODEL_GAUSSIAN,
    MODEL_HELIX, MODEL_ISOTROPIC, MODEL_PARABOLIC, MODEL_PHASED_ARRAY, MODEL_RECTANGULAR, MODEL_SECTOR,
    POINT_FIXED, POINT_SPINNING, POINT_TARGETED, RF_FIELD_RANGES, SCAN_FIXED, SCAN_ROTATING, SCAN_SECTOR, SCAN_TRACK,
    SIZE_BEAMWIDTH, SIZE_PHYSICAL, TARGET_SUT, UNSTEERED_MODELS, AntennaSettings, RadarSettings, SensorSettings,
    antenna_field_errors, antenna_sector, default_radar_antenna, radar_field_errors, radar_warnings, sector_antenna, sensor_field_errors,
)
from fgcore.attachments.rf_detail import waveform_value
from fgcore.gui.unit_widgets import UNITS_NOTIFIER, UnitSpin, unit_label
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.gui.widgets.rf_widgets import ClutterBox, GainsLossesTable, PolarizationBox, WaveformBox
from fgcore.los.attachment_detection import detector_for, pd_at_range, range_at_pd
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.units import fmt, from_display, to_display, unit_of

FALLBACK_RF_PRESET_NAME = "Fire-control radar"
SPEED_OF_LIGHT_M_S = 299792458.0
_GRAPH_SAMPLES = 120


# The upper limit of the SensorForm spins whose values sensor_field_errors
# leaves unbounded (spin rate in degrees/s, minimum and maximum range in km).
_SENSOR_SPIN_LIMIT = 1_000_000.0


def make_spin(minimum: float, maximum: float, decimals: int, value: float, tooltip: str) -> QDoubleSpinBox:
    """A QDoubleSpinBox limited to minimum..maximum with the given number
    of decimals, starting at value, with a tooltip."""
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setValue(value)
    spin.setToolTip(tooltip)
    return spin


def select_data(combo: QComboBox, data) -> None:
    """Selects the item whose data equals `data`; None (or an id no longer
    in the combo, such as a removed preset) selects the first item."""
    index = combo.findData(data) if data is not None else -1
    combo.setCurrentIndex(index if index >= 0 else 0)


def form_widget() -> tuple[QWidget, QFormLayout]:
    """An empty widget with a zero-margin QFormLayout, one per group."""
    widget = QWidget()
    form = QFormLayout(widget)
    form.setContentsMargins(0, 0, 0, 0)
    form.setSpacing(8)
    return widget, form


# Group C (spec 6): the ways STK lets a radar's pulse rate and length be
# typed. "pri" keeps only the PRI box (as before).
_RATE_CHOICES = (("pri", "PRI"), ("prf", "PRF"), ("range", "Unambiguous range"), ("velocity", "Unambiguous velocity"))
_RATE_LABELS = (("pri", "Pulse rate:"), ("prf", "PRF (kHz):"), ("range", "Unambiguous range (km):"),
                ("velocity", "Unambiguous velocity (m/s):"))
_LENGTH_CHOICES = (("width", "Pulse width"), ("duty", "Duty factor"))
_LIGHT_M_S = 299792458.0


def _rate_from_pri(kind: str, pri_us: float, frequency_mhz: float) -> float:
    """A PRI in microseconds as PRF in kHz (1000 / PRI), unambiguous range
    (c * PRI / 2, in km, shown in the scenario's distance unit) or
    unambiguous velocity in m/s (wavelength * PRF / 4)."""
    if kind == "prf":
        return 1000.0 / pri_us
    if kind == "range":
        return to_display(_LIGHT_M_S * pri_us * 1e-6 / 2.0 / 1000.0, "distance", "km")
    return _LIGHT_M_S / (4.0 * frequency_mhz * pri_us)


def _pri_from_rate(kind: str, value: float, frequency_mhz: float) -> float:
    """The inverse of _rate_from_pri: the PRI in microseconds."""
    if kind == "prf":
        return 1000.0 / value
    if kind == "range":
        return from_display(value, "distance", "km") * 1000.0 * 2.0 / _LIGHT_M_S * 1e6
    return _LIGHT_M_S / (4.0 * frequency_mhz * value)


class RadarForm(QObject):
    """Every setting of one attached radar. airborne: the owner is an
    aircraft or the SUT, so Facing is relative to the nose. allow_none:
    the type combo starts with "None (geometric LOS only)", which the Add
    Emitter dialog uses for "no radar" (settings() is then None).
    show_identity: build the name/Radiating group (an attachment's
    Properties; the Add Emitter dialog names the platform instead).
    show_pointing: build Facing and Sector width (the Add Emitter dialog
    leaves them out for an aircraft, as it always did).

    antenna_targets (a radar's Properties window): antenna editor mode. The
    Antenna page offers Embedded (a full AntennaForm and its plot) or
    Linked to one of the owner's antennas (antenna_choices() gives their
    names, resolve_antenna_name(name) their current settings; the page
    shows that antenna's summary and plot read-only, plus Open antenna...).
    The facing/sector spins are then not built; the AntennaForm's sector
    group replaces them. Without antenna_targets (the Add Emitter dialog)
    the antenna stays a sector antenna built from Facing and Sector width
    (plan ruling 10)."""

    changed = Signal()
    open_antenna_requested = Signal(str)
    links_refreshed = Signal()  # refresh_links finished (never marks the window dirty)

    def __init__(self, airborne: bool, allow_none: bool = False, show_identity: bool = True,
                 show_pointing: bool = True, parent=None, *,
                 antenna_targets: list[tuple[str, str]] | None = None,
                 antenna_choices: Callable[[], list[str]] | None = None,
                 resolve_antenna_name: Callable[[str], AntennaSettings | None] | None = None):
        super().__init__(parent)
        self.antenna_form: AntennaForm | None = None
        self._antenna_choices = antenna_choices or (lambda: [])
        self._resolve_antenna_name = resolve_antenna_name or (lambda _name: None)
        if antenna_targets is not None:
            show_pointing = False
        self._loading = False
        self._show_identity = show_identity
        # The radar's clutter dict, kept unchanged until the Clutter page edits it (group C part 2).

        self.name_edit = QLineEdit()
        self._name_error = make_error_label()
        self.enabled_checkbox = QCheckBox("Radiating")
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip(
            "Off = emission control: this radar neither detects anything nor is heard by any RWR."
        )
        self.preset_combo = QComboBox()
        if allow_none:
            self.preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.preset_combo.addItem(preset_name, preset_name)
        self.preset_combo.setToolTip(
            "Radar type preset: sets the probability of false alarm and the abstract reference-range model, "
            "and fills the RF values below."
        )
        self.enable_rf_checkbox = QCheckBox("Use real RF values")
        self.enable_rf_checkbox.setToolTip(
            "Drive detection from the transmitter, antenna and receiver values (dBm link budget) "
            "instead of the radar type's abstract reference range."
        )
        # Each RF spin's minimum and maximum come from RF_FIELD_RANGES, the
        # same limits radar_field_errors enforces on files; the spin starts
        # at its minimum until _apply_rf_preset_defaults fills it.
        def rf_spin(field_name: str, decimals: int, tooltip: str) -> QDoubleSpinBox:
            minimum, maximum = RF_FIELD_RANGES[field_name]
            return make_spin(minimum, maximum, decimals, minimum, tooltip)

        self.transmit_power_spin = rf_spin("transmit_power_dbm", 1, "Peak transmit power, dBm.")
        self.antenna_gain_spin = rf_spin("antenna_gain_dbi", 1, "Antenna gain, dBi (assumed equal transmit/receive).")
        self.frequency_spin = rf_spin("frequency_mhz", 1, "Carrier frequency, MHz.")
        self.pulse_width_spin = rf_spin("pulse_width_us", 3, "Pulse width, microseconds.")
        self.pri_spin = rf_spin("pri_us", 2, "Pulse repetition interval, microseconds.")
        self.receiver_bandwidth_spin = rf_spin("receiver_bandwidth_mhz", 3, "Receiver (matched-filter) bandwidth, MHz.")
        self.noise_figure_spin = rf_spin("noise_figure_db", 1, "Receiver noise figure, dB.")
        self.system_losses_spin = rf_spin(
            "system_losses_db", 1, "Lumped non-free-space losses (feeder, atmospheric, etc.), dB."
        )
        self._rf_spins = {
            "transmit_power_dbm": self.transmit_power_spin, "antenna_gain_dbi": self.antenna_gain_spin,
            "frequency_mhz": self.frequency_spin, "pulse_width_us": self.pulse_width_spin, "pri_us": self.pri_spin,
            "receiver_bandwidth_mhz": self.receiver_bandwidth_spin, "noise_figure_db": self.noise_figure_spin,
            "system_losses_db": self.system_losses_spin,
        }
        # The RF antenna gain the user typed (or the preset / a loaded rf
        # dict filled in). While a pattern antenna drives the gain spin
        # (_gain_from_antenna, set by _sync_antenna_gain) the spin shows the
        # antenna's derived peak instead, and rf_params still returns this
        # value, so opening a radar never rewrites the stored gain.
        self._rf_gain_dbi = self.antenna_gain_spin.value()
        self._gain_from_antenna = False
        self.antenna_gain_spin.valueChanged.connect(self._remember_rf_gain)
        # Each RF spin's own description, kept so _on_rf_enabled_toggled
        # can add (and later drop) the reason it is greyed out.
        self._rf_tooltips = {spin: spin.toolTip() for spin in self._rf_spins.values()}
        self._rf_errors = {name: make_error_label() for name in ("frequency_mhz", "pulse_width_us", "pri_us")}
        self.prf_label = QLabel()
        self.prf_label.setToolTip("Pulse repetition frequency = 1 / PRI.")
        self.pfa_label = QLabel()
        self.pfa_label.setToolTip("Probability of false alarm, set by the radar type preset.")
        self.warning_label = QLabel()
        self.warning_label.setObjectName("mutedLabel")
        self.warning_label.setWordWrap(True)
        # Group C (spec 6): STK's other ways to give the pulse rate and
        # length. The PRI and pulse width spins stay the stored values; the
        # "given as" box below each writes into them (and follows them), and
        # the choice is remembered in the waveform as prf_input / pw_input.
        self.rate_combo = QComboBox()
        for data, text in _RATE_CHOICES:
            self.rate_combo.addItem(text, data)
        self.rate_combo.setToolTip("Which figure you type for the pulse rate; the others are worked out from it.")
        self.rate_spin = make_spin(0.0001, 1e9, 4, 1.0, "The pulse rate in the units chosen beside it.")
        self.length_combo = QComboBox()
        for data, text in _LENGTH_CHOICES:
            self.length_combo.addItem(text, data)
        self.length_combo.setToolTip("Type the pulse width, or the duty factor (pulse width / PRI).")
        self.duty_spin = make_spin(0.000001, 0.999999, 6, 0.001, "Duty factor: pulse width / PRI.")
        self._syncing_rate = False
        self.waveform_box = WaveformBox()
        self.polarization_box = PolarizationBox(show_floor=True)
        self.gains_table = GainsLossesTable("Applied once to the round trip, next to System losses.")
        self.clutter_box = ClutterBox()
        if show_pointing:
            facing_tip = (
                "Direction the antenna faces, relative to the aircraft's nose (0 = straight ahead)."
                if airborne else "Compass bearing the antenna faces, 0 = north."
            )
            self.facing_spin = make_spin(0.0, 359.9, 1, 0.0, f"{facing_tip} Only matters if Sector width is below 360.")
            self.sector_width_spin = make_spin(
                1.0, 360.0, 1, 360.0, "Full width of the radar's coverage, centred on Facing. 360 = all-round."
            )
        else:
            self.facing_spin = None
            self.sector_width_spin = None
        self._facing_label = "Facing, relative to nose (°):" if airborne else "Facing (°):"
        # Starts greyed out; this refreshes the derived labels, so it runs
        # after every widget they read exists.
        self._on_rf_enabled_toggled(False)

        if antenna_targets is not None:
            self.antenna_form = AntennaForm(airborne, antenna_targets, show_identity=False, parent=self)
            self.source_combo = QComboBox()
            self.source_combo.setToolTip(
                "Embedded: this radar's own antenna. Linked: use one of this platform's Antenna "
                "attachments; editing that antenna changes every radar linked to it."
            )
            self.linked_label = QLabel()
            self.linked_label.setWordWrap(True)
            self._link_error = make_error_label()
            self.linked_plot = PatternPlot()
            self.embedded_plot = PatternPlot()
            self.open_antenna_button = QPushButton("Open antenna...")
            self.open_antenna_button.clicked.connect(
                lambda: self.open_antenna_requested.emit(self.source_combo.currentData() or "")
            )
            self._fill_source_combo(None)
            self.source_combo.currentIndexChanged.connect(self._on_source_changed)
            self.antenna_form.changed.connect(self._on_antenna_edited)

        self._groups = self._build_groups()

        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)
        self.enable_rf_checkbox.toggled.connect(self._push_radar_frequency)
        self.frequency_spin.valueChanged.connect(self._push_radar_frequency)
        self.pri_spin.valueChanged.connect(self._update_derived_labels)
        self.pulse_width_spin.valueChanged.connect(self._update_derived_labels)
        self.rate_combo.currentIndexChanged.connect(self._on_rate_choice)
        # A units switch re-writes the worked-out figures and the rate box
        # (an unambiguous range is shown in the scenario's distance unit).
        UNITS_NOTIFIER.changed.connect(self._update_derived_labels)
        self.length_combo.currentIndexChanged.connect(self._on_rate_choice)
        self.rate_spin.valueChanged.connect(self._on_rate_typed)
        self.duty_spin.valueChanged.connect(self._on_rate_typed)
        self.frequency_spin.valueChanged.connect(self._on_frequency_for_rate)
        for widget in (self.waveform_box, self.polarization_box, self.gains_table, self.clutter_box):
            widget.changed.connect(self._update_derived_labels)
            widget.changed.connect(self._emit_changed)
        self.rate_combo.currentIndexChanged.connect(self._emit_changed)
        self.length_combo.currentIndexChanged.connect(self._emit_changed)
        self.name_edit.textChanged.connect(self._emit_changed)
        self.enabled_checkbox.toggled.connect(self._emit_changed)
        self.preset_combo.currentIndexChanged.connect(self._emit_changed)
        self.enable_rf_checkbox.toggled.connect(self._emit_changed)
        for spin in [*self._rf_spins.values(), *(s for s in (self.facing_spin, self.sector_width_spin) if s)]:
            spin.valueChanged.connect(self._emit_changed)

        self._loading = True
        self._apply_rf_preset_defaults()
        self._loading = False

    def _build_groups(self) -> dict[str, QWidget]:
        groups = {}
        if self._show_identity:
            widget, form = form_widget()
            form.addRow("Name:", self.name_edit)
            form.addRow("", self._name_error)
            form.addRow("", self.enabled_checkbox)
            groups["identity"] = widget
        widget, form = form_widget()
        form.addRow("Radar type:", self.preset_combo)
        form.addRow("", self.enable_rf_checkbox)
        groups["radar"] = widget
        widget, form = form_widget()
        form.addRow("Waveform:", QLabel("Pulsed, fixed PRF (search/track)"))
        form.addRow("Pulse width (µs):", self.pulse_width_spin)
        form.addRow("", self._rf_errors["pulse_width_us"])
        form.addRow("Pulse length given as:", self.length_combo)
        form.addRow("Duty factor:", self.duty_spin)
        form.addRow("PRI (µs):", self.pri_spin)
        form.addRow("", self._rf_errors["pri_us"])
        form.addRow("Pulse rate given as:", self.rate_combo)
        form.addRow("Pulse rate:", self.rate_spin)
        form.addRow("Worked out:", self.prf_label)
        form.addRow("Probability of false alarm:", self.pfa_label)
        form.addRow("", self.warning_label)
        self._mode_form = form
        groups["mode"] = widget
        groups["waveform"] = self.waveform_box
        groups["polarization"] = self.polarization_box
        groups["gains"] = self.gains_table
        groups["clutter"] = self.clutter_box
        if self.antenna_form is not None:
            groups["antenna"] = self._build_antenna_editor()
        else:
            widget, form = form_widget()
            form.addRow("Gain (dBi):", self.antenna_gain_spin)
            if self.facing_spin is not None:
                form.addRow(self._facing_label, self.facing_spin)
                form.addRow("Sector width (°):", self.sector_width_spin)
            groups["antenna"] = widget
        widget, form = form_widget()
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("", self._rf_errors["frequency_mhz"])
        form.addRow("Peak power (dBm):", self.transmit_power_spin)
        if self.antenna_form is not None:
            form.addRow("Antenna gain (dBi):", self.antenna_gain_spin)
        groups["transmitter"] = widget
        widget, form = form_widget()
        form.addRow("Bandwidth (MHz):", self.receiver_bandwidth_spin)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("System losses (dB):", self.system_losses_spin)
        groups["receiver"] = widget
        return groups

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    # -- behaviour ---------------------------------------------------------------

    def _build_antenna_editor(self) -> QWidget:
        """The Antenna page in editor mode: the source choice, then either
        the embedded AntennaForm's groups and plot or the linked antenna's
        summary, plot and Open antenna... button."""
        source_row, source_form = form_widget()
        source_form.addRow("Antenna:", self.source_combo)
        source_form.addRow("", self._link_error)
        self._embedded_box = QWidget()
        embedded_layout = QVBoxLayout(self._embedded_box)
        embedded_layout.setContentsMargins(0, 0, 0, 0)
        for name in ("model", "frequency", "derived", "pointing", "sector"):
            embedded_layout.addWidget(self.antenna_form.group(name))
        embedded_layout.addWidget(self.embedded_plot)
        self._linked_box = QWidget()
        linked_layout = QVBoxLayout(self._linked_box)
        linked_layout.setContentsMargins(0, 0, 0, 0)
        linked_layout.addWidget(self.linked_label)
        linked_layout.addWidget(self.linked_plot)
        linked_layout.addWidget(self.open_antenna_button, alignment=Qt.AlignLeft)
        body = QWidget()
        layout = QVBoxLayout(body)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(source_row)
        layout.addWidget(self._embedded_box)
        layout.addWidget(self._linked_box)
        layout.addStretch(1)
        self._show_source()
        return body

    def _fill_source_combo(self, selected: str | None) -> None:
        """Embedded first, then "Linked to <name>" for each of the owner's
        antennas; selects selected (None = Embedded), or Embedded when that
        antenna is gone."""
        self.source_combo.blockSignals(True)
        try:
            self.source_combo.clear()
            self.source_combo.addItem("Embedded (this radar's own antenna)", None)
            for name in self._antenna_choices():
                self.source_combo.addItem(f"Linked to {name}", name)
            select_data(self.source_combo, selected)
        finally:
            self.source_combo.blockSignals(False)
        if hasattr(self, "_embedded_box"):
            self._show_source()

    def _show_source(self) -> None:
        """Shows the embedded or the linked part of the page, refreshes the
        linked summary and both plots, and updates the Transmitter gain."""
        link = self.source_combo.currentData()
        self._embedded_box.setVisible(link is None)
        self._linked_box.setVisible(link is not None)
        frequency = self.antenna_form.effective_frequency()
        if link is not None:
            linked = self._resolve_antenna_name(link)
            # The linked antenna is shown at the frequency detection uses
            # for it (_antenna_frequency), not the embedded form's.
            linked_frequency = self._antenna_frequency(linked) if linked is not None else frequency
            self.linked_label.setText(
                antenna_summary_text(linked, linked_frequency) if linked is not None
                else f"The antenna '{link}' no longer exists."
            )
            self.linked_plot.set_antenna(linked, linked_frequency)
        self.embedded_plot.set_antenna(self.antenna_form.settings(), frequency)
        self._sync_antenna_gain()

    def _on_source_changed(self, _index: int) -> None:
        self._show_source()
        self._emit_changed()

    def _on_antenna_edited(self) -> None:
        self._show_source()
        self._emit_changed()

    def resolved_antenna(self) -> AntennaSettings | None:
        """The antenna this form's radar would use: the embedded form's
        settings, or the linked antenna's current settings (None when it no
        longer exists). The sector antenna from Facing/Sector width outside
        editor mode."""
        if self.antenna_form is None:
            settings = self.settings()
            return settings.antenna if settings is not None else None
        link = self.source_combo.currentData()
        return self.antenna_form.settings() if link is None else self._resolve_antenna_name(link)

    def refresh_links(self, applied_link: str | None, latest: RadarSettings) -> None:
        """Called when attachments changed anywhere (through
        AttachmentBinding.refresh_from_store). applied_link is the link
        this window last loaded or applied; latest is the radar's stored
        settings now. Re-reads the owner's antenna names. While the window
        still shows applied_link (the user hasn't picked another source
        here), it adopts the stored source: an antenna renamed elsewhere
        re-points the choice to the new name, and an antenna deleted
        elsewhere (which gave the radar an embedded copy) switches to
        Embedded showing that copy. A source the user picked here is kept
        while its antenna still exists, else Embedded."""
        if self.antenna_form is None:
            return
        current = self.source_combo.currentData()
        follow = current == applied_link
        self._loading = True
        try:
            self._fill_source_combo(latest.antenna_link if follow else current)
            if follow and applied_link is not None and latest.antenna_link is None and latest.antenna is not None:
                self.antenna_form.set_settings(latest.antenna)
            self._show_source()
        finally:
            self._loading = False
        self.links_refreshed.emit()

    def _antenna_frequency(self, antenna: AntennaSettings) -> float | None:
        """The frequency detection evaluates this radar's antenna at
        (attachment_detection.antenna_frequency_mhz, plan ruling 11): the
        radar's RF frequency while Use real RF values is on, else the
        antenna's own frequency_mhz. For the embedded antenna this equals
        antenna_form.effective_frequency(); a linked antenna has its own."""
        return self.frequency_spin.value() if self.enable_rf_checkbox.isChecked() else antenna.frequency_mhz

    def _remember_rf_gain(self, value: float) -> None:
        """Every change of the gain spin while it shows the RF antenna gain
        itself (not a pattern antenna's derived peak) is kept as
        _rf_gain_dbi: user edits, the preset's value and a loaded rf dict."""
        if not self._gain_from_antenna:
            self._rf_gain_dbi = value

    def _sync_antenna_gain(self) -> None:
        """Spec 1.3: for every antenna model except sector, the Transmitter
        page's Antenna gain is read-only and shows the antenna's derived
        peak at the frequency detection uses (the radar's detection uses
        the antenna, not this field); the stored RF gain is kept aside in
        _rf_gain_dbi and still saved. For a sector antenna (or no antenna)
        the spin shows that stored gain again and is editable while Use
        real RF values is on."""
        if self.antenna_form is None:
            return
        antenna = self.resolved_antenna()
        if antenna is None or antenna.model == MODEL_SECTOR:
            if self._gain_from_antenna:
                self._gain_from_antenna = False
                self.antenna_gain_spin.setValue(self._rf_gain_dbi)
            self.antenna_gain_spin.setEnabled(self.enable_rf_checkbox.isChecked())
            return
        self.antenna_gain_spin.setEnabled(False)
        self._gain_from_antenna = True
        try:
            self.antenna_gain_spin.setValue(peak_gain_dbi(antenna, self._antenna_frequency(antenna)))
            self.antenna_gain_spin.setToolTip("Set by the antenna: its peak gain.")
        except (ValueError, OverflowError, ZeroDivisionError):
            self.antenna_gain_spin.setToolTip("Set by the antenna, which can't be evaluated yet.")

    def _push_radar_frequency(self, *_args) -> None:
        """Tells the embedded AntennaForm the radar's RF frequency while
        Use real RF values is on (it then wins over the antenna's own,
        plan ruling 11), and refreshes the page."""
        if self.antenna_form is None:
            return
        rf_on = self.enable_rf_checkbox.isChecked()
        self.antenna_form.set_radar_frequency(self.frequency_spin.value() if rf_on else None)
        if hasattr(self, "_embedded_box"):
            self._show_source()

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _apply_rf_preset_defaults(self) -> None:
        """Fills the 8 RF fields from the selected radar type (or the
        fallback preset for "None") and updates PRF, Pfa and the warning."""
        selected = self.preset_combo.currentData()
        preset = RADAR_PRESETS[selected if selected is not None else FALLBACK_RF_PRESET_NAME]
        for field_name, spin in self._rf_spins.items():
            spin.setValue(getattr(preset, field_name))
        self._rf_gain_dbi = preset.antenna_gain_dbi
        self._update_derived_labels()
        self._sync_antenna_gain()

    def _on_preset_changed(self, _index: int) -> None:
        self._apply_rf_preset_defaults()

    def _on_rf_enabled_toggled(self, checked: bool) -> None:
        """Enables the 8 RF spins only while "Use real RF values" is on.
        While they are greyed out, each tooltip adds why."""
        for spin in self._rf_spins.values():
            spin.setEnabled(checked)
            description = self._rf_tooltips[spin]
            spin.setToolTip(description if checked else f"{description} - turn on Use real RF values to edit")
        for widget in (self.rate_combo, self.rate_spin, self.length_combo, self.duty_spin):
            widget.setEnabled(checked)
        self.waveform_box.auto_available(checked)
        # Clutter needs the pulse width, so only a radar with real RF values has it.
        self.clutter_box.setEnabled(checked)
        self.clutter_box.setToolTip("" if checked else "Turn on Use real RF values: clutter needs the pulse width.")
        self._update_derived_labels()

    def _update_derived_labels(self, *_args) -> None:
        """PRF = 1 / PRI (PRI in µs, so PRF in Hz = 1e6 / PRI), the
        selected type's Pfa, and radar_warnings' message (duty cycle above
        50%), which never blocks Apply."""
        pri, width, frequency = self.pri_spin.value(), self.pulse_width_spin.value(), self.frequency_spin.value()
        self.prf_label.setText(
            f"PRF {1e6 / pri:.1f} Hz, unambiguous range {fmt(_LIGHT_M_S * pri * 1e-6 / 2000.0, 'distance', 'km', places=1)}, "
            f"unambiguous velocity {_rate_from_pri('velocity', pri, frequency):.1f} m/s, duty factor {width / pri:.6f}")
        if hasattr(self, "_mode_form"):
            self._show_rate_inputs()
        selected = self.preset_combo.currentData()
        self.pfa_label.setText(f"{RADAR_PRESETS[selected].pfa:g}" if selected is not None else "- (no radar type)")
        settings = self.settings()
        self.warning_label.setText(" ".join(radar_warnings(settings)) if settings is not None else "")
        if settings is not None:
            try:
                self.waveform_box.set_pulses_in_use(detector_for(settings, self.resolved_antenna()).n)
            except (ValueError, KeyError):
                # A physical-size antenna with no frequency yet: no beamwidth to count with.
                self.waveform_box.set_pulses_in_use(waveform_value(settings.waveform, "n_pulses"))

    def _show_rate_inputs(self) -> None:
        """Shows the rate box in the chosen units (hidden for "PRI", which
        is its own box) and the duty box only for "duty factor", both
        following the stored PRI and pulse width."""
        kind = self.rate_combo.currentData()
        label = dict(_RATE_LABELS)[kind]
        if kind == "range":
            label = f"Unambiguous range ({unit_of('distance')}):"
        self._mode_form.labelForField(self.rate_spin).setText(label)
        self._mode_form.setRowVisible(self.rate_spin, kind != "pri")
        self._mode_form.setRowVisible(self.duty_spin, self.length_combo.currentData() == "duty")
        self._syncing_rate = True
        try:
            pri = self.pri_spin.value()
            if kind != "pri":
                self.rate_spin.setValue(_rate_from_pri(kind, pri, self.frequency_spin.value()))
            self.duty_spin.setValue(self.pulse_width_spin.value() / pri)
        finally:
            self._syncing_rate = False

    def _on_rate_choice(self, *_args) -> None:
        self._show_rate_inputs()

    def _on_rate_typed(self, *_args) -> None:
        """A typed PRF / range / velocity or duty factor writes the PRI or
        pulse width it means (the spins clamp to their allowed range)."""
        if self._syncing_rate or self._loading:
            return
        kind = self.rate_combo.currentData()
        self._syncing_rate = True
        try:
            if kind != "pri":
                self.pri_spin.setValue(_pri_from_rate(kind, self.rate_spin.value(), self.frequency_spin.value()))
            if self.length_combo.currentData() == "duty":
                self.pulse_width_spin.setValue(self.duty_spin.value() * self.pri_spin.value())
        finally:
            self._syncing_rate = False
        self._update_derived_labels()

    def _on_frequency_for_rate(self, *_args) -> None:
        """With the velocity as the input, a new frequency keeps the
        velocity and moves the PRI (as STK does); otherwise only the
        worked-out figures change."""
        if not self._loading and self.rate_combo.currentData() == "velocity":
            self._syncing_rate = True
            try:
                self.pri_spin.setValue(_pri_from_rate("velocity", self.rate_spin.value(), self.frequency_spin.value()))
            finally:
                self._syncing_rate = False
        self._update_derived_labels()

    # -- values ------------------------------------------------------------------

    def set_identity(self, name: str, enabled: bool) -> None:
        self._loading = True
        try:
            self.name_edit.setText(name)
            self.enabled_checkbox.setChecked(enabled)
        finally:
            self._loading = False

    def name(self) -> str:
        return self.name_edit.text().strip()

    def is_enabled(self) -> bool:
        return self.enabled_checkbox.isChecked()

    def rf_params(self) -> dict | None:
        """All 8 RF values as one dict, or None while "Use real RF values"
        is off - all or nothing, as the dBm link-budget design requires.
        While a pattern antenna drives the gain spin, antenna_gain_dbi is
        the stored / user-entered gain (_rf_gain_dbi), not the shown peak."""
        if not self.enable_rf_checkbox.isChecked():
            return None
        params = {field_name: spin.value() for field_name, spin in self._rf_spins.items()}
        if self._gain_from_antenna:
            params["antenna_gain_dbi"] = self._rf_gain_dbi
        return params

    def settings(self) -> RadarSettings | None:
        """The form as RadarSettings, or None for the "None" type. A
        360° sector (or no pointing fields) is stored as facing and sector
        None, which means all-round."""
        preset_id = self.preset_combo.currentData()
        if preset_id is None:
            return None
        # Group C settings (None when left at "not modelled").
        self.waveform_box.set_inputs(self.rate_combo.currentData(), self.length_combo.currentData())
        detail = {"waveform": self.waveform_box.value(), "polarization": self.polarization_box.value(),
                  "gains_losses": self.gains_table.value(), "clutter": self.clutter_box.value()}
        if self.antenna_form is not None:
            link = self.source_combo.currentData()
            if link is None:
                return RadarSettings(preset_id, self.rf_params(), self.antenna_form.settings(), None, **detail)
            return RadarSettings(preset_id, self.rf_params(), None, link, **detail)
        facing = sector = None
        if self.sector_width_spin is not None and self.sector_width_spin.value() < 360.0:
            facing, sector = self.facing_spin.value(), self.sector_width_spin.value()
        return RadarSettings(preset_id, self.rf_params(), sector_antenna(facing, sector), **detail)

    def set_settings(self, settings: RadarSettings | None) -> None:
        """Shows settings (None selects the "None" type). The type is
        selected before the RF values are written, because selecting it
        refills the RF fields from the preset."""
        self._loading = True
        try:
            select_data(self.preset_combo, settings.preset_id if settings is not None else None)
            self._apply_rf_preset_defaults()
            rf = settings.rf if settings is not None else None
            self.enable_rf_checkbox.setChecked(rf is not None)
            if rf is not None:
                for field_name, spin in self._rf_spins.items():
                    spin.setValue(rf[field_name])
                self._rf_gain_dbi = rf["antenna_gain_dbi"]
            if self.antenna_form is not None:
                self._fill_source_combo(settings.antenna_link if settings is not None else None)
                embedded = settings.antenna if settings is not None and settings.antenna is not None else None
                self.antenna_form.set_settings(embedded if embedded is not None else default_radar_antenna())
                self._push_radar_frequency()
            elif self.facing_spin is not None:
                sector = antenna_sector(settings.antenna) if settings is not None else None
                all_round = sector is None
                self.facing_spin.setValue(0.0 if all_round else sector[0])
                self.sector_width_spin.setValue(360.0 if all_round else sector[1])
            waveform = settings.waveform if settings is not None else None
            self.waveform_box.set_value(waveform)
            self.polarization_box.set_value(settings.polarization if settings is not None else None)
            self.gains_table.set_value(settings.gains_losses if settings is not None else None)
            self.clutter_box.set_value(settings.clutter if settings is not None else None)
            select_data(self.rate_combo, waveform_value(waveform, "prf_input"))
            select_data(self.length_combo, waveform_value(waveform, "pw_input"))
            self._update_derived_labels()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message: an empty name (identity group only) and
        radar_field_errors' RF checks (PRI must be longer than the pulse
        width; the spin boxes already stop out-of-range numbers)."""
        errors = {}
        if self._show_identity and not self.name():
            errors["name"] = "Enter a name."
        _pfa, pfa_error = self.waveform_box.pfa()
        if pfa_error:
            errors["waveform.pfa"] = pfa_error
        settings = self.settings()
        if settings is None:
            return errors
        if self.antenna_form is None:
            errors.update(radar_field_errors(settings))
            return errors
        # Editor mode: radar_field_errors merges the antenna's errors
        # unprefixed (its frequency_mhz would land on the RF frequency
        # field), so check the radar part against a neutral antenna and
        # report the embedded antenna's own errors as "antenna.<field>".
        errors.update(radar_field_errors(replace(settings, antenna=sector_antenna(None, None), antenna_link=None)))
        if settings.antenna is not None:
            errors.update({f"antenna.{key}": msg for key, msg in self.antenna_form.validation_errors().items()})
        elif self._resolve_antenna_name(settings.antenna_link) is None:
            errors["antenna_link"] = "That antenna no longer exists."
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        if self.antenna_form is not None:
            self.antenna_form.show_errors(
                {key[len("antenna."):]: msg for key, msg in errors.items() if key.startswith("antenna.")}
            )
            set_field_error(self.source_combo, self._link_error, errors.get("antenna_link"))
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
        self.waveform_box.show_errors(errors)
        self.gains_table.show_error(errors.get("gains_losses"))
        for key, spin in (("frequency_mhz", self.frequency_spin), ("pulse_width_us", self.pulse_width_spin),
                          ("pri_us", self.pri_spin)):
            set_field_error(spin, self._rf_errors[key], errors.get(key))


_FOV_SHAPES = ((FOV_CONIC, "Conic"), (FOV_RECTANGULAR, "Rectangular"))
_POINTINGS = ((POINT_TARGETED, "Targeted"), (POINT_FIXED, "Fixed"), (POINT_SPINNING, "Spinning"))
_DETECTIONS = ((DETECT_GEOMETRY, "Geometry only (in view and not behind terrain)"), (DETECT_EOIR, "EOIR sensor"))


class SensorForm(QObject):
    """Every setting of one attached sensor. targets: (label, target_ref)
    pairs for the Targeted pointing's Target combo ("sut", or
    "marker:<id>" for a sensor on the SUT). airborne: the owner is an
    aircraft or the SUT, so a fixed azimuth is relative to the nose. Rows
    that don't apply to the chosen shape, pointing or detection are
    hidden (QFormLayout.setRowVisible), not just greyed out."""

    changed = Signal()
    # The scenario's units changed: the owner re-writes the EOIR range text.
    units_changed = Signal()

    def __init__(self, airborne: bool, targets: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self._loading = False
        self.name_edit = QLineEdit()
        self._name_error = make_error_label()
        self.enabled_checkbox = QCheckBox("Active")
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip("Off = this sensor detects nothing.")

        self.shape_combo = QComboBox()
        for key, label in _FOV_SHAPES:
            self.shape_combo.addItem(label, key)
        self.cone_spin = make_spin(0.1, 180.0, 1, 180.0, "Cone half angle around the boresight. 180 = whole sphere.")
        self.horizontal_spin = make_spin(0.1, 180.0, 1, 10.0, "Half width left/right of the boresight.")
        self.vertical_spin = make_spin(0.1, 180.0, 1, 10.0, "Half height above/below the boresight.")

        self.pointing_combo = QComboBox()
        for key, label in _POINTINGS:
            self.pointing_combo.addItem(label, key)
        self.target_combo = QComboBox()
        for label, ref in targets:
            self.target_combo.addItem(label, ref)
        self.target_combo.setToolTip("The object this sensor always points at.")
        self._target_error = make_error_label()
        az_tip = "relative to the aircraft's nose (0 = ahead)" if airborne else "compass bearing, 0 = north"
        self.fixed_az_spin = make_spin(0.0, 359.9, 1, 0.0, f"Boresight azimuth, {az_tip}.")
        self.fixed_el_spin = make_spin(-90.0, 90.0, 1, 0.0, "Boresight elevation above the horizon.")
        # sensor_field_errors accepts any finite spin rate and any range at
        # or above 0 km, so these spins reach _SENSOR_SPIN_LIMIT (a finite
        # stand-in for "no limit" that a spin box needs): opening a stored
        # sensor and pressing Apply then never clamps a valid value.
        self.spin_rate_spin = make_spin(-_SENSOR_SPIN_LIMIT, _SENSOR_SPIN_LIMIT, 1, 36.0,
                                        "Turn rate about the vertical, degrees per second "
                                        "(negative = anticlockwise). Turns with scenario time.")
        self.spin_el_spin = make_spin(-90.0, 90.0, 1, 0.0, "Boresight elevation while spinning.")

        self.min_range_spin = UnitSpin("distance", "km", 0.0, _SENSOR_SPIN_LIMIT)
        self.min_range_spin.setToolTip("Nothing closer than this is detected.")
        self.max_range_check = QCheckBox("Limit maximum range")
        self.max_range_spin = UnitSpin("distance", "km", 0.0, _SENSOR_SPIN_LIMIT)
        self.max_range_spin.set_value_stored(50.0)
        self.max_range_spin.setToolTip("Nothing farther than this is detected.")
        self._max_range_error = make_error_label()

        self.detection_combo = QComboBox()
        for key, label in _DETECTIONS:
            self.detection_combo.addItem(label, key)
        self.eoir_combo = QComboBox()
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_combo.addItem(preset_name, preset_name)
        self._eoir_error = make_error_label()
        self.eoir_range_label = QLabel()
        self.eoir_range_label.setToolTip("Range at which this EOIR sensor's Pd falls to 50% against the target "
                                         "signature, over flat ground.")
        self.warning_label = QLabel()
        self.warning_label.setObjectName("mutedLabel")
        self.warning_label.setWordWrap(True)

        self._groups, self._forms = {}, {}
        self._build_groups()
        for combo in (self.shape_combo, self.pointing_combo, self.detection_combo):
            combo.currentIndexChanged.connect(self._update_visible_rows)
        self.max_range_check.toggled.connect(self._update_visible_rows)
        self.name_edit.textChanged.connect(self._emit_changed)
        for checkbox in (self.enabled_checkbox, self.max_range_check):
            checkbox.toggled.connect(self._emit_changed)
        for combo in (self.shape_combo, self.pointing_combo, self.target_combo, self.detection_combo, self.eoir_combo):
            combo.currentIndexChanged.connect(self._emit_changed)
        for spin in (self.cone_spin, self.horizontal_spin, self.vertical_spin, self.fixed_az_spin, self.fixed_el_spin,
                     self.spin_rate_spin, self.spin_el_spin, self.min_range_spin, self.max_range_spin):
            spin.valueChanged.connect(self._emit_changed)
        self._update_visible_rows()

    def _build_groups(self) -> None:
        widget, form = form_widget()
        form.addRow("Name:", self.name_edit)
        form.addRow("", self._name_error)
        form.addRow("", self.enabled_checkbox)
        self._groups["identity"] = widget
        widget, form = form_widget()
        form.addRow("Shape:", self.shape_combo)
        form.addRow("Cone half angle (°):", self.cone_spin)
        form.addRow("Horizontal half angle (°):", self.horizontal_spin)
        form.addRow("Vertical half angle (°):", self.vertical_spin)
        self._groups["fov"], self._forms["fov"] = widget, form
        widget, form = form_widget()
        form.addRow("Pointing:", self.pointing_combo)
        form.addRow("Target:", self.target_combo)
        form.addRow("", self._target_error)
        form.addRow("Azimuth (°):", self.fixed_az_spin)
        form.addRow("Elevation (°):", self.fixed_el_spin)
        form.addRow("Spin rate (°/s):", self.spin_rate_spin)
        form.addRow("Spin elevation (°):", self.spin_el_spin)
        self._groups["pointing"], self._forms["pointing"] = widget, form
        widget, form = form_widget()
        form.addRow(unit_label("Minimum range", "distance"), self.min_range_spin)
        form.addRow("", self.max_range_check)
        form.addRow(unit_label("Maximum range", "distance"), self.max_range_spin)
        form.addRow("", self._max_range_error)
        form.addRow("", self.warning_label)
        self._groups["constraints"], self._forms["constraints"] = widget, form
        widget, form = form_widget()
        form.addRow("Detection:", self.detection_combo)
        form.addRow("EOIR sensor:", self.eoir_combo)
        form.addRow("", self._eoir_error)
        form.addRow("Range at Pd 50%:", self.eoir_range_label)
        self._groups["detection"], self._forms["detection"] = widget, form

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    def _update_visible_rows(self, *_args) -> None:
        """Shows only the rows the current choices use: the cone or the box
        angles, the chosen pointing mode's fields, the maximum range while
        it is limited, and the EOIR fields for EOIR detection."""
        conic = self.shape_combo.currentData() == FOV_CONIC
        fov = self._forms["fov"]
        fov.setRowVisible(self.cone_spin, conic)
        fov.setRowVisible(self.horizontal_spin, not conic)
        fov.setRowVisible(self.vertical_spin, not conic)
        pointing = self.pointing_combo.currentData()
        rows = self._forms["pointing"]
        rows.setRowVisible(self.target_combo, pointing == POINT_TARGETED)
        rows.setRowVisible(self.fixed_az_spin, pointing == POINT_FIXED)
        rows.setRowVisible(self.fixed_el_spin, pointing == POINT_FIXED)
        rows.setRowVisible(self.spin_rate_spin, pointing == POINT_SPINNING)
        rows.setRowVisible(self.spin_el_spin, pointing == POINT_SPINNING)
        self._forms["constraints"].setRowVisible(self.max_range_spin, self.max_range_check.isChecked())
        eoir = self.detection_combo.currentData() == DETECT_EOIR
        self._forms["detection"].setRowVisible(self.eoir_combo, eoir)
        self._forms["detection"].setRowVisible(self.eoir_range_label, eoir)

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def set_identity(self, name: str, enabled: bool) -> None:
        self._loading = True
        try:
            self.name_edit.setText(name)
            self.enabled_checkbox.setChecked(enabled)
        finally:
            self._loading = False

    def name(self) -> str:
        return self.name_edit.text().strip()

    def is_enabled(self) -> bool:
        return self.enabled_checkbox.isChecked()

    def settings(self) -> SensorSettings:
        """The form as SensorSettings. Values of hidden rows are kept as
        they are, so switching modes back and forth loses nothing."""
        return SensorSettings(
            fov_shape=self.shape_combo.currentData(),
            cone_half_angle_deg=self.cone_spin.value(),
            horizontal_half_angle_deg=self.horizontal_spin.value(),
            vertical_half_angle_deg=self.vertical_spin.value(),
            pointing=self.pointing_combo.currentData(),
            fixed_az_deg=self.fixed_az_spin.value(),
            fixed_el_deg=self.fixed_el_spin.value(),
            target_ref=self.target_combo.currentData() or "",
            spin_rate_deg_s=self.spin_rate_spin.value(),
            spin_el_deg=self.spin_el_spin.value(),
            min_range_km=self.min_range_spin.value_stored(),
            max_range_km=self.max_range_spin.value_stored() if self.max_range_check.isChecked() else None,
            detection=self.detection_combo.currentData(),
            eoir_preset_id=self.eoir_combo.currentData() if self.detection_combo.currentData() == DETECT_EOIR
            else None,
        )

    def set_settings(self, settings: SensorSettings) -> None:
        """Shows settings. A target_ref the Target list doesn't contain
        (an object deleted since) is added as "Missing object", so the
        stored value isn't silently swapped for another target."""
        self._loading = True
        try:
            select_data(self.shape_combo, settings.fov_shape)
            self.cone_spin.setValue(settings.cone_half_angle_deg)
            self.horizontal_spin.setValue(settings.horizontal_half_angle_deg)
            self.vertical_spin.setValue(settings.vertical_half_angle_deg)
            select_data(self.pointing_combo, settings.pointing)
            if self.target_combo.findData(settings.target_ref) < 0:
                self.target_combo.addItem(f"Missing object ({settings.target_ref})", settings.target_ref)
            select_data(self.target_combo, settings.target_ref)
            self.fixed_az_spin.setValue(settings.fixed_az_deg % 360.0)
            self.fixed_el_spin.setValue(settings.fixed_el_deg)
            self.spin_rate_spin.setValue(settings.spin_rate_deg_s)
            self.spin_el_spin.setValue(settings.spin_el_deg)
            self.min_range_spin.set_value_stored(settings.min_range_km)
            self.max_range_check.setChecked(settings.max_range_km is not None)
            if settings.max_range_km is not None:
                self.max_range_spin.set_value_stored(settings.max_range_km)
            select_data(self.detection_combo, settings.detection)
            if settings.eoir_preset_id is not None:
                select_data(self.eoir_combo, settings.eoir_preset_id)
            self._update_visible_rows()
        finally:
            self._loading = False

    def _on_units_changed(self, _units=None) -> None:
        self.units_changed.emit()

    def set_eoir_range_text(self, text: str) -> None:
        self.eoir_range_label.setText(text)

    def set_warning(self, text: str) -> None:
        self.warning_label.setText(text)

    def validation_errors(self) -> dict[str, str]:
        errors = {} if self.name() else {"name": "Enter a name."}
        errors.update(sensor_field_errors(self.settings()))
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
        set_field_error(self.target_combo, self._target_error, errors.get("target_ref"))
        set_field_error(self.max_range_spin, self._max_range_error, errors.get("max_range_km"))
        set_field_error(self.eoir_combo, self._eoir_error, errors.get("eoir_preset_id"))


def antenna_summary_text(antenna: AntennaSettings, frequency_mhz: float | None) -> str:
    """One line describing an antenna (spec 3.1), for example
    "Peak 37.7 dBi · beamwidth 1.9° az × 1.9° el · first sidelobe -17.6 dB".
    A beamwidth of 360 degrees reads "all-round"; when both are all-round
    the line says just "beamwidth all-round". A sector antenna describes
    its sector instead. Values that can't be evaluated (a physical size
    with no frequency) give "Can't evaluate: <reason>"."""
    if antenna.model == MODEL_SECTOR:
        sector = antenna_sector(antenna)
        if sector is None:
            return "Legacy sector antenna: all-round"
        return f"Legacy sector antenna: {sector[1]:g}° wide, facing {sector[0]:g}°"
    if antenna.model == MODEL_FILE and antenna.pattern is None:
        return "Import a pattern file"
    try:
        peak = peak_gain_dbi(antenna, frequency_mhz)
        width_az, width_el = beamwidths_deg(antenna, frequency_mhz)
    except (ValueError, OverflowError, ZeroDivisionError, KeyError, TypeError) as exc:
        # KeyError/TypeError: a File model with no pattern imported yet.
        return f"Can't evaluate: {exc}"

    def width_text(width: float) -> str:
        return "all-round" if width >= 360.0 else f"{width:.1f}°"

    if width_az >= 360.0 and width_el >= 360.0:
        beam = "beamwidth all-round"
    else:
        beam = f"beamwidth {width_text(width_az)} az × {width_text(width_el)} el"
    parts = [f"Peak {peak:.1f} dBi", beam]
    if antenna.model == MODEL_GAUSSIAN:
        # STK shows all three linked Gaussian values; the one not typed in
        # here is the dish diameter (needs a frequency for its wavelength).
        diameter = gaussian_diameter_m(antenna, frequency_mhz)
        if diameter is not None:
            parts.append(f"diameter {diameter:.2f} m")
    sidelobe = first_sidelobe_db(antenna)
    if sidelobe is not None:
        parts.append(f"first sidelobe {sidelobe:.1f} dB")
    return " · ".join(parts)


# Every number field of the model group: (label, decimals, tooltip). Zero
# decimals means an integer field, edited in a QSpinBox; the others use a
# QDoubleSpinBox. Each spin's range is the field's ANTENNA_FIELD_RANGES
# entry, the same limits antenna_field_errors enforces on files.
_ANTENNA_NUMBER_FIELDS = {
    "peak_gain_dbi": ("Peak gain (dBi):", 1, "Gain at the centre of the beam."),
    "beamwidth_az_deg": ("Azimuth beamwidth (°):", 2, "Full width of the beam at -3 dB, side to side."),
    "beamwidth_el_deg": ("Elevation beamwidth (°):", 2, "Full width of the beam at -3 dB, up and down."),
    "diameter_m": ("Diameter (m):", 2, "Dish diameter."),
    "width_m": ("Width (m):", 2, "Aperture width; sets the azimuth beamwidth."),
    "height_m": ("Height (m):", 2, "Aperture height; sets the elevation beamwidth."),
    "efficiency": ("Efficiency:", 2, "Aperture efficiency, 0.05 to 1 (a typical dish is 0.55 to 0.7)."),
    "csc2_el_min_deg": ("Cosecant² from elevation (°):", 1, "Elevation of the beam's peak, where the csc² shape starts."),
    "csc2_el_max_deg": ("Cosecant² to elevation (°):", 1, "Elevation where the csc² shape ends; above it the gain is the floor."),
    "array_n_az": ("Elements across:", 0, "Number of elements in each row; sets the azimuth beam."),
    "array_n_el": ("Elements up:", 0, "Number of rows; sets the elevation beam."),
    "array_spacing_wl": ("Element spacing (λ):", 2,
                         "Distance between elements in wavelengths. Above about 0.5 λ, steering grows grating lobes."),
    "element_exponent": ("Element pattern exponent n:", 2,
                         "Each element's pattern is cosⁿ of the angle off the array face; it also sets the scan loss."),
    "steer_limit_deg": ("Steering limit (°):", 1, "Largest electronic steering angle off the array face, in each axis."),
    "helix_turns": ("Turns:", 0, "Number of helix turns N."),
    "helix_circumference_wl": ("Circumference (λ):", 2, "Helix circumference C in wavelengths (axial mode: 0.75 to 1.33)."),
    "helix_spacing_wl": ("Turn spacing (λ):", 2, "Distance between turns S in wavelengths."),
    "floor_db": ("Sidelobe floor (dB below peak):", 1, "No direction gets less gain than the peak minus this."),
}

# Which number fields each model's formula reads (spec 2.1), plus the
# sidelobe floor for every model that has sidelobes. The physical-size
# models (parabolic, rectangular, cosine) depend on size_mode and are in
# _SIZE_MODEL_FIELDS instead.
_MODEL_FIELDS = {
    MODEL_ISOTROPIC: (),
    MODEL_SECTOR: (),
    MODEL_CSC2: ("peak_gain_dbi", "beamwidth_az_deg", "beamwidth_el_deg", "csc2_el_min_deg", "csc2_el_max_deg",
                 "floor_db"),
    MODEL_PHASED_ARRAY: ("array_n_az", "array_n_el", "array_spacing_wl", "element_exponent", "steer_limit_deg",
                         "efficiency", "floor_db"),
    MODEL_DIPOLE: ("floor_db",),
    MODEL_HELIX: ("helix_turns", "helix_circumference_wl", "helix_spacing_wl", "floor_db"),
    MODEL_FILE: ("floor_db",),
}
_RECTANGULAR_FIELDS = {
    SIZE_BEAMWIDTH: ("peak_gain_dbi", "beamwidth_az_deg", "beamwidth_el_deg", "efficiency", "floor_db"),
    SIZE_PHYSICAL: ("peak_gain_dbi", "width_m", "height_m", "efficiency", "floor_db"),
}
_SIZE_MODEL_FIELDS = {
    MODEL_PARABOLIC: {
        SIZE_BEAMWIDTH: ("peak_gain_dbi", "beamwidth_az_deg", "efficiency", "floor_db"),
        SIZE_PHYSICAL: ("peak_gain_dbi", "diameter_m", "efficiency", "floor_db"),
    },
    MODEL_RECTANGULAR: _RECTANGULAR_FIELDS,
    MODEL_COSINE: _RECTANGULAR_FIELDS,
}
_SCAN_CHOICES = (
    (SCAN_FIXED, "Fixed"), (SCAN_ROTATING, "Rotating"), (SCAN_SECTOR, "Sector scan"), (SCAN_TRACK, "Track a target"),
)
_SIZE_CHOICES = ((SIZE_BEAMWIDTH, "Beamwidths"), (SIZE_PHYSICAL, "Physical size"))
# The Gaussian model's fields per STK input ("Use Beamwidth" / "Use
# Diameter" / "Use Main-lobe Gain"). Efficiency links the diameter to the
# gain, so every choice shows it. Given by beamwidth keeps the optional
# Enter peak gain, which older files use to set the gain on its own.
_GAUSSIAN_CHOICES = (
    (GAUSSIAN_INPUT_BEAMWIDTH, "Beamwidth"), (GAUSSIAN_INPUT_DIAMETER, "Diameter"),
    (GAUSSIAN_INPUT_GAIN, "Main-lobe gain"),
)
_GAUSSIAN_FIELDS = {
    GAUSSIAN_INPUT_BEAMWIDTH: ("peak_gain_dbi", "beamwidth_az_deg", "beamwidth_el_deg", "efficiency", "floor_db"),
    GAUSSIAN_INPUT_DIAMETER: ("diameter_m", "efficiency", "floor_db"),
    GAUSSIAN_INPUT_GAIN: ("peak_gain_dbi", "efficiency", "floor_db"),
}
_PEAK_GAIN_DEFAULT_DBI = 30.0  # shown in the greyed-out peak spin while the gain is derived


class AntennaForm(QObject):
    """Every setting of one antenna (spec 3.1), built like RadarForm:
    groups of widgets that Properties windows place on their pages, plus
    settings() / set_settings() / validation_errors() and a changed
    signal for user edits.

    Groups: "identity" (name and Enabled; only with show_identity, for an
    Antenna attachment's own window), "frequency" (the frequency the
    antenna is evaluated at when no radar supplies one), "model" (the
    model dropdown, the size choice for parabolic/rectangular/cosine, the
    Gaussian's "Beam given by" choice (beamwidth, diameter or main-lobe
    gain, as in STK), only
    the selected model's own number fields, and Import pattern... for the
    File model), "derived" (the summary line from antenna_summary_text and
    the phased array's grating-lobe warning), "pointing" (scan mode and
    its fields; hidden for the dipole and sector, which don't point) and
    "sector" (the legacy facing and width; shown only for the sector
    model). airborne: azimuths are relative to the nose. targets: (label,
    target_ref) pairs for Track, C1's sensor target list."""

    changed = Signal()

    def __init__(self, airborne: bool, targets: list[tuple[str, str]], show_identity: bool = False, parent=None):
        super().__init__(parent)
        self._loading = False
        self._show_identity = show_identity
        self._radar_frequency: float | None = None
        self._pattern: dict | None = None
        self._pattern_error: str | None = None
        self._visible: set[str] = set()

        self.name_edit = QLineEdit()
        self._name_error = make_error_label()
        self.enabled_checkbox = QCheckBox("Enabled")
        self.enabled_checkbox.setChecked(True)
        self.enabled_checkbox.setToolTip(
            "Marks the antenna as in use. Radars linked to it keep using it either way; "
            "turn the radar's Radiating off to silence it."
        )
        minimum, maximum = RF_FIELD_RANGES["frequency_mhz"]
        self.frequency_spin = make_spin(
            minimum, maximum, 1, DEFAULT_ANTENNA_FREQUENCY_MHZ,
            "Frequency the antenna's size, plot and summary are worked out at. A radar with real RF values "
            "uses its own frequency instead.",
        )
        self.model_combo = QComboBox()
        for model in ANTENNA_MODELS:
            self.model_combo.addItem(ANTENNA_MODEL_LABELS[model], model)
        self.model_combo.setToolTip("The pattern formula (spec section 2.1).")
        self.size_combo = QComboBox()
        for value, label in _SIZE_CHOICES:
            self.size_combo.addItem(label, value)
        self.size_combo.setToolTip("Give the beam as -3 dB beamwidths, or as the antenna's physical size.")
        self.gaussian_combo = QComboBox()
        for value, label in _GAUSSIAN_CHOICES:
            self.gaussian_combo.addItem(label, value)
        self.gaussian_combo.setToolTip(
            "Which value you type in, as in STK; the other two are worked out from it and shown under Derived. "
            "Main-lobe gain G and beamwidth θ: G·θ² = π². Diameter D: G = efficiency·(πD/λ)²."
        )
        self.peak_gain_checkbox = QCheckBox("Enter peak gain")
        self.peak_gain_checkbox.setToolTip("Off: the peak gain is worked out from the beamwidths or the size.")
        self._number_spins: dict[str, QDoubleSpinBox | QSpinBox] = {}
        for name, (label, decimals, tooltip) in _ANTENNA_NUMBER_FIELDS.items():
            low, high = ANTENNA_FIELD_RANGES[name]
            if decimals == 0:
                spin = QSpinBox()
                spin.setRange(int(low), int(high))
                spin.setToolTip(tooltip)
            else:
                spin = make_spin(low, high, decimals, low, tooltip)
            self._number_spins[name] = spin
        self._csc2_error = make_error_label()
        # STK's back-lobe gain: an absolute dBi level that no direction's
        # gain drops below (ticked), instead of only "floor dB below peak".
        self.back_lobe_checkbox = QCheckBox("Absolute back-lobe gain (dBi):")
        self.back_lobe_checkbox.setToolTip("Ticked: no direction, behind the antenna included, gets less gain "
                                           "than this. Off: only the sidelobe floor (dB below peak) applies.")
        self.back_lobe_spin = make_spin(*BACK_LOBE_RANGE_DBI, 1, -20.0, "Lowest gain in any direction, in dBi.")
        self.import_button = QPushButton("Import pattern...")
        self.import_button.setToolTip("Read an MSI Planet (.msi, .pln) or CSV antenna pattern file.")
        self.pattern_label = QLabel("No pattern imported")
        self.pattern_label.setWordWrap(True)
        self._pattern_error_label = make_error_label()
        self.derived_label = QLabel()
        self.derived_label.setWordWrap(True)
        self.grating_label = QLabel()
        self.grating_label.setObjectName("mutedLabel")
        self.grating_label.setWordWrap(True)

        self.scan_combo = QComboBox()
        for value, label in _SCAN_CHOICES:
            self.scan_combo.addItem(label, value)
        azimuth_tip = "relative to the aircraft's nose (0 = straight ahead)" if airborne else "compass bearing, 0 = north"
        self.az_spin = make_spin(-180.0, 360.0, 1, 0.0, f"Azimuth the beam points at, {azimuth_tip}. For a "
                                 "rotating antenna, where it points at scenario time 0; for a sector scan, the "
                                 "centre of the scan.")
        low, high = ANTENNA_FIELD_RANGES["el_deg"]
        self.el_spin = make_spin(low, high, 1, 0.0, "Elevation the beam points at, degrees above the horizon.")
        low, high = ANTENNA_FIELD_RANGES["scan_period_s"]
        self.period_spin = make_spin(low, high, 1, 10.0, "Time for one full rotation, or one full back-and-forth scan.")
        low, high = ANTENNA_FIELD_RANGES["scan_width_deg"]
        self.scan_width_spin = make_spin(low, high, 1, 90.0, "Full width of the sector scan, centred on Azimuth.")
        self.clockwise_checkbox = QCheckBox("Clockwise")
        self.clockwise_checkbox.setChecked(True)
        self.target_combo = QComboBox()
        for label, target_ref in targets:
            self.target_combo.addItem(label, target_ref)
        self.target_combo.setToolTip("What a tracking antenna points at.")
        self._pointing_note = QLabel("This antenna doesn't point anywhere: its pattern is the same in every azimuth.")
        self._pointing_note.setObjectName("mutedLabel")
        self._pointing_note.setWordWrap(True)
        self.facing_spin = make_spin(0.0, 359.9, 1, 0.0, f"Direction the sector faces, {azimuth_tip}.")
        self.sector_width_spin = make_spin(1.0, 360.0, 1, 360.0, "Full width of the sector. 360 = all-round.")

        self._groups = self._build_groups(airborne)

        self.import_button.clicked.connect(self.import_pattern)
        for widget_signal in (
            self.name_edit.textChanged, self.enabled_checkbox.toggled, self.frequency_spin.valueChanged,
            self.model_combo.currentIndexChanged, self.size_combo.currentIndexChanged,
            self.gaussian_combo.currentIndexChanged,
            self.peak_gain_checkbox.toggled, self.scan_combo.currentIndexChanged, self.az_spin.valueChanged,
            self.back_lobe_checkbox.toggled, self.back_lobe_spin.valueChanged,
            self.el_spin.valueChanged, self.period_spin.valueChanged, self.scan_width_spin.valueChanged,
            self.clockwise_checkbox.toggled, self.target_combo.currentIndexChanged, self.facing_spin.valueChanged,
            self.sector_width_spin.valueChanged, *(spin.valueChanged for spin in self._number_spins.values()),
        ):
            widget_signal.connect(self._on_edit)
        self.set_settings(AntennaSettings())

    def _build_groups(self, airborne: bool) -> dict[str, QWidget]:
        groups = {}
        if self._show_identity:
            widget, form = form_widget()
            form.addRow("Name:", self.name_edit)
            form.addRow("", self._name_error)
            form.addRow("", self.enabled_checkbox)
            groups["identity"] = widget
        widget, form = form_widget()
        form.addRow("Frequency (MHz):", self.frequency_spin)
        groups["frequency"] = widget
        widget, self._model_form = form_widget()
        self._model_form.addRow("Model:", self.model_combo)
        self._model_form.addRow("Size given as:", self.size_combo)
        self._model_form.addRow("Beam given by:", self.gaussian_combo)
        self._model_form.addRow("", self.peak_gain_checkbox)
        for name, (label, _decimals, _tooltip) in _ANTENNA_NUMBER_FIELDS.items():
            self._model_form.addRow(label, self._number_spins[name])
            if name == "csc2_el_min_deg":
                self._model_form.addRow("", self._csc2_error)
        back_lobe_row = QWidget()
        row = QHBoxLayout(back_lobe_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.back_lobe_checkbox)
        row.addWidget(self.back_lobe_spin, 1)
        self._model_form.addRow("Back lobe:", back_lobe_row)
        self._model_form.addRow("", self.import_button)
        self._model_form.addRow("Pattern:", self.pattern_label)
        self._model_form.addRow("", self._pattern_error_label)
        groups["model"] = widget
        widget, form = form_widget()
        form.addRow("Derived:", self.derived_label)
        form.addRow("", self.grating_label)
        groups["derived"] = widget
        widget, self._pointing_form = form_widget()
        self._pointing_form.addRow("", self._pointing_note)
        self._pointing_form.addRow("Pointing:", self.scan_combo)
        self._pointing_form.addRow("Azimuth, relative to nose (°):" if airborne else "Azimuth (°):", self.az_spin)
        self._pointing_form.addRow("Elevation (°):", self.el_spin)
        self._pointing_form.addRow("Scan period (s):", self.period_spin)
        self._pointing_form.addRow("Scan width (°):", self.scan_width_spin)
        self._pointing_form.addRow("", self.clockwise_checkbox)
        self._pointing_form.addRow("Target:", self.target_combo)
        groups["pointing"] = widget
        widget, form = form_widget()
        form.addRow("Facing, relative to nose (°):" if airborne else "Facing (°):", self.facing_spin)
        form.addRow("Sector width (°):", self.sector_width_spin)
        groups["sector"] = widget
        return groups

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    # -- behaviour ---------------------------------------------------------------

    def _on_edit(self, *_args) -> None:
        """Any widget edit: re-shows the right rows and the derived line,
        then emits changed (not while set_settings is loading values)."""
        if self._loading:
            return
        self._refresh()
        self.changed.emit()

    def _refresh(self) -> None:
        """Shows only the selected model's rows and the selected scan
        mode's rows, enables the peak gain spin only while Enter peak gain
        is ticked, and rewrites the derived line, the grating-lobe warning
        and the pattern label."""
        model = self.model_combo.currentData()
        size_mode = self.size_combo.currentData()
        if model == MODEL_GAUSSIAN:
            fields = _GAUSSIAN_FIELDS[self.gaussian_combo.currentData()]
        elif model in _SIZE_MODEL_FIELDS:
            fields = _SIZE_MODEL_FIELDS[model][size_mode]
        else:
            fields = _MODEL_FIELDS[model]
        self._visible = set(fields)
        for name, spin in self._number_spins.items():
            self._model_form.setRowVisible(spin, name in self._visible)
        self._model_form.setRowVisible(self.size_combo, model in _SIZE_MODEL_FIELDS)
        self._model_form.setRowVisible(self.gaussian_combo, model == MODEL_GAUSSIAN)
        # Given by main-lobe gain, the gain is the input itself: always
        # typed in, so the Enter peak gain tick box has nothing to switch.
        self._model_form.setRowVisible(
            self.peak_gain_checkbox, "peak_gain_dbi" in self._visible and not self._gain_is_input(),
        )
        self._number_spins["peak_gain_dbi"].setEnabled(self.peak_gain_checkbox.isChecked() or self._gain_is_input())
        self._model_form.setRowVisible(self._csc2_error, model == MODEL_CSC2)
        # The back-lobe level is only typed in while its tick box is on.
        self.back_lobe_spin.setEnabled(self.back_lobe_checkbox.isChecked())
        for widget in (self.import_button, self.pattern_label, self._pattern_error_label):
            self._model_form.setRowVisible(widget, model == MODEL_FILE)
        if self._pattern is not None:
            self.pattern_label.setText(
                f"{self._pattern.get('name') or 'Unnamed'} ({self._pattern['format'].upper()}, "
                f"peak {self._pattern['peak_dbi']:.1f} dBi)"
            )
        else:
            self.pattern_label.setText("No pattern imported")
        set_field_error(self.import_button, self._pattern_error_label, self._pattern_error)

        points = model not in UNSTEERED_MODELS
        scan = self.scan_combo.currentData()
        self._pointing_form.setRowVisible(self._pointing_note, not points)
        rows = {
            self.scan_combo: points,
            self.az_spin: points and (scan != SCAN_TRACK or model == MODEL_PHASED_ARRAY),
            self.el_spin: points and (scan != SCAN_TRACK or model == MODEL_PHASED_ARRAY),
            self.period_spin: points and scan in (SCAN_ROTATING, SCAN_SECTOR),
            self.scan_width_spin: points and scan == SCAN_SECTOR,
            self.clockwise_checkbox: points and scan == SCAN_ROTATING,
            self.target_combo: points and scan == SCAN_TRACK,
        }
        for widget, visible in rows.items():
            self._pointing_form.setRowVisible(widget, visible)
        self._groups["sector"].setVisible(model == MODEL_SECTOR)

        settings = self.settings()
        self.derived_label.setText(antenna_summary_text(settings, self.effective_frequency()))
        warning = grating_lobe_warning(settings) if model == MODEL_PHASED_ARRAY else None
        self.grating_label.setText(warning or "")

    def _gain_is_input(self) -> bool:
        """True for a Gaussian given by its main-lobe gain."""
        return (
            self.model_combo.currentData() == MODEL_GAUSSIAN
            and self.gaussian_combo.currentData() == GAUSSIAN_INPUT_GAIN
        )

    def import_pattern(self) -> None:
        """Import pattern...: asks for an MSI Planet (.msi, .pln) or CSV
        file and reads it with read_msi / read_csv (by extension: .csv is
        CSV, anything else MSI). A good file becomes the antenna's pattern;
        a bad one leaves the previous pattern in place and shows the
        reader's message (with its line number) under the button. A
        cancelled dialog changes nothing."""
        path, _filter = QFileDialog.getOpenFileName(
            None, "Import antenna pattern", "", "Antenna patterns (*.msi *.pln *.csv);;All files (*)",
        )
        if not path:
            return
        reader = read_csv if path.lower().endswith(".csv") else read_msi
        try:
            pattern = reader(path)
        except PatternFileError as exc:
            self._pattern_error = str(exc)
        else:
            self._pattern, self._pattern_error = pattern, None
        self._refresh()
        if not self._loading:
            self.changed.emit()

    # -- values ------------------------------------------------------------------

    def set_identity(self, name: str, enabled: bool) -> None:
        self._loading = True
        try:
            self.name_edit.setText(name)
            self.enabled_checkbox.setChecked(enabled)
        finally:
            self._loading = False

    def name(self) -> str:
        return self.name_edit.text().strip()

    def is_enabled(self) -> bool:
        return self.enabled_checkbox.isChecked()

    def effective_frequency(self) -> float:
        """The frequency the antenna is evaluated at here: the radar's RF
        frequency when set_radar_frequency gave one (plan ruling 11), else
        this form's own frequency."""
        return self._radar_frequency if self._radar_frequency is not None else self.frequency_spin.value()

    def set_radar_frequency(self, frequency_mhz: float | None) -> None:
        """Called by a radar's form: its RF frequency while "Use real RF
        values" is on, None otherwise. While a radar frequency is set the
        form's own frequency is greyed out, because the radar's wins."""
        self._radar_frequency = frequency_mhz
        self.frequency_spin.setEnabled(frequency_mhz is None)
        self.frequency_spin.setToolTip(
            "Not used: the radar's own RF frequency sets this antenna's size and pattern."
            if frequency_mhz is not None else
            "Frequency the antenna's size, plot and summary are worked out at. A radar with real RF values "
            "uses its own frequency instead."
        )
        self._refresh()

    def visible_fields(self) -> set[str]:
        """Names of the model group's number fields shown for the selected
        model and size choice (for tests)."""
        return set(self._visible)

    def settings(self) -> AntennaSettings:
        """The form as AntennaSettings. Every number field is written,
        shown or not, so switching models back and forth keeps values.
        peak_gain_dbi is None while Enter peak gain is off, except for a
        Gaussian given by its main-lobe gain, where the gain is the input. pattern is
        kept only for the File model. A sector antenna stores its facing
        and width (None and None for a 360 degree width, meaning
        all-round) and no frequency; every other model stores the form's
        frequency."""
        model = self.model_combo.currentData()
        settings = AntennaSettings(model=model, size_mode=self.size_combo.currentData(),
                                   gaussian_input=self.gaussian_combo.currentData(),
                                   scan=self.scan_combo.currentData())
        for name, spin in self._number_spins.items():
            setattr(settings, name, spin.value())
        if not self.peak_gain_checkbox.isChecked() and not self._gain_is_input():
            settings.peak_gain_dbi = None
        settings.az_deg, settings.el_deg = self.az_spin.value(), self.el_spin.value()
        settings.scan_period_s, settings.scan_width_deg = self.period_spin.value(), self.scan_width_spin.value()
        settings.scan_clockwise = self.clockwise_checkbox.isChecked()
        settings.target_ref = self.target_combo.currentData() or TARGET_SUT
        settings.pattern = copy.deepcopy(self._pattern) if model == MODEL_FILE else None
        settings.back_lobe_dbi = self.back_lobe_spin.value() if self.back_lobe_checkbox.isChecked() else None
        if model == MODEL_SECTOR:
            width = self.sector_width_spin.value()
            if width < 360.0:
                settings.sector_facing_deg, settings.sector_width_deg = self.facing_spin.value(), width
            settings.frequency_mhz = None
        else:
            settings.frequency_mhz = self.frequency_spin.value()
        return settings

    def set_settings(self, settings: AntennaSettings) -> None:
        """Shows settings. A missing frequency shows the default 9500 MHz,
        a derived peak gain shows Enter peak gain off, and an all-round
        sector shows facing 0 and width 360. A track target that isn't in
        the target list leaves the first target selected."""
        self._loading = True
        try:
            select_data(self.model_combo, settings.model)
            select_data(self.size_combo, settings.size_mode)
            select_data(self.gaussian_combo, settings.gaussian_input)
            for name, spin in self._number_spins.items():
                value = getattr(settings, name)
                if name == "peak_gain_dbi":
                    self.peak_gain_checkbox.setChecked(value is not None)
                    value = value if value is not None else _PEAK_GAIN_DEFAULT_DBI
                spin.setValue(value)
            select_data(self.scan_combo, settings.scan)
            self.back_lobe_checkbox.setChecked(settings.back_lobe_dbi is not None)
            if settings.back_lobe_dbi is not None:
                self.back_lobe_spin.setValue(settings.back_lobe_dbi)
            # antenna_field_errors accepts any finite azimuth; one outside
            # the spin's -180..360 is shown folded into 0..360 (the same
            # direction, as SensorForm does for fixed_az_deg) instead of
            # being clamped to the end of the range, which would turn it.
            az = settings.az_deg
            self.az_spin.setValue(az if self.az_spin.minimum() <= az <= self.az_spin.maximum() else az % 360.0)
            self.el_spin.setValue(settings.el_deg)
            self.period_spin.setValue(settings.scan_period_s)
            self.scan_width_spin.setValue(settings.scan_width_deg)
            self.clockwise_checkbox.setChecked(settings.scan_clockwise)
            select_data(self.target_combo, settings.target_ref)
            self.frequency_spin.setValue(
                settings.frequency_mhz if settings.frequency_mhz is not None else DEFAULT_ANTENNA_FREQUENCY_MHZ
            )
            sector = antenna_sector(settings)
            self.facing_spin.setValue(sector[0] if sector is not None else 0.0)
            self.sector_width_spin.setValue(sector[1] if sector is not None else 360.0)
            self._pattern = copy.deepcopy(settings.pattern)
            self._pattern_error = None
            self._refresh()
        finally:
            self._loading = False

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message: an empty name (identity group only),
        antenna_field_errors' rules on the form's settings (the spin boxes
        already stop out-of-range numbers, so in practice the csc2 limits
        and a File model with no pattern), and a failed pattern import."""
        errors = {}
        if self._show_identity and not self.name():
            errors["name"] = "Enter a name."
        errors.update(antenna_field_errors(self.settings()))
        if self._pattern_error and self.model_combo.currentData() == MODEL_FILE:
            errors["pattern"] = self._pattern_error
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
        set_field_error(self._number_spins["csc2_el_min_deg"], self._csc2_error, errors.get("csc2_el_min_deg"))
        set_field_error(self.import_button, self._pattern_error_label, errors.get("pattern"))


class PatternPlot(QWidget):
    """Two polar cuts through an antenna's beam peak (spec 3.1), drawn
    with QPainter in the palette's text and highlight colours: the
    azimuth cut on the left (0 at the top, angles clockwise) and the
    elevation cut on the right (the horizon to the right of centre, +90
    at the top, -90 at the bottom). The radius is the gain relative to
    peak: 0 dB at the rim, -floor_db at the centre. A dashed circle marks
    -3 dB, so the main lobe's crossing of it shows the -3 dB beamwidth,
    and a dotted circle marks the gain toward the SUT when set_marker_db
    gives one. A sector antenna, an antenna that can't be evaluated or no
    antenna shows a one-line message instead. cuts holds pattern_cuts'
    lists and message the text shown instead of a plot (for tests)."""

    _STEP_DEG = 2.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 200)
        self.cuts: dict[str, list[tuple[float, float]]] = {}
        self.message = "No antenna"
        self._floor_db = 40.0
        self._marker_db: float | None = None

    def set_antenna(self, antenna: AntennaSettings | None, frequency_mhz: float | None) -> None:
        """Recomputes the two cuts (every 2 degrees) and repaints."""
        self.cuts, self.message = {}, ""
        if antenna is None:
            self.message = "No antenna"
        elif antenna.model == MODEL_SECTOR:
            self.message = "Sector antenna: full gain inside the sector, none outside it"
        elif antenna.model == MODEL_FILE and antenna.pattern is None:
            self.message = "Import a pattern file"
        else:
            try:
                self.cuts = pattern_cuts(antenna, frequency_mhz, self._STEP_DEG)
                self._floor_db = antenna.floor_db
            except (ValueError, OverflowError, ZeroDivisionError, KeyError, TypeError) as exc:
                self.message = f"Can't draw this pattern: {exc}"
        self.update()

    def set_marker_db(self, value: float | None) -> None:
        """The current gain toward the SUT, relative to peak (None hides
        the marker)."""
        self._marker_db = value
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        text_color = self.palette().color(QPalette.Text)
        curve_color = self.palette().color(QPalette.Highlight)
        painter.setPen(QPen(text_color, 1))
        if not self.cuts:
            painter.drawText(QRectF(self.rect()), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        radius = max(min(self.width() / 4.0, self.height() / 2.0) - 18.0, 10.0)
        centres = (QPointF(self.width() * 0.25, self.height() / 2.0 + 6.0),
                   QPointF(self.width() * 0.75, self.height() / 2.0 + 6.0))

        def scaled(rel_db: float) -> float:
            # 0 dB at the rim, -floor_db at the centre, clamped to the circle.
            return radius * min(max(1.0 + rel_db / self._floor_db, 0.0), 1.0)

        for centre, key, title in ((centres[0], "az", "Azimuth"), (centres[1], "el", "Elevation")):
            painter.setPen(QPen(text_color, 1))
            painter.drawEllipse(centre, radius, radius)
            painter.drawText(QPointF(centre.x() - radius, centre.y() - radius - 4.0), title)
            painter.setPen(QPen(text_color, 1, Qt.DashLine))
            r3 = scaled(-3.0)
            painter.drawEllipse(centre, r3, r3)
            if self._marker_db is not None:
                painter.setPen(QPen(text_color, 1, Qt.DotLine))
                rm = scaled(self._marker_db)
                painter.drawEllipse(centre, rm, rm)
            path = QPainterPath()
            for index, (angle, rel_db) in enumerate(self.cuts[key]):
                r = scaled(rel_db)
                theta = math.radians(angle)
                if key == "az":
                    point = QPointF(centre.x() + r * math.sin(theta), centre.y() - r * math.cos(theta))
                else:
                    point = QPointF(centre.x() + r * math.cos(theta), centre.y() - r * math.sin(theta))
                if index == 0:
                    path.moveTo(point)
                else:
                    path.lineTo(point)
            painter.setPen(QPen(curve_color, 2))
            painter.drawPath(path)
        painter.setPen(QPen(text_color, 1))
        painter.drawText(QPointF(4.0, self.height() - 4.0),
                         f"Rim 0 dB, centre -{self._floor_db:g} dB, dashed -3 dB"
                         + (f", dotted SUT {self._marker_db:.1f} dB" if self._marker_db is not None else ""))


class PdRangeGraph(QWidget):
    """Detection probability (0-1, vertical) against range (km,
    horizontal), drawn with QPainter in the palette's text and highlight
    colours. marks are (range_km, label) vertical lines, such as "Pd 50%"."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(320, 180)
        self._points: list[tuple[float, float]] = []
        self._marks: list[tuple[float, str]] = []

    def set_curve(self, points: list[tuple[float, float]], marks: list[tuple[float, str]]) -> None:
        self._points = points
        self._marks = marks
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        text_color = self.palette().color(QPalette.Text)
        curve_color = self.palette().color(QPalette.Highlight)
        plot = QRectF(40, 10, max(self.width() - 50, 10), max(self.height() - 40, 10))
        painter.setPen(QPen(text_color, 1))
        painter.drawRect(plot)
        painter.drawText(QPointF(4, plot.top() + 10), "1.0")
        painter.drawText(QPointF(4, plot.bottom()), "0")
        if not self._points:
            painter.drawText(plot, Qt.AlignCenter, "No curve")
            return
        max_range = self._points[-1][0]
        # The x axis divides by max_range, so a curve that ends at 0 km or
        # at a non-finite range (infinity or NaN from extreme radar values)
        # draws as "No curve" instead of raising inside paintEvent.
        if not (math.isfinite(max_range) and max_range > 0.0):
            painter.drawText(plot, Qt.AlignCenter, "No curve")
            return
        painter.drawText(QPointF(plot.right() - 60, plot.bottom() + 16), fmt(max_range, "distance", "km", places=1))

        def to_px(range_km: float, pd: float) -> QPointF:
            return QPointF(plot.left() + plot.width() * range_km / max_range, plot.bottom() - plot.height() * pd)

        path = QPainterPath(to_px(*self._points[0]))
        for range_km, pd in self._points[1:]:
            path.lineTo(to_px(range_km, pd))
        painter.setPen(QPen(curve_color, 2))
        painter.drawPath(path)
        painter.setPen(QPen(text_color, 1, Qt.DashLine))
        for range_km, label in self._marks:
            top, bottom = to_px(range_km, 1.0), to_px(range_km, 0.0)
            painter.drawLine(top, bottom)
            painter.drawText(top + QPointF(3, 12), label)


class RadarPerformancePanel(QWidget):
    """The Radar Performance page (spec 3.4), read-only. With real RF
    values: PRF = 1/PRI, duty cycle = τ/PRI, average power = Pt +
    10·log10(duty), unambiguous range = c·PRI/2, range resolution =
    c·τ/2. Always: range at Pd 50% and 90% against the target (range_at_pd)
    and a Pd-vs-range graph from 0 to 1.5 × the range at Pd 10%. On the
    abstract path the RF-only rows are hidden. values holds each row's
    shown text ("" when hidden), for tests. antenna (update_from): the
    radar's resolved antenna (a linked radar's Antenna); None uses the
    embedded one."""

    _ROWS = (
        ("prf", "PRF:"), ("duty", "Duty cycle:"), ("average_power", "Average power:"),
        ("unambiguous_range", "Unambiguous range:"), ("range_resolution", "Range resolution:"),
        ("range_pd50", "Range at Pd 50%:"), ("range_pd90", "Range at Pd 90%:"),
    )
    _RF_ONLY = ("prf", "duty", "average_power", "unambiguous_range", "range_resolution")

    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: dict[str, str] = {}
        self._labels = {key: QLabel() for key, _title in self._ROWS}
        self._form = QFormLayout()
        for key, title in self._ROWS:
            self._form.addRow(title, self._labels[key])
        self._graph = PdRangeGraph()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self._form)
        layout.addWidget(self._graph, stretch=1)
        self._last_update = None
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)

    def _on_units_changed(self, _units=None) -> None:
        """Writes the last figures again in the new units."""
        if self._last_update is not None:
            self.update_from(*self._last_update)

    def _set(self, key: str, text: str) -> None:
        self.values[key] = text
        self._labels[key].setText(text)
        self._form.setRowVisible(self._labels[key], bool(text))

    def _set_rf_rows(self, rf: dict | None) -> None:
        """Fills the five RF-only rows from rf, or hides them for None. A
        value that makes a formula undefined (a PRI or pulse width of zero)
        shows "--" instead of raising."""
        if rf is None:
            for key in self._RF_ONLY:
                self._set(key, "")
            return
        try:
            pri_s = rf["pri_us"] * 1e-6
            tau_s = rf["pulse_width_us"] * 1e-6
            duty = tau_s / pri_s
            self._set("prf", f"{1.0 / pri_s:.1f} Hz")
            self._set("duty", f"{duty * 100:.3f}%")
            self._set("average_power", f"{rf['transmit_power_dbm'] + 10 * math.log10(duty):.1f} dBm")
            self._set("unambiguous_range", fmt(SPEED_OF_LIGHT_M_S * pri_s / 2 / 1000, "distance", "km", places=1))
            self._set("range_resolution", fmt(SPEED_OF_LIGHT_M_S * tau_s / 2, "short", "m", places=1))
        except (ZeroDivisionError, ValueError):
            for key in self._RF_ONLY:
                self._set(key, "--")

    def show_invalid(self, settings: RadarSettings | None) -> None:
        """While the form has validation errors: every row that would be
        shown reads "--" (the RF-only rows only when settings has real RF
        values, else they stay hidden) and the graph is emptied, so no
        figure from an earlier, valid state stays on the page."""
        rf_text = "--" if settings is not None and settings.rf is not None else ""
        for key in self._RF_ONLY:
            self._set(key, rf_text)
        self._set("range_pd50", "--")
        self._set("range_pd90", "--")
        self._graph.set_curve([], [])

    def update_from(self, settings: RadarSettings | None, target_rcs_m2: float, target_label: str,
                    antenna: AntennaSettings | None = None) -> None:
        # Kept so a units switch can write the same figures again in the new units.
        self._last_update = (settings, target_rcs_m2, target_label, antenna)
        self._set_rf_rows(settings.rf if settings is not None else None)
        if settings is None:
            self._set("range_pd50", "")
            self._set("range_pd90", "")
            self._graph.set_curve([], [])
            return
        # range_at_pd and pd_at_range raise KeyError for an unknown radar
        # type, ZeroDivisionError/ValueError for a target with no radar
        # cross section and OverflowError for extreme RF values (such as a
        # huge transmit power); those show "--" and an empty graph. The
        # graph's points are computed inside the same try, because
        # pd_at_range can raise the same way.
        if antenna is None and settings.antenna is None:
            # A linked radar whose antenna no longer exists.
            self._set("range_pd50", "--")
            self._set("range_pd90", "--")
            self._graph.set_curve([], [])
            return
        try:
            r50 = range_at_pd(settings, target_rcs_m2, 0.5, antenna)
            r90 = range_at_pd(settings, target_rcs_m2, 0.9, antenna)
            r10 = range_at_pd(settings, target_rcs_m2, 0.1, antenna)
            top = 1.5 * r10
            points = [
                (top * i / _GRAPH_SAMPLES, pd_at_range(settings, target_rcs_m2, max(top * i / _GRAPH_SAMPLES, 1e-3), antenna))
                for i in range(_GRAPH_SAMPLES + 1)
            ]
        except (KeyError, ZeroDivisionError, ValueError, OverflowError):
            self._set("range_pd50", "--")
            self._set("range_pd90", "--")
            self._graph.set_curve([], [])
            return
        self._set("range_pd50", f"{fmt(r50, 'distance', 'km', places=1)} against {target_label}")
        self._set("range_pd90", f"{fmt(r90, 'distance', 'km', places=1)} against {target_label}")
        self._graph.set_curve(points, [(r90, "Pd 90%"), (r50, "Pd 50%")])
