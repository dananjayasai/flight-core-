"""SimulationStartDialog - the map's "Move SUT Here..." right-click
action (see MapView.move_sut_requested): asks for the SUT's
starting altitude/heading/speed at the clicked point, then MainWindow
teleports it there via the same AutopilotController.reposition_aircraft
primitive the existing "Fly Pattern Here > Main Aircraft (SUT)" teleport
checkbox already uses - no pattern attached here, just "start the
scenario from this point in the air" on its own, so adding emitters
afterward (or flying manually) doesn't need a takeoff first.

Same "ask right when it's needed, construction split from .exec()"
pattern as AddEmitterDialog/MapPatternParamsDialog elsewhere in this
package, for offscreen testability.
"""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QVBoxLayout

from fgcore.gui.unit_widgets import UnitSpin, unit_label

DEFAULT_START_ALTITUDE_FT = 5000.0
DEFAULT_START_HEADING_DEG = 0.0
DEFAULT_START_SPEED_KT = 150.0


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


class SimulationStartDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Move SUT Here")

        # Altitude and speed are shown in the scenario's units (kept in ft, kt).
        self.altitude_spin = UnitSpin("altitude", "ft", 0.0, 60000.0)
        self.altitude_spin.set_value_stored(DEFAULT_START_ALTITUDE_FT)
        self.heading_spin = _spin(0.0, 359.9, 1, DEFAULT_START_HEADING_DEG)
        self.speed_spin = UnitSpin("speed", "kt", 0.0, 2000.0)
        self.speed_spin.set_value_stored(DEFAULT_START_SPEED_KT)

        form = QFormLayout()
        form.addRow(unit_label("Altitude", "altitude"), self.altitude_spin)
        form.addRow("Heading (deg):", self.heading_spin)
        form.addRow(unit_label("Speed", "speed"), self.speed_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def altitude_ft(self) -> float:
        return self.altitude_spin.value_stored()

    def heading_deg(self) -> float:
        return self.heading_spin.value()

    def speed_kt(self) -> float:
        return self.speed_spin.value_stored()
