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

    def update_sample(self, sample: TelemetrySample) -> None:
        for field, _title, fmt in _ROWS:
            value = getattr(sample, field)
            text = "level" if field == "turn_radius_ft" and value is None else fmt.format(value)
            self._labels[field].setText(text)

    def clear(self) -> None:
        for label in self._labels.values():
            label.setText("--")
