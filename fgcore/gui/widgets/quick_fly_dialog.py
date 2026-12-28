"""QuickFlyDialog - the small box Quick Fly (Live Mode) opens on the Welcome
window: where the SUT starts, in the air (latitude, longitude, altitude,
speed, heading). It is pre-filled with the values Quick Fly used last time
(AppSettingsStore.get_quick_fly_start), or over the default airport at the
New Scenario form's in-air defaults the first time. OK hands back a
StartPosition (start_position()); the caller saves it for next time
(start_dict())."""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QVBoxLayout

from fgcore.gui.unit_widgets import UnitSpin
from fgcore.gui.widgets.scenario_forms import DEFAULT_AIRBORNE_ALTITUDE_FT, DEFAULT_AIRBORNE_SPEED_KT
from fgcore.mapping.scenario_info import StartPosition


def _degrees_spin(minimum: float, maximum: float, decimals: int, suffix: str) -> QDoubleSpinBox:
    """A plain degrees number box (latitude, longitude, heading)."""
    spin = QDoubleSpinBox()
    spin.setRange(minimum, maximum)
    spin.setDecimals(decimals)
    spin.setSuffix(suffix)
    return spin


class QuickFlyDialog(QDialog):
    def __init__(self, saved: dict | None, default_lat: float, default_lon: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Quick Fly - start point")
        start = saved or {"lat": default_lat, "lon": default_lon, "altitude_ft": DEFAULT_AIRBORNE_ALTITUDE_FT,
                          "speed_kt": DEFAULT_AIRBORNE_SPEED_KT, "heading_deg": 0.0}
        self.lat_spin = _degrees_spin(-90.0, 90.0, 5, " °")
        self.lon_spin = _degrees_spin(-180.0, 180.0, 5, " °")
        self.heading_spin = _degrees_spin(0.0, 359.9, 1, " °")
        # Altitude and speed are shown in the scenario units (UnitSpin), stored in ft and kt.
        self.altitude_spin = UnitSpin("altitude", "ft", 0.0, 60000.0)
        self.speed_spin = UnitSpin("speed", "kt", 0.0, 2000.0)
        self.lat_spin.setValue(start["lat"])
        self.lon_spin.setValue(start["lon"])
        self.heading_spin.setValue(start["heading_deg"])
        self.altitude_spin.set_value_stored(start["altitude_ft"])
        self.speed_spin.set_value_stored(start["speed_kt"])

        form = QFormLayout()
        form.addRow("Latitude:", self.lat_spin)
        form.addRow("Longitude:", self.lon_spin)
        form.addRow("Altitude:", self.altitude_spin)
        form.addRow("Speed:", self.speed_spin)
        form.addRow("Heading:", self.heading_spin)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Fly")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def start_dict(self) -> dict:
        """The entered start point, as AppSettingsStore.set_quick_fly_start saves it."""
        return {"lat": self.lat_spin.value(), "lon": self.lon_spin.value(),
                "altitude_ft": self.altitude_spin.value_stored(), "speed_kt": self.speed_spin.value_stored(),
                "heading_deg": self.heading_spin.value()}

    def start_position(self) -> StartPosition:
        """The entered start point as an in-air StartPosition."""
        d = self.start_dict()
        return StartPosition(mode="airborne", lat=d["lat"], lon=d["lon"], altitude_ft=d["altitude_ft"],
                             speed_kt=d["speed_kt"], heading_deg=d["heading_deg"])
