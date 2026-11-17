"""AddEmitterDialog - the map's right-click "Add Emitter" submenu used to
ask only for a name (QInputDialog.getText), silently leaving range_km and
the new mast_height_agl_m at None forever - meaning the coverage-range
ring (both the 2D map's dashed circle and the 3D view's translucent
ring) could never actually appear for any emitter placed through the
normal UI, and no emitter had a real height for line-of-sight math to use
either. This replaces that with a proper small dialog asking for all
three at once, the same "ask right when it's needed" pattern
MapPatternParamsDialog/WaypointTargetDialog already use elsewhere.

Takes the real MarkerKind (not just a display-name string) as of the
emitter facing/sector feature - needed to decide whether to show the
Facing/Sector Width fields at all (Static/Marine/Ship only; Airborne uses
its own tracked heading instead and never gets these two fields).

As of docs/superpowers/specs/2026-11-11-dbm-radar-link-budget-design.md,
also offers 8 real radar-parameter fields (transmit power, antenna gain,
frequency, pulse width, PRI, receiver bandwidth, noise figure, system
losses) behind an "Enable real-RF parameters" checkbox, for EVERY emitter
kind including Airborne (unlike Facing/Sector Width above). Unchecked
(the default) means radar_rf_params() returns None, so a newly-placed
emitter keeps using the existing radar_k/reference-spec detection path
exactly as before this feature existed - opt-in, not a forced change for
every new emitter.

Radar type / EOIR sensor can be pre-selected from the kind's Platform Profile (default_radar_preset_id/default_eoir_preset_id) - see docs/superpowers/specs/2026-11-17-platform-profiles-and-static-emitter-model-design.md.
"""

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit, QVBoxLayout,
)

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0

# Fallback RF defaults used when "Enable real-RF parameters" is checked
# while Radar type is still "None" (no preset to pre-fill from) - the
# Fire-control radar preset's own values, a reasonable generic default
# rather than leaving the fields at 0 (which would make every log10 in
# fgcore.los.detection blow up).
_FALLBACK_RF_PRESET_NAME = "Fire-control radar"


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


def _select_data(combo: QComboBox, data) -> None:
    """Selects the combo item whose userData equals `data`. None, or an id
    not in the combo (e.g. a Platform Profile naming a since-removed
    preset), leaves the current selection alone."""
    if data is None:
        return
    index = combo.findData(data)
    if index >= 0:
        combo.setCurrentIndex(index)


class AddEmitterDialog(QDialog):
    def __init__(
        self, kind: MarkerKind, parent=None,
        default_radar_preset_id: str | None = None, default_eoir_preset_id: str | None = None,
    ):
        super().__init__(parent)
        self._kind = kind
        self.setWindowTitle("Add Emitter")

        self.name_edit = QLineEdit(kind.display_name)
        self.name_edit.selectAll()
        self.range_spin = _spin(0.0, 2000.0, 1, DEFAULT_EMITTER_RANGE_KM)
        self.range_spin.setToolTip("Detection range ring shown on the map and 3D view. 0 = no ring.")
        self.mast_height_spin = _spin(0.0, 500.0, 1, DEFAULT_EMITTER_MAST_HEIGHT_M)
        self.mast_height_spin.setToolTip(
            "Antenna/mast height above ground - used for real line-of-sight calculations."
        )
        self.radar_preset_combo = QComboBox()
        self.radar_preset_combo.addItem("None (geometric LOS only)", None)
        for preset_name in RADAR_PRESETS:
            self.radar_preset_combo.addItem(preset_name, preset_name)
        self.radar_preset_combo.setToolTip(
            "Which radar-type preset this emitter uses for detection-probability modeling. "
            "'None' keeps the existing purely-geometric line-of-sight check only."
        )
        self.radar_preset_combo.currentIndexChanged.connect(self._on_radar_preset_changed)
        self.eoir_sensor_combo = QComboBox()
        self.eoir_sensor_combo.addItem("None (no EOIR sensor)", None)
        for preset_name in EOIR_SENSOR_PRESETS:
            self.eoir_sensor_combo.addItem(preset_name, preset_name)
        self.eoir_sensor_combo.setToolTip(
            "Which EOIR (electro-optical/infrared) sensor preset this emitter uses to "
            "passively detect the SUT by its own visual/thermal signature - a genuinely "
            "different mechanism from Radar type (no transmission involved at all). "
            "'None' means no EOIR sensor on this emitter."
        )

        # Facing/sector - Static/Marine/Ship only. Airborne already has
        # its own tracked heading (set elsewhere, via pattern/route
        # flight, not this dialog) and never gets a transmit/receive
        # sector limit at all - out of scope by design, not an
        # oversight. Defaults (0/360) reproduce today's exact
        # omnidirectional behavior if left untouched.
        self._facing_sector_offered = kind is not MarkerKind.EMITTER_AIRBORNE
        if self._facing_sector_offered:
            self.facing_spin = _spin(0.0, 359.9, 1, 0.0)
            self.facing_spin.setToolTip(
                "Compass bearing this emitter's own sensor faces, 0 = north. "
                "Only matters if Sector width below is narrowed from 360."
            )
            self.sector_width_spin = _spin(1.0, 360.0, 1, 360.0)
            self.sector_width_spin.setToolTip(
                "Full width of this emitter's field of regard, centered on Facing "
                "above. 360 = omnidirectional (today's existing behavior) - narrow "
                "it to model a real radar/sensor that can't see behind itself."
            )
        else:
            self.facing_spin = None
            self.sector_width_spin = None

        # Real-RF parameters - every emitter kind, including Airborne
        # (unlike Facing/Sector above). Unchecked by default: a brand-new
        # emitter keeps using the existing radar_k path unless this is
        # deliberately turned on, same "opt-in, nothing changes unless
        # you touch it" rule as every other field in this dialog.
        self.enable_rf_checkbox = QCheckBox(
            "Enable real-RF parameters (drives detection from real dBm instead of the preset's abstract range)"
        )
        self.enable_rf_checkbox.toggled.connect(self._on_rf_enabled_toggled)

        self.transmit_power_spin = _spin(-50.0, 120.0, 1, 0.0)
        self.transmit_power_spin.setToolTip("Peak transmit power, dBm.")
        self.antenna_gain_spin = _spin(-10.0, 60.0, 1, 0.0)
        self.antenna_gain_spin.setToolTip("Antenna gain, dBi (assumed equal transmit/receive).")
        self.frequency_spin = _spin(1.0, 100000.0, 1, 0.0)
        self.frequency_spin.setToolTip("Carrier frequency, MHz.")
        self.pulse_width_spin = _spin(0.001, 1000.0, 3, 0.0)
        self.pulse_width_spin.setToolTip("Pulse width, microseconds.")
        self.pri_spin = _spin(0.01, 1000000.0, 2, 0.0)
        self.pri_spin.setToolTip("Pulse repetition interval, microseconds.")
        self.receiver_bandwidth_spin = _spin(0.001, 1000.0, 3, 0.0)
        self.receiver_bandwidth_spin.setToolTip("Receiver (matched-filter) bandwidth, MHz.")
        self.noise_figure_spin = _spin(0.0, 30.0, 1, 0.0)
        self.noise_figure_spin.setToolTip("Receiver noise figure, dB.")
        self.system_losses_spin = _spin(0.0, 30.0, 1, 0.0)
        self.system_losses_spin.setToolTip("Lumped non-free-space losses (feeder, atmospheric, etc.), dB.")

        self._rf_spins = (
            self.transmit_power_spin, self.antenna_gain_spin, self.frequency_spin, self.pulse_width_spin,
            self.pri_spin, self.receiver_bandwidth_spin, self.noise_figure_spin, self.system_losses_spin,
        )
        for spin in self._rf_spins:
            spin.setEnabled(False)

        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Detection range (km):", self.range_spin)
        form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
        form.addRow("Radar type:", self.radar_preset_combo)
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
        if self._facing_sector_offered:
            form.addRow("Facing (deg):", self.facing_spin)
            form.addRow("Sector width (deg):", self.sector_width_spin)
        form.addRow(self.enable_rf_checkbox)
        form.addRow("Transmit power (dBm):", self.transmit_power_spin)
        form.addRow("Antenna gain (dBi):", self.antenna_gain_spin)
        form.addRow("Frequency (MHz):", self.frequency_spin)
        form.addRow("Pulse width (us):", self.pulse_width_spin)
        form.addRow("PRI (us):", self.pri_spin)
        form.addRow("Receiver bandwidth (MHz):", self.receiver_bandwidth_spin)
        form.addRow("Noise figure (dB):", self.noise_figure_spin)
        form.addRow("System losses (dB):", self.system_losses_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

        # Platform Profile defaults for this kind (see fgcore/platform_
        # models/platform_profiles.py) - pre-selected here, after every RF
        # spin exists, because changing radar_preset_combo fires
        # _on_radar_preset_changed, which fills those spins. The user can
        # still change either combo before clicking OK.
        _select_data(self.radar_preset_combo, default_radar_preset_id)
        _select_data(self.eoir_sensor_combo, default_eoir_preset_id)
        self._apply_rf_preset_defaults(self._fallback_or_selected_preset())

    def _fallback_or_selected_preset(self):
        selected_name = self.radar_preset_combo.currentData()
        name = selected_name if selected_name is not None else _FALLBACK_RF_PRESET_NAME
        return RADAR_PRESETS[name]

    def _apply_rf_preset_defaults(self, preset) -> None:
        self.transmit_power_spin.setValue(preset.transmit_power_dbm)
        self.antenna_gain_spin.setValue(preset.antenna_gain_dbi)
        self.frequency_spin.setValue(preset.frequency_mhz)
        self.pulse_width_spin.setValue(preset.pulse_width_us)
        self.pri_spin.setValue(preset.pri_us)
        self.receiver_bandwidth_spin.setValue(preset.receiver_bandwidth_mhz)
        self.noise_figure_spin.setValue(preset.noise_figure_db)
        self.system_losses_spin.setValue(preset.system_losses_db)

    def _on_radar_preset_changed(self, _index: int) -> None:
        # Re-fills the RF spins from whichever preset is now selected (or
        # the fallback, if "None"), so picking a Radar type and THEN
        # checking "Enable real-RF parameters" gets that preset's own
        # numbers, not stale values from a previous selection.
        self._apply_rf_preset_defaults(self._fallback_or_selected_preset())

    def _on_rf_enabled_toggled(self, checked: bool) -> None:
        for spin in self._rf_spins:
            spin.setEnabled(checked)

    def name(self) -> str:
        return self.name_edit.text().strip()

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
        """Bundles all 8 real-RF fields into one dict, or None if
        "Enable real-RF parameters" is unchecked - the all-or-nothing
        convention docs/superpowers/specs/2026-11-11-dbm-radar-link-
        budget-design.md section 5.2 requires. Task 4 reads this one
        method, not the 8 individual spin values."""
        if not self.enable_rf_checkbox.isChecked():
            return None
        return {
            "transmit_power_dbm": self.transmit_power_spin.value(),
            "antenna_gain_dbi": self.antenna_gain_spin.value(),
            "frequency_mhz": self.frequency_spin.value(),
            "pulse_width_us": self.pulse_width_spin.value(),
            "pri_us": self.pri_spin.value(),
            "receiver_bandwidth_mhz": self.receiver_bandwidth_spin.value(),
            "noise_figure_db": self.noise_figure_spin.value(),
            "system_losses_db": self.system_losses_spin.value(),
        }
