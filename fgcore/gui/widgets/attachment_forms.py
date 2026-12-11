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

import math

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QVBoxLayout, QWidget,
)

from fgcore.attachments.model import (
    DETECT_EOIR, DETECT_GEOMETRY, FOV_CONIC, FOV_RECTANGULAR, POINT_FIXED, POINT_SPINNING, POINT_TARGETED,
    RF_FIELD_RANGES, RadarSettings, SensorSettings, antenna_sector, radar_field_errors, radar_warnings,
    sector_antenna, sensor_field_errors,
)
from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.los.attachment_detection import pd_at_range, range_at_pd
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS

FALLBACK_RF_PRESET_NAME = "Fire-control radar"
SPEED_OF_LIGHT_M_S = 299792458.0
_GRAPH_SAMPLES = 120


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


class RadarForm(QObject):
    """Every setting of one attached radar. airborne: the owner is an
    aircraft or the SUT, so Facing is relative to the nose. allow_none:
    the type combo starts with "None (geometric LOS only)", which the Add
    Emitter dialog uses for "no radar" (settings() is then None).
    show_identity: build the name/Radiating group (an attachment's
    Properties; the Add Emitter dialog names the platform instead).
    show_pointing: build Facing and Sector width (the Add Emitter dialog
    leaves them out for an aircraft, as it always did)."""

    changed = Signal()

    def __init__(self, airborne: bool, allow_none: bool = False, show_identity: bool = True,
                 show_pointing: bool = True, parent=None):
        super().__init__(parent)
        self._loading = False
        self._show_identity = show_identity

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

        self._groups = self._build_groups()

        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)
        self.pri_spin.valueChanged.connect(self._update_derived_labels)
        self.pulse_width_spin.valueChanged.connect(self._update_derived_labels)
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
        form.addRow("PRI (µs):", self.pri_spin)
        form.addRow("", self._rf_errors["pri_us"])
        form.addRow("PRF:", self.prf_label)
        form.addRow("Probability of false alarm:", self.pfa_label)
        form.addRow("", self.warning_label)
        groups["mode"] = widget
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
        self._update_derived_labels()

    def _on_preset_changed(self, _index: int) -> None:
        self._apply_rf_preset_defaults()

    def _on_rf_enabled_toggled(self, checked: bool) -> None:
        """Enables the 8 RF spins only while "Use real RF values" is on.
        While they are greyed out, each tooltip adds why."""
        for spin in self._rf_spins.values():
            spin.setEnabled(checked)
            description = self._rf_tooltips[spin]
            spin.setToolTip(description if checked else f"{description} - turn on Use real RF values to edit")
        self._update_derived_labels()

    def _update_derived_labels(self, *_args) -> None:
        """PRF = 1 / PRI (PRI in µs, so PRF in Hz = 1e6 / PRI), the
        selected type's Pfa, and radar_warnings' message (duty cycle above
        50%), which never blocks Apply."""
        self.prf_label.setText(f"{1e6 / self.pri_spin.value():.1f} Hz")
        selected = self.preset_combo.currentData()
        self.pfa_label.setText(f"{RADAR_PRESETS[selected].pfa:g}" if selected is not None else "- (no radar type)")
        settings = self.settings()
        self.warning_label.setText(" ".join(radar_warnings(settings)) if settings is not None else "")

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
        is off - all or nothing, as the dBm link-budget design requires."""
        if not self.enable_rf_checkbox.isChecked():
            return None
        return {field_name: spin.value() for field_name, spin in self._rf_spins.items()}

    def settings(self) -> RadarSettings | None:
        """The form as RadarSettings, or None for the "None" type. A
        360° sector (or no pointing fields) is stored as facing and sector
        None, which means all-round."""
        preset_id = self.preset_combo.currentData()
        if preset_id is None:
            return None
        facing = sector = None
        if self.sector_width_spin is not None and self.sector_width_spin.value() < 360.0:
            facing, sector = self.facing_spin.value(), self.sector_width_spin.value()
        return RadarSettings(preset_id, self.rf_params(), sector_antenna(facing, sector))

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
            if self.facing_spin is not None:
                sector = antenna_sector(settings.antenna) if settings is not None else None
                all_round = sector is None
                self.facing_spin.setValue(0.0 if all_round else sector[0])
                self.sector_width_spin.setValue(360.0 if all_round else sector[1])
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
        settings = self.settings()
        if settings is not None:
            errors.update(radar_field_errors(settings))
        return errors

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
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

    def __init__(self, airborne: bool, targets: list[tuple[str, str]], parent=None):
        super().__init__(parent)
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
        self.spin_rate_spin = make_spin(-720.0, 720.0, 1, 36.0, "Turn rate about the vertical, degrees per second "
                                        "(negative = anticlockwise). Turns with scenario time.")
        self.spin_el_spin = make_spin(-90.0, 90.0, 1, 0.0, "Boresight elevation while spinning.")

        self.min_range_spin = make_spin(0.0, 5000.0, 2, 0.0, "Nothing closer than this is detected, km.")
        self.max_range_check = QCheckBox("Limit maximum range")
        self.max_range_spin = make_spin(0.01, 5000.0, 2, 50.0, "Nothing farther than this is detected, km.")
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
        form.addRow("Minimum range (km):", self.min_range_spin)
        form.addRow("", self.max_range_check)
        form.addRow("Maximum range (km):", self.max_range_spin)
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
            min_range_km=self.min_range_spin.value(),
            max_range_km=self.max_range_spin.value() if self.max_range_check.isChecked() else None,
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
            self.min_range_spin.setValue(settings.min_range_km)
            self.max_range_check.setChecked(settings.max_range_km is not None)
            if settings.max_range_km is not None:
                self.max_range_spin.setValue(settings.max_range_km)
            select_data(self.detection_combo, settings.detection)
            if settings.eoir_preset_id is not None:
                select_data(self.eoir_combo, settings.eoir_preset_id)
            self._update_visible_rows()
        finally:
            self._loading = False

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
        painter.drawText(QPointF(plot.right() - 60, plot.bottom() + 16), f"{max_range:.1f} km")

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
    shown text ("" when hidden), for tests."""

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
            self._set("unambiguous_range", f"{SPEED_OF_LIGHT_M_S * pri_s / 2 / 1000:.1f} km")
            self._set("range_resolution", f"{SPEED_OF_LIGHT_M_S * tau_s / 2:.1f} m")
        except (ZeroDivisionError, ValueError):
            for key in self._RF_ONLY:
                self._set(key, "--")

    def update_from(self, settings: RadarSettings | None, target_rcs_m2: float, target_label: str) -> None:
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
        try:
            r50 = range_at_pd(settings, target_rcs_m2, 0.5)
            r90 = range_at_pd(settings, target_rcs_m2, 0.9)
            r10 = range_at_pd(settings, target_rcs_m2, 0.1)
            top = 1.5 * r10
            points = [
                (top * i / _GRAPH_SAMPLES, pd_at_range(settings, target_rcs_m2, max(top * i / _GRAPH_SAMPLES, 1e-3)))
                for i in range(_GRAPH_SAMPLES + 1)
            ]
        except (KeyError, ZeroDivisionError, ValueError, OverflowError):
            self._set("range_pd50", "--")
            self._set("range_pd90", "--")
            self._graph.set_curve([], [])
            return
        self._set("range_pd50", f"{r50:.1f} km against {target_label}")
        self._set("range_pd90", f"{r90:.1f} km against {target_label}")
        self._graph.set_curve(points, [(r90, "Pd 90%"), (r50, "Pd 50%")])
