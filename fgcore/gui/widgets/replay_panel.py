"""Session replay setup (session 25, split from playback controls session
27) - pick a previously logged flight (fgcore/flightlog, the same
sessions/telemetry_samples the Data Logging section already writes) and
load it for playback, plus the "Drive FlightGear (ghost)" configuration
toggle and a detailed live readout. The actual moment-to-moment transport
controls (play/pause/seek/step/stop/speed) live in
fgcore/gui/widgets/replay_transport_bar.py, docked under the map on the
Flight tab instead of here - this panel is the "load & configure" side,
not reached for while actually watching a replay play out.

Read-only against the log database - this never writes a telemetry_samples
row, only fetches them (fgcore.flightlog.database.fetch_session_samples).
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class ReplayPanel(QGroupBox):
    refresh_sessions_requested = Signal()
    session_load_requested = Signal(int)  # session_id
    drive_flightgear_toggled = Signal(bool)

    def __init__(self, parent=None):
        super().__init__("Replay", parent)

        self._session_combo = QComboBox()
        self._refresh_button = QPushButton("Refresh")
        self._refresh_button.clicked.connect(self.refresh_sessions_requested)
        self._load_button = QPushButton("Load")
        self._load_button.setObjectName("primaryButton")
        self._load_button.clicked.connect(self._on_load_clicked)

        session_row = QHBoxLayout()
        session_row.addWidget(QLabel("Session:"))
        session_row.addWidget(self._session_combo, stretch=1)
        session_row.addWidget(self._refresh_button)
        session_row.addWidget(self._load_button)

        self._drive_fg_check = QCheckBox("Drive FlightGear (ghost)")
        self._drive_fg_check.setToolTip(
            "While connected, also shows the replayed flight as a moving model "
            "inside FlightGear's own 3D view - the same airborne-emitter "
            "machinery used for patterns, on a slot reserved just for replay "
            "so it never collides with a real one."
        )
        self._drive_fg_check.setChecked(True)
        self._drive_fg_check.toggled.connect(self.drive_flightgear_toggled)

        hint = QLabel(
            "Load a session here, then use the transport bar under the map "
            "(Flight tab) to play/pause/seek/step through it."
        )
        hint.setWordWrap(True)
        hint.setObjectName("hoverReadout")

        self._readout_label = QLabel("--")
        self._readout_label.setObjectName("hoverReadout")
        self._readout_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addLayout(session_row)
        layout.addWidget(self._drive_fg_check)
        layout.addWidget(hint)
        layout.addWidget(self._readout_label)

    # -- session list ---------------------------------------------------------

    def selected_session_id(self) -> int | None:
        data = self._session_combo.currentData()
        return int(data) if data is not None else None

    def selected_session_label(self) -> str:
        return self._session_combo.currentText()

    def set_sessions(self, sessions: list[tuple[int, str]]) -> None:
        """Restores the previously-selected session (if it's still in the
        new list) after repopulating - see LoggingPanel.set_sessions's own
        docstring for the real bug this fixes: MainWindow's shared
        _refresh_sessions means either panel's Refresh button rebuilds
        both combos, and without this a click here would just as easily
        reset LoggingPanel's own selection out from under it."""
        previous = self.selected_session_id()
        self._session_combo.clear()
        for session_id, label in sessions:
            self._session_combo.addItem(label, session_id)
        if previous is not None:
            index = self._session_combo.findData(previous)
            if index >= 0:
                self._session_combo.setCurrentIndex(index)

    def _on_load_clicked(self) -> None:
        session_id = self.selected_session_id()
        if session_id is None:
            return
        self.session_load_requested.emit(session_id)

    # -- state sync (called by MainWindow) -------------------------------------

    def update_readout(self, lat: float, lon: float, altitude_ft: float, heading_deg: float, speed_kt: float) -> None:
        self._readout_label.setText(
            f"Lat {lat:.5f}, Lon {lon:.5f}, Alt {altitude_ft:.0f} ft, "
            f"Hdg {heading_deg:.0f} deg, Speed {speed_kt:.0f} kt"
        )

    def clear_readout(self) -> None:
        self._readout_label.setText("--")
