"""WaypointTargetDialog - asks for the altitude/speed the SUT should fly
to reach a newly added waypoint (map right-click "Add Waypoint Here").

Pre-filled with the aircraft's own current altitude/speed (falling back
to the same generic defaults the Patterns panel uses if no telemetry has
arrived yet), so accepting it unchanged preserves the previous heading-
only Fly-To behavior - only overriding a field actually commands a real
climb/descent/speed change via Altitude Hold/Speed Hold
(MainWindow._set_active_target).
"""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QVBoxLayout

DEFAULT_WAYPOINT_ALTITUDE_FT = 3000.0
DEFAULT_WAYPOINT_SPEED_KT = 80.0


def _spin(minimum: float, maximum: float, decimals: int, value: float) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    return s


class WaypointTargetDialog(QDialog):
    def __init__(
        self,
        waypoint_name: str,
        current_altitude_ft: float | None,
        current_speed_kt: float | None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f'Add Waypoint "{waypoint_name}"')
        self.altitude_spin = _spin(
            0.0, 60000.0, 0, current_altitude_ft if current_altitude_ft is not None else DEFAULT_WAYPOINT_ALTITUDE_FT
        )
        self.speed_spin = _spin(
            0.0, 2000.0, 0, current_speed_kt if current_speed_kt is not None else DEFAULT_WAYPOINT_SPEED_KT
        )

        form = QFormLayout()
        form.addRow("Altitude to fly (ft):", self.altitude_spin)
        form.addRow("Speed to fly (kt):", self.speed_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def altitude_ft(self) -> float:
        return self.altitude_spin.value()

    def speed_kt(self) -> float:
        return self.speed_spin.value()
