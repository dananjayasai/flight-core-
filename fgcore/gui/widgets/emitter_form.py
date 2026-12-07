"""EmitterForm - every emitter setting's input widget, built once and
shared by AddEmitterDialog and the emitter Properties window
(docs/superpowers/specs/2026-12-06-stk-style-workspace-design.md, section
4; the page structure is docs/superpowers/specs/2026-12-06-stk-emitter-
transmitter-options.md, section 6).

The fields are the ones AddEmitterDialog always had, with the same ranges,
defaults and meaning, regrouped the way STK groups a radar:
- basic: name, latitude/longitude (Properties only - Add Emitter uses the
  clicked map point), detection range ring
- radar: radar type preset, "Use real RF values" switch
- mode: waveform (pulsed, fixed PRF - the only one FlightCore models),
  pulse width, PRI, PRF (= 1/PRI, read-only), probability of false alarm
  (read-only, from the preset)
- antenna: gain, mast/antenna height, facing and sector width (Facility,
  Ship and Marine craft only; an airborne emitter uses its own heading)
- transmitter: frequency, peak power
- receiver: bandwidth, noise figure, system losses
- eoir: EOIR sensor preset

group(name) returns each group as a widget with its own form layout. The
host (the Add Emitter dialog shows all of them; the Properties window puts
each on its own page) adds the group widgets to its layout, which
reparents them; this object only keeps references.

"Use real RF values" off (the default) means radar_rf_params() is None, so
detection keeps the preset's abstract reference-range model; on, the 8 RF
fields drive the dBm link budget (docs/superpowers/specs/2026-11-11-dbm-
radar-link-budget-design.md). Choosing a radar type refills the 8 RF fields
from that preset (or from FALLBACK_RF_PRESET_NAME for "None"), so turning
RF on starts from sensible numbers instead of zeros, which would break
every log10 in fgcore.los.detection."""

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QLabel, QLineEdit, QWidget

from fgcore.gui.widgets.field_errors import make_error_label, set_field_error
from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MapMarker, MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0
FALLBACK_RF_PRESET_NAME = "Fire-control radar"
RF_FIELD_NAMES = (
    "transmit_power_dbm", "antenna_gain_dbi", "frequency_mhz", "pulse_width_us", "pri_us",
    "receiver_bandwidth_mhz", "noise_figure_db", "system_losses_db",
)
GROUP_NAMES = ("basic", "radar", "mode", "antenna", "transmitter", "receiver", "eoir")


def _spin(minimum: float, maximum: float, decimals: int, value: float, tooltip: str) -> QDoubleSpinBox:
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setValue(value)
    spin.setToolTip(tooltip)
    return spin


def _select_data(combo: QComboBox, data) -> None:
    """Selects the item whose data equals `data`; None (or an id no longer
    in the combo, such as a removed preset) selects the first item, which
    is always the "None" choice."""
    index = combo.findData(data) if data is not None else -1
    combo.setCurrentIndex(index if index >= 0 else 0)


def _form_widget() -> tuple[QWidget, QFormLayout]:
    widget = QWidget()
    form = QFormLayout(widget)
    form.setContentsMargins(0, 0, 0, 0)
    form.setSpacing(8)
    return widget, form


class EmitterForm(QObject):
    changed = Signal()

    def __init__(
        self, kind: MarkerKind, default_radar_preset_id: str | None = None,
        default_eoir_preset_id: str | None = None, show_position: bool = False, parent=None,
    ):
        super().__init__(parent)
        self._kind = kind
        # True while set_from_marker fills the fields, so that isn't
        # reported as a user change.
        self._loading = False

        self.name_edit = QLineEdit(kind.display_name)
        self.name_edit.selectAll()
        self._name_error = make_error_label()
        if show_position:
            self.lat_spin = _spin(-90.0, 90.0, 6, 0.0, "Latitude in decimal degrees, north positive.")
            self.lon_spin = _spin(-180.0, 180.0, 6, 0.0, "Longitude in decimal degrees, east positive.")
            if kind is MarkerKind.EMITTER_AIRBORNE:
                # An airborne emitter's position is driven by its route or
                # pattern every tick, so it is shown but not editable (and
                # marker_fields leaves it out).
                for spin in (self.lat_spin, self.lon_spin):
                    spin.setEnabled(False)
                    spin.setToolTip("Set by this aircraft's route or pattern.")
        else:
            self.lat_spin = None
            self.lon_spin = None
        self.range_spin = _spin(
            0.0, 2000.0, 1, DEFAULT_EMITTER_RANGE_KM, "Detection range ring shown on the map and 3D view. 0 = no ring."
        )
        self.mast_height_spin = _spin(
            0.0, 500.0, 1, DEFAULT_EMITTER_MAST_HEIGHT_M,
            "Antenna/mast height above ground - used for real line-of-sight calculations.",
        )

        self.radar_preset_combo = QComboBox()
        self.radar_preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.radar_preset_combo.addItem(preset_name, preset_name)
        self.radar_preset_combo.setToolTip(
            "Which radar-type preset this emitter uses for detection-probability modeling. "
            "'None' keeps the purely geometric line-of-sight check only."
        )
        self.eoir_sensor_combo = QComboBox()
        self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_sensor_combo.addItem(preset_name, preset_name)
        self.eoir_sensor_combo.setToolTip(
            "Which EOIR (electro-optical/infrared) sensor preset this emitter uses to passively detect the SUT "
            "by its visual/thermal signature - no transmission involved. 'None' means no EOIR sensor."
        )

        if kind is not MarkerKind.EMITTER_AIRBORNE:
            self.facing_spin = _spin(
                0.0, 359.9, 1, 0.0,
                "Compass bearing this emitter's sensor faces, 0 = north. Only matters if Sector width is below 360.",
            )
            self.sector_width_spin = _spin(
                1.0, 360.0, 1, 360.0,
                "Full width of this emitter's field of regard, centred on Facing. 360 = omnidirectional.",
            )
        else:
            self.facing_spin = None
            self.sector_width_spin = None

        self.enable_rf_checkbox = QCheckBox("Use real RF values")
        self.enable_rf_checkbox.setToolTip(
            "Drive detection from the transmitter, antenna and receiver values below (dBm link budget) "
            "instead of the radar type's abstract reference range."
        )
        self.transmit_power_spin = _spin(-50.0, 120.0, 1, 0.0, "Peak transmit power, dBm.")
        self.antenna_gain_spin = _spin(-10.0, 60.0, 1, 0.0, "Antenna gain, dBi (assumed equal transmit/receive).")
        self.frequency_spin = _spin(1.0, 100000.0, 1, 1.0, "Carrier frequency, MHz.")
        self.pulse_width_spin = _spin(0.001, 1000.0, 3, 0.001, "Pulse width, microseconds.")
        self.pri_spin = _spin(0.01, 1000000.0, 2, 0.01, "Pulse repetition interval, microseconds.")
        self.receiver_bandwidth_spin = _spin(0.001, 1000.0, 3, 0.001, "Receiver (matched-filter) bandwidth, MHz.")
        self.noise_figure_spin = _spin(0.0, 30.0, 1, 0.0, "Receiver noise figure, dB.")
        self.system_losses_spin = _spin(
            0.0, 30.0, 1, 0.0, "Lumped non-free-space losses (feeder, atmospheric, etc.), dB."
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
        self._on_rf_enabled_toggled(False)
        self.prf_label = QLabel()
        self.prf_label.setToolTip("Pulse repetition frequency = 1 / PRI.")
        self.pfa_label = QLabel()
        self.pfa_label.setToolTip("Probability of false alarm, set by the radar type preset.")

        self._groups = self._build_groups(kind)

        self.radar_preset_combo.currentIndexChanged.connect(self._on_radar_preset_changed)
        self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)
        self.pri_spin.valueChanged.connect(self._update_derived_labels)
        self.name_edit.textChanged.connect(self._emit_changed)
        for widget in (self.radar_preset_combo, self.eoir_sensor_combo):
            widget.currentIndexChanged.connect(self._emit_changed)
        self.enable_rf_checkbox.toggled.connect(self._emit_changed)
        spins = [self.range_spin, self.mast_height_spin, *self._rf_spins.values()]
        spins += [s for s in (self.lat_spin, self.lon_spin, self.facing_spin, self.sector_width_spin) if s is not None]
        for spin in spins:
            spin.valueChanged.connect(self._emit_changed)

        # Platform Profile defaults for this kind, selected after every RF
        # spin exists because a radar type change refills them.
        self._loading = True
        _select_data(self.radar_preset_combo, default_radar_preset_id)
        _select_data(self.eoir_sensor_combo, default_eoir_preset_id)
        self._apply_rf_preset_defaults()
        self._loading = False

    def _build_groups(self, kind: MarkerKind) -> dict[str, QWidget]:
        groups = {}
        widget, form = _form_widget()
        form.addRow("Name:", self.name_edit)
        form.addRow("", self._name_error)
        if self.lat_spin is not None:
            form.addRow("Latitude:", self.lat_spin)
            form.addRow("Longitude:", self.lon_spin)
        form.addRow("Detection range ring (km):", self.range_spin)
        groups["basic"] = widget

        widget, form = _form_widget()
        form.addRow("Radar type:", self.radar_preset_combo)
        form.addRow("", self.enable_rf_checkbox)
        groups["radar"] = widget

        widget, form = _form_widget()
        form.addRow("Waveform:", QLabel("Pulsed, fixed PRF (search/track)"))
        form.addRow("Pulse width (µs):", self.pulse_width_spin)
        form.addRow("PRI (µs):", self.pri_spin)
        form.addRow("PRF:", self.prf_label)
        form.addRow("Probability of false alarm:", self.pfa_label)
        groups["mode"] = widget

        widget, form = _form_widget()
        form.addRow("Gain (dBi):", self.antenna_gain_spin)
        form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
        if self.facing_spin is not None:
            form.addRow("Facing (°):", self.facing_spin)
            form.addRow("Sector width (°):", self.sector_width_spin)
        groups["antenna"] = widget

        widget, form = _form_widget()
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("Peak power (dBm):", self.transmit_power_spin)
        groups["transmitter"] = widget

        widget, form = _form_widget()
        form.addRow("Bandwidth (MHz):", self.receiver_bandwidth_spin)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("System losses (dB):", self.system_losses_spin)
        groups["receiver"] = widget

        widget, form = _form_widget()
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
        groups["eoir"] = widget
        return groups

    def group(self, name: str) -> QWidget:
        return self._groups[name]

    # -- behaviour ---------------------------------------------------------------

    def _emit_changed(self, *_args) -> None:
        if not self._loading:
            self.changed.emit()

    def _apply_rf_preset_defaults(self) -> None:
        """Fills the 8 RF fields from the selected radar type (or the
        fallback preset for "None") and updates PRF/Pfa."""
        selected = self.radar_preset_combo.currentData()
        preset = RADAR_PRESETS[selected if selected is not None else FALLBACK_RF_PRESET_NAME]
        for field_name, spin in self._rf_spins.items():
            spin.setValue(getattr(preset, field_name))
        self._update_derived_labels()

    def _on_radar_preset_changed(self, _index: int) -> None:
        self._apply_rf_preset_defaults()

    def _on_rf_enabled_toggled(self, checked: bool) -> None:
        """Enables the 8 RF spins only while "Use real RF values" is on.
        While they are greyed out, each tooltip adds why (and the
        checkbox is on the Radar page in the Properties window)."""
        for spin in self._rf_spins.values():
            spin.setEnabled(checked)
            description = self._rf_tooltips[spin]
            spin.setToolTip(description if checked else f"{description} - turn on Use real RF values (Radar) to edit")

    def _update_derived_labels(self, *_args) -> None:
        """PRF = 1 / PRI (PRI in µs, so PRF in Hz = 1e6 / PRI), and the
        selected radar type's Pfa."""
        self.prf_label.setText(f"{1e6 / self.pri_spin.value():.1f} Hz")
        selected = self.radar_preset_combo.currentData()
        self.pfa_label.setText(f"{RADAR_PRESETS[selected].pfa:g}" if selected is not None else "- (no radar type)")

    # -- values ------------------------------------------------------------------

    def name(self) -> str:
        return self.name_edit.text().strip()

    def lat(self) -> float | None:
        return self.lat_spin.value() if self.lat_spin is not None else None

    def lon(self) -> float | None:
        return self.lon_spin.value() if self.lon_spin is not None else None

    def range_km(self) -> float | None:
        value = self.range_spin.value()
        return value if value > 0.0 else None

    def mast_height_agl_m(self) -> float:
        return self.mast_height_spin.value()

    def radar_preset_id(self) -> str | None:
        return self.radar_preset_combo.currentData()

    def eoir_sensor_preset_id(self) -> str | None:
        return self.eoir_sensor_combo.currentData()

    def facing_deg(self) -> float | None:
        return self.facing_spin.value() if self.facing_spin is not None else None

    def sector_width_deg(self) -> float | None:
        return self.sector_width_spin.value() if self.sector_width_spin is not None else None

    def radar_rf_params(self) -> dict | None:
        """All 8 RF values as one dict, or None while "Use real RF values"
        is off - all or nothing, as the dBm link-budget design requires."""
        if not self.enable_rf_checkbox.isChecked():
            return None
        return {field_name: spin.value() for field_name, spin in self._rf_spins.items()}

    def set_from_marker(self, marker: MapMarker) -> None:
        """Shows an existing emitter's values (Properties window). The
        radar type is selected before the RF values are written, because
        selecting it refills the RF fields from the preset."""
        self._loading = True
        try:
            self.name_edit.setText(marker.name)
            if self.lat_spin is not None:
                self.lat_spin.setValue(marker.lat)
                self.lon_spin.setValue(marker.lon)
            self.range_spin.setValue(marker.range_km or 0.0)
            self.mast_height_spin.setValue(
                marker.mast_height_agl_m if marker.mast_height_agl_m is not None else DEFAULT_EMITTER_MAST_HEIGHT_M
            )
            _select_data(self.radar_preset_combo, marker.radar_preset_id)
            _select_data(self.eoir_sensor_combo, marker.eoir_sensor_preset_id)
            # Refill the RF fields from the selected radar type even when
            # selecting it didn't change the combo's index, so a marker
            # without stored RF values never shows a previous marker's numbers.
            self._apply_rf_preset_defaults()
            if self.facing_spin is not None:
                self.facing_spin.setValue(marker.facing_deg if marker.facing_deg is not None else 0.0)
                self.sector_width_spin.setValue(
                    marker.sector_width_deg if marker.sector_width_deg is not None else 360.0
                )
            rf_enabled = marker.transmit_power_dbm is not None
            self.enable_rf_checkbox.setChecked(rf_enabled)
            if rf_enabled:
                for field_name, spin in self._rf_spins.items():
                    spin.setValue(getattr(marker, field_name))
            self._update_derived_labels()
        finally:
            self._loading = False

    def marker_fields(self) -> dict:
        """The form's values as MarkerStore.update_fields keyword
        arguments. With "Use real RF values" off all 8 RF columns are None,
        which is how the database marks an emitter without RF values."""
        rf = self.radar_rf_params()
        fields = {
            "name": self.name() or self._kind.display_name,
            "range_km": self.range_km(),
            "mast_height_agl_m": self.mast_height_agl_m(),
            "radar_preset_id": self.radar_preset_id(),
            "eoir_sensor_preset_id": self.eoir_sensor_preset_id(),
        }
        if self.facing_spin is not None:
            # An airborne emitter has no facing or sector (it uses its own
            # heading), so these are left out, as lat/lon are, instead of
            # writing None over the stored columns.
            fields["facing_deg"] = self.facing_deg()
            fields["sector_width_deg"] = self.sector_width_deg()
        for field_name in RF_FIELD_NAMES:
            fields[field_name] = rf[field_name] if rf is not None else None
        if self.lat_spin is not None and self._kind is not MarkerKind.EMITTER_AIRBORNE:
            fields["lat"] = self.lat()
            fields["lon"] = self.lon()
        return fields

    def validation_errors(self) -> dict[str, str]:
        """Field key -> message. The spin boxes can't hold out-of-range
        values, so only the name can be invalid."""
        return {"name": "Enter a name."} if not self.name() else {}

    def show_errors(self, errors: dict[str, str]) -> None:
        set_field_error(self.name_edit, self._name_error, errors.get("name"))
