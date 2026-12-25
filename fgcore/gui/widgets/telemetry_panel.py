from PySide6.QtWidgets import QGridLayout, QGroupBox, QLabel

from fgcore.models.telemetry import TelemetrySample
from fgcore.units import fmt, fmt_position

# (field, title, formatter) per reading. Position, altitudes, speeds, the
# vertical speed and the turn radius are written in the scenario's units
# (group D); the readings refresh with every sample, so a units switch shows
# on the next one.
_ROWS = (
    ("latitude_deg", "Position", lambda s: fmt_position(s.latitude_deg, s.longitude_deg)),
    ("altitude_ft", "Altitude (MSL)", lambda s: fmt(s.altitude_ft, "altitude", "ft")),
    ("altitude_agl_ft", "Altitude (AGL)", lambda s: fmt(s.altitude_agl_ft, "altitude", "ft")),
    ("airspeed_kt", "Airspeed", lambda s: fmt(s.airspeed_kt, "speed", "kt", places=1)),
    ("groundspeed_kt", "Groundspeed", lambda s: fmt(s.groundspeed_kt, "speed", "kt", places=1)),
    ("vertical_speed_fps", "Vertical Speed", lambda s: fmt(s.vertical_speed_fps * 60.0, "climb", "ft/min")),
    ("heading_deg", "Heading", lambda s: f"{s.heading_deg:.1f} deg"),
    ("pitch_deg", "Pitch", lambda s: f"{s.pitch_deg:.1f} deg"),
    ("roll_deg", "Roll", lambda s: f"{s.roll_deg:.1f} deg"),
    ("turn_radius_ft", "Turn Radius",
     lambda s: "level" if s.turn_radius_ft is None else fmt(s.turn_radius_ft, "short", "ft", places=0)),
    ("throttle", "Throttle", lambda s: f"{s.throttle:.0%}"),
    ("rpm", "RPM", lambda s: f"{s.rpm:.0f}"),
    ("fuel_lbs", "Fuel", lambda s: f"{s.fuel_lbs:.1f} lbs"),
    ("on_ground", "On Ground", lambda s: f"{s.on_ground}"),
)


class TelemetryPanel(QGroupBox):
    def __init__(self, parent=None):
        # No title here - the dock's title bar already shows "Telemetry"; a
        # QGroupBox title would just duplicate it.
        super().__init__(parent)
        # Two side-by-side label/value columns instead of one long column,
        # which halves this panel's height so the Telemetry dock shows
        # every reading without a scrollbar.
        grid = QGridLayout(self)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(4)
        rows_per_column = (len(_ROWS) + 1) // 2
        self._labels: dict[str, QLabel] = {}
        for i, (field, title, _fmt) in enumerate(_ROWS):
            row = i % rows_per_column
            col_pair = i // rows_per_column
            label = QLabel("--")
            label.setObjectName("telemetryValue")
            self._labels[field] = label
            title_label = QLabel(f"{title}:")
            title_label.setObjectName("telemetryTitle")
            grid.addWidget(title_label, row, col_pair * 2)
            grid.addWidget(label, row, col_pair * 2 + 1)

        # Packet Interval is the measured time between consecutive UDP
        # telemetry packets actually arriving, not an assumed rate. Data
        # Age is how long ago the last one arrived, refreshed independently
        # on a 1Hz timer so it keeps climbing and shows a stalled feed
        # instead of always reading ~0 (see
        # MainWindow._refresh_sut_latency_display's own docstring). Last AP
        # Command RTT is the telnet round-trip time of the most recent
        # autopilot command sent for the main aircraft (heading bug,
        # speed/altitude hold, the periodic state poll, etc.) - the
        # separate, per-emitter equivalent lives in the Emitters panel's own
        # table instead, since there's no single "the" emitter to show
        # here.
        self._latency_label = QLabel("Packet Interval: -- | Data Age: -- | Last AP Command: --")
        self._latency_label.setObjectName("telemetryTitle")
        grid.addWidget(self._latency_label, rows_per_column, 0, 1, 4)

    def update_sample(self, sample: TelemetrySample) -> None:
        for field, _title, formatter in _ROWS:
            self._labels[field].setText(formatter(sample))

    def update_latency(
        self, packet_interval_ms: float | None, data_age_ms: float | None, ap_command_rtt_ms: float | None
    ) -> None:
        interval_text = f"{packet_interval_ms:.0f} ms" if packet_interval_ms is not None else "--"
        age_text = f"{data_age_ms:.0f} ms" if data_age_ms is not None else "--"
        rtt_text = f"{ap_command_rtt_ms:.0f} ms" if ap_command_rtt_ms is not None else "--"
        self._latency_label.setText(
            f"Packet Interval: {interval_text} | Data Age: {age_text} | Last AP Command: {rtt_text}"
        )

    def clear(self) -> None:
        for label in self._labels.values():
            label.setText("--")
        self.update_latency(None, None, None)
