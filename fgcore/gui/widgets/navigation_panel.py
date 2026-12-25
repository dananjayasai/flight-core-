from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFormLayout, QGroupBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from fgcore.units import fmt


class NavigationPanel(QGroupBox):
    """Shows live progress toward whatever the aircraft is currently
    supposed to be flying to - set via the map's "Fly To" button or a
    Route Manager destination - so it's obvious at a glance whether the
    autopilot is actually taking the aircraft where it was told to, not
    just that some mode is nominally engaged.
    """

    clear_target_clicked = Signal()

    def __init__(self, parent=None):
        # No title here - the dock's title bar already shows "Navigation"; a
        # QGroupBox title would just duplicate it.
        super().__init__(parent)

        self._target_label = QLabel("None set")
        self._target_label.setObjectName("telemetryValue")
        self._bearing_label = QLabel("--")
        self._bearing_label.setObjectName("telemetryValue")
        self._distance_label = QLabel("--")
        self._distance_label.setObjectName("telemetryValue")
        self._eta_label = QLabel("--")
        self._eta_label.setObjectName("telemetryValue")
        self._on_course_label = QLabel("--")
        self._on_course_label.setObjectName("telemetryValue")

        self._clear_button = QPushButton("Clear Target")
        self._clear_button.setToolTip("Stop tracking progress toward the current target.")
        self._clear_button.clicked.connect(self.clear_target_clicked)

        form = QFormLayout()
        form.addRow("Target:", self._target_label)
        form.addRow("Bearing to Target:", self._bearing_label)
        form.addRow("Distance Remaining:", self._distance_label)
        form.addRow("ETA:", self._eta_label)
        form.addRow("Heading Error:", self._on_course_label)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        button_row.addWidget(self._clear_button)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(button_row)

    def set_target(self, name: str) -> None:
        self._target_label.setText(name)

    def update_live(self, bearing_deg: float, distance_km: float, eta_min: float | None, heading_error_deg: float) -> None:
        self._bearing_label.setText(f"{bearing_deg:.0f} deg")
        self._distance_label.setText(fmt(distance_km, "distance", "km", places=1))  # the scenario's distance unit
        self._eta_label.setText("--" if eta_min is None else f"{eta_min:.1f} min")
        self._on_course_label.setText(f"{heading_error_deg:+.0f} deg")

    def clear(self) -> None:
        self._target_label.setText("None set")
        self._bearing_label.setText("--")
        self._distance_label.setText("--")
        self._eta_label.setText("--")
        self._on_course_label.setText("--")
