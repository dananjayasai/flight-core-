"""Launch/Stop/status controls for FlightGear itself, shown on Scenario
Properties > FlightGear. The SUT's signature pickers (radar profile,
transmit profile, IR/visual signature, platform) now live in
SutSignatureForm. This widget is presentation only - see
fgcore/launcher/flightgear_launcher.py for the actual subprocess handling.

Paths (fgfs.exe / FG_ROOT / TerraSync dir / custom aircraft folder), the
default airport, and the selected aircraft all persist via
AppSettingsStore, same pattern as EmittersPanel's FG_HOME field - installs
vary machine to machine, so nothing here is hardcoded the way
scripts/Launch-FlightGear-India.ps1's $FgfsPath/$FgRoot are.

The aircraft picker lets the launch command choose a specific aircraft
instead of always using whatever FlightGear last had selected. The combo
is populated by MainWindow scanning FG_ROOT/Aircraft/*/*-set.xml (see
fgcore/launcher/flightgear_launcher.py::discover_aircraft) plus, if set, a
second custom folder passed to fgfs.exe as --fg-aircraft= - so an aircraft
installed outside FG_ROOT (not just what ships with FG_ROOT) shows up too.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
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
    aircraft_changed = Signal(str)
    custom_aircraft_dir_changed = Signal(str)
    refresh_aircraft_requested = Signal()
    launch_requested = Signal()
    stop_requested = Signal()
    auto_start_engine_changed = Signal(bool)
    offline_scenery_changed = Signal(bool)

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

        # Custom aircraft folder - a second search path (passed as
        # --fg-aircraft=, which FlightGear appends rather than replaces
        # FG_ROOT's own Aircraft/ with) so an aircraft downloaded/installed
        # outside FG_ROOT still shows up in the picker below and can
        # actually be launched, not just whatever ships with FG_ROOT.
        custom_aircraft_row, self._custom_aircraft_edit, custom_aircraft_browse = _browse_row(
            "Custom aircraft folder (optional):", r"C:\...\MyAircraft"
        )
        custom_aircraft_browse.clicked.connect(self._on_browse_custom_aircraft_dir)
        self._custom_aircraft_edit.editingFinished.connect(self._on_custom_aircraft_dir_edited)

        self._airport_edit = QLineEdit()
        self._airport_edit.setPlaceholderText("VABB")
        self._airport_edit.setMaximumWidth(100)
        self._airport_edit.editingFinished.connect(
            lambda: self.airport_changed.emit(self._airport_edit.text().strip().upper())
        )

        # Editable so a known-but-not-yet-scanned aircraft id can still be
        # typed directly; population happens via set_available_aircraft()
        # (MainWindow rescans FG_ROOT/the custom folder above whenever
        # either path changes) rather than this widget touching the
        # filesystem itself.
        self._aircraft_combo = QComboBox()
        self._aircraft_combo.setEditable(True)
        self._aircraft_combo.setMinimumWidth(160)
        self._aircraft_combo.setInsertPolicy(QComboBox.NoInsert)
        self._aircraft_combo.currentTextChanged.connect(lambda text: self.aircraft_changed.emit(text.strip()))
        refresh_aircraft_btn = QPushButton("Refresh")
        refresh_aircraft_btn.setToolTip("Re-scan FG_ROOT and the custom aircraft folder for installed aircraft.")
        refresh_aircraft_btn.clicked.connect(self.refresh_aircraft_requested)

        # Off by default (see AppSettingsStore.get_auto_start_engine_enabled's
        # docstring for why this is best-effort, not guaranteed for every
        # aircraft). Placed next to Launch/Stop since it only matters at
        # launch time - --prop:/sim/presets/running is a launch-time-only
        # FlightGear flag, there is no live equivalent to toggle later.
        self._auto_start_engine_checkbox = QCheckBox("Auto Start Engine(s)")
        self._auto_start_engine_checkbox.setToolTip(
            "Launch with engine(s) already running instead of cold-and-dark "
            "(--prop:/sim/presets/running=true). Best-effort: depends on the "
            "selected aircraft's own startup logic."
        )
        self._auto_start_engine_checkbox.toggled.connect(self.auto_start_engine_changed)

        # Launch-time only, like Auto Start Engine(s): picks FlightGear's
        # --disable-terrasync / --fg-scenery= flags (see build_launch_args).
        self._offline_scenery_checkbox = QCheckBox("Offline scenery only")
        self._offline_scenery_checkbox.setToolTip(
            "Start FlightGear with its scenery downloader off, using only the scenery already in the "
            "TerraSync folder (Tools > Terrain > Download Region Scenery...). Use this with no internet."
        )
        self._offline_scenery_checkbox.toggled.connect(self.offline_scenery_changed)

        self._launch_button = QPushButton("Launch FlightGear")
        self._launch_button.setObjectName("primaryButton")
        self._launch_button.clicked.connect(self.launch_requested)
        self._stop_button = QPushButton("Stop")
        self._stop_button.setEnabled(False)
        self._stop_button.setToolTip("Stop - FlightGear isn't running")
        self._stop_button.clicked.connect(self.stop_requested)

        self._status_label = QLabel("Not Running")
        self._status_label.setObjectName("apLiveReadout")

        aircraft_row = QHBoxLayout()
        aircraft_row.setSpacing(8)
        aircraft_row.addWidget(QLabel("Airport (ICAO):"))
        aircraft_row.addWidget(self._airport_edit)
        aircraft_row.addWidget(QLabel("Aircraft:"))
        aircraft_row.addWidget(self._aircraft_combo, stretch=1)
        aircraft_row.addWidget(refresh_aircraft_btn)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        action_row.addWidget(self._auto_start_engine_checkbox)
        action_row.addWidget(self._offline_scenery_checkbox)
        action_row.addStretch(1)
        action_row.addWidget(QLabel("Status:"))
        action_row.addWidget(self._status_label)
        action_row.addWidget(self._launch_button)
        action_row.addWidget(self._stop_button)

        layout = QVBoxLayout(self)
        layout.addLayout(fgfs_row)
        layout.addLayout(root_row)
        layout.addLayout(terrasync_row)
        layout.addLayout(custom_aircraft_row)
        layout.addLayout(aircraft_row)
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

    def set_custom_aircraft_dir(self, path: str) -> None:
        self._custom_aircraft_edit.setText(path)

    def set_auto_start_engine_enabled(self, enabled: bool) -> None:
        self._auto_start_engine_checkbox.setChecked(enabled)

    def set_available_aircraft(self, aircraft_ids: list[str], selected: str = "") -> None:
        """Repopulates the aircraft combo (called by MainWindow after
        scanning FG_ROOT/the custom folder) while preserving/restoring
        `selected` - without blockSignals, clear()+addItems would fire
        currentTextChanged with an empty string mid-rebuild and blow away
        the persisted selection before it's restored below."""
        self._aircraft_combo.blockSignals(True)
        self._aircraft_combo.clear()
        self._aircraft_combo.addItems(aircraft_ids)
        if selected:
            index = self._aircraft_combo.findText(selected)
            if index >= 0:
                self._aircraft_combo.setCurrentIndex(index)
            else:
                self._aircraft_combo.setEditText(selected)
        self._aircraft_combo.blockSignals(False)

    def set_selected_aircraft(self, aircraft_id: str) -> None:
        """Sets the combo's current text (used by MainWindow when a scenario
        names its SUT aircraft, so the choice goes through this combo's
        own currentTextChanged -> aircraft_changed -> persisted exactly as
        if made here directly, rather than needing a second, independent
        persistence path)."""
        self._aircraft_combo.setCurrentText(aircraft_id)

    def available_aircraft(self) -> list[str]:
        """The aircraft ids currently listed in the combo (whatever the
        last set_available_aircraft call populated it with) - read by
        MainWindow to offer the same choices in the New Scenario dialog
        without re-scanning FG_ROOT itself."""
        return [self._aircraft_combo.itemText(i) for i in range(self._aircraft_combo.count())]

    # -- current field values (read by MainWindow when Launch is clicked) --------

    def fgfs_path(self) -> str:
        return self._fgfs_edit.text().strip()

    def fg_root_path(self) -> str:
        return self._fg_root_edit.text().strip()

    def terrasync_dir_path(self) -> str:
        return self._terrasync_edit.text().strip()

    def airport(self) -> str:
        return self._airport_edit.text().strip().upper()

    def custom_aircraft_dir(self) -> str:
        return self._custom_aircraft_edit.text().strip()

    def aircraft(self) -> str:
        return self._aircraft_combo.currentText().strip()

    def set_offline_scenery_enabled(self, enabled: bool) -> None:
        self._offline_scenery_checkbox.setChecked(enabled)

    def offline_scenery_enabled(self) -> bool:
        return self._offline_scenery_checkbox.isChecked()

    def auto_start_engine_enabled(self) -> bool:
        return self._auto_start_engine_checkbox.isChecked()

    # -- status ------------------------------------------------------------------

    def set_status(self, status: str) -> None:
        self._status_label.setText(status)
        running_or_starting = status in ("Running", "Starting")
        self._launch_button.setEnabled(not running_or_starting)
        self._launch_button.setToolTip("Launch FlightGear - it is already starting or running" if running_or_starting else "")
        self._stop_button.setEnabled(running_or_starting)
        self._stop_button.setToolTip("" if running_or_starting else "Stop - FlightGear isn't running")
        # Color-coded like a cockpit annunciator (theme.qss's
        # QLabel#apLiveReadout[status=...] rules) - a dynamic Qt stylesheet
        # property, so it needs an explicit unpolish/polish to make the
        # style engine re-evaluate it; just calling setProperty alone
        # wouldn't repaint until something else triggered a style refresh.
        status_property = {"Running": "ok", "Starting": "pending", "Error": "error"}.get(status, "")
        self._status_label.setProperty("status", status_property)
        self._status_label.style().unpolish(self._status_label)
        self._status_label.style().polish(self._status_label)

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

    def _on_browse_custom_aircraft_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Select custom aircraft folder", self._custom_aircraft_edit.text()
        )
        if path:
            self._custom_aircraft_edit.setText(path)
            self.custom_aircraft_dir_changed.emit(path)

    def _on_custom_aircraft_dir_edited(self) -> None:
        self.custom_aircraft_dir_changed.emit(self._custom_aircraft_edit.text().strip())
