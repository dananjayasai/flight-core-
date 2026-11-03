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
emitter facing/sector feature - needed to decide whether to show the new
Facing/Sector Width fields at all (Static/Marine/Ship only; Airborne uses
its own tracked heading instead and never gets these two fields).
"""

from PySide6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLineEdit, QVBoxLayout

from fgcore.los.eoir_presets import EOIR_SENSOR_PRESETS
from fgcore.los.radar_presets import RADAR_PRESETS
from fgcore.mapping.models import MarkerKind

DEFAULT_EMITTER_RANGE_KM = 50.0
DEFAULT_EMITTER_MAST_HEIGHT_M = 10.0


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


class AddEmitterDialog(QDialog):
    def __init__(self, kind: MarkerKind, parent=None):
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

        form = QFormLayout()
        form.addRow("Name:", self.name_edit)
        form.addRow("Detection range (km):", self.range_spin)
        form.addRow("Mast/antenna height (m AGL):", self.mast_height_spin)
        form.addRow("Radar type:", self.radar_preset_combo)
        form.addRow("EOIR sensor:", self.eoir_sensor_combo)
        if self._facing_sector_offered:
            form.addRow("Facing (deg):", self.facing_spin)
            form.addRow("Sector width (deg):", self.sector_width_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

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
