"""WaypointTargetDialog - asks for the altitude/speed the SUT should fly
to reach a newly added waypoint (map right-click "Add Waypoint Here").

Pre-filled with the aircraft's own current altitude/speed (falling back
to the same generic defaults the Patterns panel uses if no telemetry has
arrived yet), so accepting it unchanged preserves the previous heading-
only Fly-To behavior - only overriding a field actually commands a real
climb/descent/speed change via Altitude Hold/Speed Hold
(MainWindow._set_active_target).
"""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QVBoxLayout

from fgcore.gui.unit_widgets import UnitSpin, unit_label

DEFAULT_WAYPOINT_ALTITUDE_FT = 3000.0
DEFAULT_WAYPOINT_SPEED_KT = 80.0


def _spin(quantity: str, stored_in: str, maximum: float, value: float) -> UnitSpin:
    """A box shown in the scenario's units, holding value (in stored_in)."""
    s = UnitSpin(quantity, stored_in, 0.0, maximum)
    s.set_value_stored(value)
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
            "altitude", "ft", 60000.0,
            current_altitude_ft if current_altitude_ft is not None else DEFAULT_WAYPOINT_ALTITUDE_FT,
        )
        self.speed_spin = _spin(
            "speed", "kt", 2000.0, current_speed_kt if current_speed_kt is not None else DEFAULT_WAYPOINT_SPEED_KT
        )

        form = QFormLayout()
        form.addRow(unit_label("Altitude to fly", "altitude"), self.altitude_spin)
        form.addRow(unit_label("Speed to fly", "speed"), self.speed_spin)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def altitude_ft(self) -> float:
        return self.altitude_spin.value_stored()

    def speed_kt(self) -> float:
        return self.speed_spin.value_stored()
