"""StopTimeBar - the non-blocking "Scenario period ended" bar shown above
the map and FlightGear tiles when the live scenario clock reaches the
scenario's stop time (docs/superpowers/specs/2026-12-06-stk-style-
workspace-design.md, section 5). MainWindow has already paused FlightGear
when it appears. Extend by 1 hour moves the stop time and resumes; Keep
flying turns the stop time off until the scenario is reset or reopened,
and resumes."""

from datetime import datetime

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from fgcore.gui.icons import icon
from fgcore.mapping.scenario_info import format_utc


class StopTimeBar(QFrame):
    extend_requested = Signal()
    keep_flying_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("stopTimeBar")
        self._label = QLabel()
        self._extend_button = QPushButton("Extend by 1 hour")
        self._extend_button.setObjectName("primaryButton")
        self._extend_button.clicked.connect(self._on_extend)
        self._keep_flying_button = QPushButton("Keep flying (no stop time)")
        self._keep_flying_button.clicked.connect(self._on_keep_flying)
        warning = QLabel()
        warning.setPixmap(icon("warning").pixmap(20, 20))
        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(8)
        layout.addWidget(warning)
        layout.addWidget(self._label, stretch=1)
        layout.addWidget(self._extend_button)
        layout.addWidget(self._keep_flying_button)
        self.hide()

    def show_ended(self, stop_utc: datetime) -> None:
        self._label.setText(f"Scenario period ended at {format_utc(stop_utc)}. FlightGear is paused.")
        self.show()

    def _on_extend(self) -> None:
        self.hide()
        self.extend_requested.emit()

    def _on_keep_flying(self) -> None:
        self.hide()
        self.keep_flying_requested.emit()
