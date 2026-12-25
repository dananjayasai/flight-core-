"""Fuel & Weather - the Environment page of Scenario Properties.

Fuel: a plain on/off toggle (/sim/freeze/fuel, one of FlightGear's own
built-in freeze categories - the real "unlimited fuel" cheat) plus a
one-click "Refuel All Tanks" button.

Weather: a "Manual Weather Control" toggle (manual weather must be on
for anything below to stick - see AutopilotController.set_manual_weather's
docstring for why; every Apply and preset turns it on by itself), then simple, curated controls for wind/visibility/
clouds/temperature-pressure/turbulence - the individual FlightGear
environment/* properties, not a raw METAR string, so nothing here needs
aviation weather-code knowledge to use. Two one-click presets ("Clear
Skies"/"Stormy Weather") cover the common cases without touching every
field by hand.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from fgcore.gui.unit_widgets import UnitSpin

_COVERAGE_OPTIONS = ("clear", "few", "scattered", "broken", "overcast")
_CLOUD_LAYER_LABELS = ("Layer 1 (low)", "Layer 2 (mid)", "Layer 3 (high)")


def _spin(minimum: float, maximum: float, decimals: int, value: float, suffix: str = "") -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimum, maximum)
    s.setDecimals(decimals)
    s.setValue(value)
    if suffix:
        s.setSuffix(suffix)
    return s


def _unit_spin(quantity: str, stored_in: str, minimum: float, maximum: float, value: float) -> UnitSpin:
    """A box shown in the scenario's units (whole numbers), holding value in stored_in."""
    s = UnitSpin(quantity, stored_in, minimum, maximum, decimals=0)
    s.set_value_stored(value)
    return s


class _CloudLayerRow(QHBoxLayout):
    """One row of the Clouds card - coverage + base altitude + thickness
    for a single layer. Not a QWidget itself (just a layout) since it only
    ever lives inside the Clouds QGroupBox's own QVBoxLayout, same
    lightweight approach as the rest of this file's simple rows."""

    def __init__(self, label: str, default_elevation_ft: float):
        super().__init__()
        self.coverage_combo = QComboBox()
        self.coverage_combo.addItems(_COVERAGE_OPTIONS)
        # Base and thickness are shown in the scenario's altitude unit (kept in ft).
        self.elevation_spin = _unit_spin("altitude", "ft", 0.0, 45000.0, default_elevation_ft)
        self.thickness_spin = _unit_spin("altitude", "ft", 0.0, 20000.0, 1000.0)

        self.addWidget(QLabel(label))
        self.addWidget(self.coverage_combo, stretch=1)
        self.addWidget(QLabel("Base:"))
        self.addWidget(self.elevation_spin)
        self.addWidget(QLabel("Thickness:"))
        self.addWidget(self.thickness_spin)

    def value(self) -> tuple[str, float, float]:
        return self.coverage_combo.currentText(), self.elevation_spin.value_stored(), self.thickness_spin.value_stored()

    def set_value(self, coverage: str, elevation_ft: float, thickness_ft: float) -> None:
        index = self.coverage_combo.findText(coverage)
        if index >= 0:
            self.coverage_combo.setCurrentIndex(index)
        self.elevation_spin.set_value_stored(elevation_ft)
        self.thickness_spin.set_value_stored(thickness_ft)


class EnvironmentPanel(QWidget):
    unlimited_fuel_toggled = Signal(bool)
    refuel_requested = Signal()
    manual_weather_toggled = Signal(bool)
    wind_apply_requested = Signal(float, float)  # speed_kt, from_heading_deg
    visibility_apply_requested = Signal(float)  # visibility_m
    atmosphere_apply_requested = Signal(float, float)  # temperature_degc, pressure_inhg
    turbulence_apply_requested = Signal(float)  # magnitude_norm (0-1)
    clouds_apply_requested = Signal(list)  # list[(coverage, elevation_ft, thickness_ft)]
    clear_clouds_requested = Signal()
    time_of_day_requested = Signal(str)  # "morning" / "noon" / "evening" / "night"

    def __init__(self, parent=None):
        super().__init__(parent)

        # -- Fuel -------------------------------------------------------------
        self._unlimited_fuel_check = QCheckBox("Unlimited Fuel")
        self._unlimited_fuel_check.setToolTip(
            "Freezes fuel consumption (/sim/freeze/fuel) - the tanks stop draining, everything else keeps flying normally."
        )
        self._unlimited_fuel_check.toggled.connect(self.unlimited_fuel_toggled)
        refuel_btn = QPushButton("Refuel All Tanks")
        refuel_btn.setToolTip("Tops off every fuel tank the aircraft has to its own full capacity.")
        refuel_btn.clicked.connect(self.refuel_requested)

        fuel_row = QHBoxLayout()
        fuel_row.addWidget(self._unlimited_fuel_check)
        fuel_row.addWidget(refuel_btn)
        fuel_row.addStretch(1)
        fuel_group = QGroupBox("Fuel")
        fuel_layout = QVBoxLayout(fuel_group)
        fuel_layout.addLayout(fuel_row)

        # -- Manual weather control toggle + presets ---------------------------
        self._manual_weather_check = QCheckBox("Manual Weather Control")
        self._manual_weather_check.setToolTip(
            "Stops FlightGear's own live/METAR weather from overwriting what you set below. Any Apply "
            "or preset turns it on by itself. Turn it off to hand control back to FlightGear's normal weather."
        )
        self._manual_weather_check.toggled.connect(self.manual_weather_toggled)
        # Every weather Apply makes FlightGear switch to manual weather on
        # its own (AutopilotController's weather setters do it in the same
        # command), so the box is only ticked here to match, with its
        # toggled signal blocked so no second manual-weather command is sent.
        for apply_signal in (self.wind_apply_requested, self.visibility_apply_requested,
                             self.atmosphere_apply_requested, self.turbulence_apply_requested,
                             self.clouds_apply_requested, self.clear_clouds_requested):
            apply_signal.connect(lambda *_: self.set_manual_weather_checked(True))

        clear_preset_btn = QPushButton("Clear Skies")
        clear_preset_btn.setToolTip("One click: calm wind, no clouds, unlimited visibility.")
        clear_preset_btn.clicked.connect(self._on_clear_preset)
        stormy_preset_btn = QPushButton("Stormy Weather")
        stormy_preset_btn.setToolTip("One click: strong gusty wind, low overcast, poor visibility, heavy turbulence.")
        stormy_preset_btn.clicked.connect(self._on_stormy_preset)

        weather_toggle_row = QHBoxLayout()
        weather_toggle_row.addWidget(self._manual_weather_check)
        weather_toggle_row.addStretch(1)
        weather_toggle_row.addWidget(clear_preset_btn)
        weather_toggle_row.addWidget(stormy_preset_btn)

        # -- Time of day: one-click presets, same spirit as Clear
        # Skies/Stormy Weather above. Best-effort (see
        # fgcore.autopilot.controller.time_of_day_target_utc's docstring) -
        # MainWindow moves FlightGear's clock to the chosen local time of
        # day at the aircraft's current longitude, keeping the scenario's
        # date, so it doesn't need Manual Weather Control on and isn't
        # affected by it.
        time_of_day_group = QGroupBox("Time of Day")
        time_of_day_layout = QHBoxLayout(time_of_day_group)
        for label, key in (("Morning", "morning"), ("Noon", "noon"), ("Evening", "evening"), ("Night", "night")):
            btn = QPushButton(label)
            btn.setToolTip(
                f"Sets the sim's GMT clock so it's roughly {label.lower()} at the aircraft's current "
                "longitude (falls back to Greenwich if no position is known yet)."
            )
            btn.clicked.connect(lambda _checked=False, k=key: self.time_of_day_requested.emit(k))
            time_of_day_layout.addWidget(btn)

        # -- Wind --------------------------------------------------------------
        self.wind_speed_spin = _unit_spin("speed", "kt", 0.0, 150.0, 8.0)  # scenario speed unit, kept in kt
        self.wind_dir_spin = _spin(0.0, 359.0, 0, 270.0, " deg")
        wind_apply_btn = QPushButton("Apply Wind")
        wind_apply_btn.setObjectName("primaryButton")
        wind_apply_btn.clicked.connect(
            lambda: self.wind_apply_requested.emit(self.wind_speed_spin.value_stored(), self.wind_dir_spin.value())
        )
        wind_form = QFormLayout()
        wind_form.addRow("Speed:", self.wind_speed_spin)
        wind_form.addRow("From heading:", self.wind_dir_spin)
        wind_group = QGroupBox("Wind")
        wind_layout = QVBoxLayout(wind_group)
        wind_layout.addLayout(wind_form)
        wind_layout.addWidget(wind_apply_btn)

        # -- Visibility ----------------------------------------------------------
        self.visibility_spin = _unit_spin("short", "m", 50.0, 80000.0, 16000.0)  # m or ft, kept in m
        visibility_apply_btn = QPushButton("Apply Visibility")
        visibility_apply_btn.setObjectName("primaryButton")
        visibility_apply_btn.clicked.connect(lambda: self.visibility_apply_requested.emit(self.visibility_spin.value_stored()))
        visibility_form = QFormLayout()
        visibility_form.addRow("Visibility:", self.visibility_spin)
        visibility_group = QGroupBox("Visibility")
        visibility_layout = QVBoxLayout(visibility_group)
        visibility_layout.addLayout(visibility_form)
        visibility_layout.addWidget(visibility_apply_btn)

        # -- Temperature / pressure ------------------------------------------------
        self.temperature_spin = _spin(-60.0, 55.0, 1, 15.0, " degC")
        self.pressure_spin = _spin(27.0, 31.5, 2, 29.92, " inHg")
        atmosphere_apply_btn = QPushButton("Apply Temperature/Pressure")
        atmosphere_apply_btn.setObjectName("primaryButton")
        atmosphere_apply_btn.clicked.connect(
            lambda: self.atmosphere_apply_requested.emit(self.temperature_spin.value(), self.pressure_spin.value())
        )
        atmosphere_form = QFormLayout()
        atmosphere_form.addRow("Sea-level temperature:", self.temperature_spin)
        atmosphere_form.addRow("Sea-level pressure (QNH):", self.pressure_spin)
        atmosphere_group = QGroupBox("Temperature / Pressure")
        atmosphere_layout = QVBoxLayout(atmosphere_group)
        atmosphere_layout.addLayout(atmosphere_form)
        atmosphere_layout.addWidget(atmosphere_apply_btn)

        # -- Turbulence -----------------------------------------------------------
        self.turbulence_spin = _spin(0.0, 1.0, 2, 0.0)
        self.turbulence_spin.setToolTip("0 = perfectly smooth air, 1 = severe turbulence.")
        turbulence_apply_btn = QPushButton("Apply Turbulence")
        turbulence_apply_btn.setObjectName("primaryButton")
        turbulence_apply_btn.clicked.connect(lambda: self.turbulence_apply_requested.emit(self.turbulence_spin.value()))
        turbulence_form = QFormLayout()
        turbulence_form.addRow("Magnitude (0-1):", self.turbulence_spin)
        turbulence_group = QGroupBox("Turbulence")
        turbulence_layout = QVBoxLayout(turbulence_group)
        turbulence_layout.addLayout(turbulence_form)
        turbulence_layout.addWidget(turbulence_apply_btn)

        # -- Clouds -----------------------------------------------------------------
        default_elevations = (2500.0, 8000.0, 18000.0)
        self._cloud_rows = [
            _CloudLayerRow(label, elevation)
            for label, elevation in zip(_CLOUD_LAYER_LABELS, default_elevations)
        ]
        for row in self._cloud_rows:
            row.coverage_combo.setCurrentIndex(0)  # clear by default

        clouds_apply_btn = QPushButton("Apply Clouds")
        clouds_apply_btn.setObjectName("primaryButton")
        clouds_apply_btn.clicked.connect(self._on_apply_clouds)
        clear_clouds_btn = QPushButton("Clear All Clouds")
        clear_clouds_btn.clicked.connect(self._on_clear_clouds)
        clouds_buttons_row = QHBoxLayout()
        clouds_buttons_row.addWidget(clouds_apply_btn)
        clouds_buttons_row.addWidget(clear_clouds_btn)

        clouds_group = QGroupBox("Clouds")
        clouds_layout = QVBoxLayout(clouds_group)
        for row in self._cloud_rows:
            clouds_layout.addLayout(row)
        clouds_layout.addLayout(clouds_buttons_row)

        hint = QLabel(
            "Apply whatever you want changed - Manual Weather Control turns on by itself. Each section "
            "applies independently, so you can adjust just the wind without touching clouds, for example."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hoverReadout")

        layout = QVBoxLayout(self)
        layout.addWidget(fuel_group)
        layout.addLayout(weather_toggle_row)
        layout.addWidget(time_of_day_group)
        layout.addWidget(hint)
        layout.addWidget(wind_group)
        layout.addWidget(visibility_group)
        layout.addWidget(atmosphere_group)
        layout.addWidget(turbulence_group)
        layout.addWidget(clouds_group)
        layout.addStretch(1)

    # -- state setters (persistence/external sync) -------------------------------

    def set_unlimited_fuel_checked(self, checked: bool) -> None:
        self._unlimited_fuel_check.blockSignals(True)
        self._unlimited_fuel_check.setChecked(checked)
        self._unlimited_fuel_check.blockSignals(False)

    def set_manual_weather_checked(self, checked: bool) -> None:
        self._manual_weather_check.blockSignals(True)
        self._manual_weather_check.setChecked(checked)
        self._manual_weather_check.blockSignals(False)

    # -- internal handlers ---------------------------------------------------------

    def _on_apply_clouds(self) -> None:
        self.clouds_apply_requested.emit([row.value() for row in self._cloud_rows])

    def _on_clear_clouds(self) -> None:
        for row in self._cloud_rows:
            row.set_value("clear", row.elevation_spin.value_stored(), row.thickness_spin.value_stored())
        self.clear_clouds_requested.emit()

    def _on_clear_preset(self) -> None:
        self.wind_speed_spin.set_value_stored(4.0)
        self.wind_dir_spin.setValue(270.0)
        self.visibility_spin.set_value_stored(80000.0)
        self.turbulence_spin.setValue(0.0)
        for row in self._cloud_rows:
            row.set_value("clear", row.elevation_spin.value_stored(), row.thickness_spin.value_stored())
        self.wind_apply_requested.emit(self.wind_speed_spin.value_stored(), self.wind_dir_spin.value())
        self.visibility_apply_requested.emit(self.visibility_spin.value_stored())
        self.turbulence_apply_requested.emit(self.turbulence_spin.value())
        self.clear_clouds_requested.emit()

    def _on_stormy_preset(self) -> None:
        self.wind_speed_spin.set_value_stored(35.0)
        self.wind_dir_spin.setValue(270.0)
        self.visibility_spin.set_value_stored(1500.0)
        self.turbulence_spin.setValue(0.7)
        self._cloud_rows[0].set_value("overcast", 800.0, 3000.0)
        self._cloud_rows[1].set_value("broken", 6000.0, 2000.0)
        self._cloud_rows[2].set_value("clear", self._cloud_rows[2].elevation_spin.value_stored(), 1000.0)
        self.wind_apply_requested.emit(self.wind_speed_spin.value_stored(), self.wind_dir_spin.value())
        self.visibility_apply_requested.emit(self.visibility_spin.value_stored())
        self.turbulence_apply_requested.emit(self.turbulence_spin.value())
        self.clouds_apply_requested.emit([row.value() for row in self._cloud_rows])
