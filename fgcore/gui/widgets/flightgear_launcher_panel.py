"""Launch/Stop/status controls for FlightGear itself, shown above the map
on the Flight tab. Replaces the old _FlightGearStatusStrip placeholder
("Launch/Stop controls land here in a follow-up pass") from session 12 -
see fgcore/launcher/flightgear_launcher.py for the actual subprocess
handling, this widget is presentation only.

Paths (fgfs.exe / FG_ROOT / TerraSync dir) and the default airport persist
via AppSettingsStore, same pattern as EmittersPanel's FG_HOME field -
installs vary machine to machine, so nothing here is hardcoded the way
scripts/Launch-FlightGear-India.ps1's $FgfsPath/$FgRoot are.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)


def _browse_row(label_text: str, placeholder: str) -> tuple[QHBoxLayout, QLineEdit, QPushButton]:
    edit = QLineEdit()
    edit.setPlaceholderText(placeholder)
    browse_btn = QPushButton("Browse...")
    row = QHBoxLayout()
    row.addWidget(QLabel(label_text))
    row.addWidget(edit, stretch=1)
    row.addWidget(browse_btn)
    return row, edit, browse_btn


class FlightGearLauncherPanel(QGroupBox):
    fgfs_path_changed = Signal(str)
    fg_root_path_changed = Signal(str)
    terrasync_dir_path_changed = Signal(str)
    airport_changed = Signal(str)
    launch_requested = Signal()
    stop_requested = Signal()

    def __init__(self, parent=None):
        super().__init__("FlightGear", parent)

        fgfs_row, self._fgfs_edit, fgfs_browse = _browse_row("fgfs.exe:", r"C:\...\FlightGear 2024.1\bin\fgfs.exe")
        fgfs_browse.clicked.connect(self._on_browse_fgfs)
        self._fgfs_edit.editingFinished.connect(
            lambda: self.fgfs_path_changed.emit(self._fgfs_edit.text().strip())
        )

        root_row, self._fg_root_edit, root_browse = _browse_row("FG_ROOT (data folder):", r"C:\...\fgdata_2024_1")
        root_browse.clicked.connect(self._on_browse_fg_root)
        self._fg_root_edit.editingFinished.connect(
            lambda: self.fg_root_path_changed.emit(self._fg_root_edit.text().strip())
        )

        terrasync_row, self._terrasync_edit, terrasync_browse = _browse_row(
            "TerraSync scenery cache:", r"C:\...\TerraSync"
        )
        terrasync_browse.clicked.connect(self._on_browse_terrasync)
        self._terrasync_edit.editingFinished.connect(
            lambda: self.terrasync_dir_path_changed.emit(self._terrasync_edit.text().strip())
        )

        self._airport_edit = QLineEdit()
        self._airport_edit.setPlaceholderText("VABB")
        self._airport_edit.setMaximumWidth(100)
        self._airport_edit.editingFinished.connect(
            lambda: self.airport_changed.emit(self._airport_edit.text().strip().upper())
        )

        self._launch_button = QPushButton("Launch FlightGear")
        self._launch_button.clicked.connect(self.launch_requested)
        self._stop_button = QPushButton("Stop")
        self._stop_button.setEnabled(False)
        self._stop_button.clicked.connect(self.stop_requested)

        self._status_label = QLabel("Not Running")
        self._status_label.setObjectName("apLiveReadout")

        action_row = QHBoxLayout()
        action_row.addWidget(QLabel("Airport (ICAO):"))
        action_row.addWidget(self._airport_edit)
        action_row.addWidget(self._launch_button)
        action_row.addWidget(self._stop_button)
        action_row.addWidget(QLabel("Status:"))
        action_row.addWidget(self._status_label)
        action_row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addLayout(fgfs_row)
        layout.addLayout(root_row)
        layout.addLayout(terrasync_row)
        layout.addLayout(action_row)

    # -- persisted field setters (called once at startup from AppSettingsStore) --

    def set_fgfs_path(self, path: str) -> None:
        self._fgfs_edit.setText(path)

    def set_fg_root_path(self, path: str) -> None:
        self._fg_root_edit.setText(path)

    def set_terrasync_dir_path(self, path: str) -> None:
        self._terrasync_edit.setText(path)

    def set_airport(self, icao: str) -> None:
        self._airport_edit.setText(icao)

    # -- current field values (read by MainWindow when Launch is clicked) --------

    def fgfs_path(self) -> str:
        return self._fgfs_edit.text().strip()

    def fg_root_path(self) -> str:
        return self._fg_root_edit.text().strip()

    def terrasync_dir_path(self) -> str:
        return self._terrasync_edit.text().strip()

    def airport(self) -> str:
        return self._airport_edit.text().strip().upper()

    # -- status ------------------------------------------------------------------

    def set_status(self, status: str) -> None:
        self._status_label.setText(status)
        running_or_starting = status in ("Running", "Starting")
        self._launch_button.setEnabled(not running_or_starting)
        self._stop_button.setEnabled(running_or_starting)

    # -- browse dialogs ------------------------------------------------------------

    def _on_browse_fgfs(self) -> None:
        path, _filter = QFileDialog.getOpenFileName(
            self, "Select fgfs.exe", self._fgfs_edit.text(), "fgfs.exe (fgfs.exe);;All files (*)"
        )
        if path:
            self._fgfs_edit.setText(path)
            self.fgfs_path_changed.emit(path)

    def _on_browse_fg_root(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select FlightGear data folder (FG_ROOT)", self._fg_root_edit.text())
        if path:
            self._fg_root_edit.setText(path)
            self.fg_root_path_changed.emit(path)

    def _on_browse_terrasync(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Select TerraSync scenery cache folder", self._terrasync_edit.text())
        if path:
            self._terrasync_edit.setText(path)
            self.terrasync_dir_path_changed.emit(path)
