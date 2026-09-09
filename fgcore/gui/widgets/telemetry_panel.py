from PySide6.QtWidgets import QGridLayout, QGroupBox, QLabel

from fgcore.models.telemetry import TelemetrySample

_ROWS = (
    ("latitude_deg", "Latitude", "{:.6f} deg"),
    ("longitude_deg", "Longitude", "{:.6f} deg"),
    ("altitude_ft", "Altitude (MSL)", "{:.0f} ft"),
    ("altitude_agl_ft", "Altitude (AGL)", "{:.0f} ft"),
    ("airspeed_kt", "Airspeed", "{:.1f} kt"),
    ("groundspeed_kt", "Groundspeed", "{:.1f} kt"),
    ("vertical_speed_fps", "Vertical Speed", "{:.1f} fps"),
    ("heading_deg", "Heading", "{:.1f} deg"),
    ("pitch_deg", "Pitch", "{:.1f} deg"),
    ("roll_deg", "Roll", "{:.1f} deg"),
    ("turn_radius_ft", "Turn Radius", "{:,.0f} ft"),
    ("throttle", "Throttle", "{:.0%}"),
    ("rpm", "RPM", "{:.0f}"),
    ("fuel_lbs", "Fuel", "{:.1f} lbs"),
    ("on_ground", "On Ground", "{}"),
)


class TelemetryPanel(QGroupBox):
    def __init__(self, parent=None):
        # No title here - the enclosing CollapsibleSection header already
        # shows "Telemetry"; a QGroupBox title would just duplicate it.
        super().__init__(parent)
        # Two side-by-side label/value columns instead of one long column -
        # this is the single biggest thing making the Flight tab's side
        # panel (Telemetry + Autopilot) need a scrollbar to reach the
        # bottom of Autopilot; halving this panel's height was the fix that
        # actually mattered, more than any spacing tweak.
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

        # Session 55, user ask: "i want to know the delay in ms of data
        # shown live... how long it takes to send and receive packet and
        # elapsed final". Packet Interval is the real time between
        # consecutive UDP telemetry packets actually arriving (not an
        # assumed rate); Data Age is how long ago the last one arrived,
        # refreshed independently on a 1Hz timer so it keeps climbing and
        # actually shows a stalled feed instead of always reading ~0 (see
        # MainWindow._refresh_sut_latency_display's own docstring). Last
        # AP Command RTT is the real telnet round-trip time of the most
        # recent autopilot command sent for the main aircraft (heading
        # bug, speed/altitude hold, the periodic state poll, etc.) - the
        # separate, per-emitter equivalent lives in the Emitters tab's own
        # table instead, since there's no single "the" emitter to show
        # here.
        self._latency_label = QLabel("Packet Interval: -- | Data Age: -- | Last AP Command: --")
        self._latency_label.setObjectName("telemetryTitle")
        grid.addWidget(self._latency_label, rows_per_column, 0, 1, 4)

    def update_sample(self, sample: TelemetrySample) -> None:
        for field, _title, fmt in _ROWS:
            value = getattr(sample, field)
            text = "level" if field == "turn_radius_ft" and value is None else fmt.format(value)
            self._labels[field].setText(text)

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
