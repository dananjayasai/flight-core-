"""The PDW Stream dock (PDW live stream spec 2.4): where the UXG is, how
pulses become PDWs, whether to record a dump, Start/Stop, and the live
figures. The panel only collects settings and shows results; MainWindow
runs the stream (fgcore.pdw.session) when start_requested fires.
"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QRadioButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from fgcore.pdw.dump import FORMAT_LABELS, FORMAT_SUFFIXES, FORMATS


def _double(minimum: float, maximum: float, decimals: int, suffix: str) -> QDoubleSpinBox:
    """A decimal spin box with a range, precision and unit suffix."""
    box = QDoubleSpinBox()
    box.setRange(minimum, maximum)
    box.setDecimals(decimals)
    box.setSuffix(suffix)
    return box


class PdwStreamPanel(QWidget):
    """Signals: start_requested(settings dict, with "mode" "stream" or
    "record"), stop_requested(), test_requested(settings dict),
    rf_studio_folder_changed(folder)."""

    start_requested = Signal(dict)
    stop_requested = Signal()
    test_requested = Signal(dict)
    rf_studio_folder_changed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rf_studio_ok = False
        self._rf_studio_reason = ""

        # RF Studio: its modules build and send the PDWs.
        self._folder_edit = QLineEdit()
        self._folder_edit.setPlaceholderText("Jaitra RF Studio folder (the UXG app)")
        # Only Enter (or Browse...) loads RF Studio from the typed folder:
        # leaving the box is not taken as confirming a suggested folder.
        self._folder_edit.returnPressed.connect(lambda: self.rf_studio_folder_changed.emit(self.rf_studio_folder()))
        browse_folder = QPushButton("Browse...")
        browse_folder.clicked.connect(self._browse_folder)
        self._rf_studio_label = QLabel()
        self._rf_studio_label.setTextFormat(Qt.PlainText)   # import errors shown as typed, never as HTML
        self._rf_studio_label.setWordWrap(True)
        folder_row = QHBoxLayout()
        folder_row.addWidget(self._folder_edit, 1)
        folder_row.addWidget(browse_folder)

        # Target: the UXG's address and ports.
        self._host_edit = QLineEdit()
        self._host_edit.setPlaceholderText("UXG IP address or host name")
        self._scpi_port = QSpinBox()
        self._scpi_port.setRange(1, 65535)
        self._stream_port = QSpinBox()
        self._stream_port.setRange(1, 65535)
        self._test_button = QPushButton("Test connection")
        self._test_button.clicked.connect(lambda: self.test_requested.emit(self.settings()))
        target = QFormLayout()
        target.addRow("Host:", self._host_edit)
        target.addRow("SCPI port:", self._scpi_port)
        target.addRow("Stream port:", self._stream_port)
        target.addRow("", self._test_button)

        # Signal: how a received pulse becomes a PDW.
        self._lead = QSpinBox()
        self._lead.setRange(50, 5000)
        self._lead.setSuffix(" ms")
        self._lead.setToolTip("Each pulse plays this long after its scenario time, so it reaches the UXG in time.")
        self._max_level = _double(-140.0, 30.0, 1, " dBm")
        self._max_level.setToolTip("The UXG output level of a 0 dB PDW; stronger pulses are clipped to it.")
        self._offset = _double(-100.0, 100.0, 1, " dB")
        self._offset.setToolTip("Added to every pulse's received power before it becomes a PDW level.")
        self._rf_on = QCheckBox("Turn the UXG's RF output on")
        self._sensitivity = _double(-150.0, 0.0, 1, " dBm")
        self._sensitivity.setToolTip("Pulses weaker than this at the SUT are left out.")
        signal = QFormLayout()
        signal.addRow("Lead time:", self._lead)
        signal.addRow("UXG max level:", self._max_level)
        signal.addRow("Level offset:", self._offset)
        signal.addRow("", self._rf_on)
        signal.addRow("SUT sensitivity:", self._sensitivity)

        # Record: the dump file.
        self._record = QCheckBox("Record a dump")
        self._format = QComboBox()
        for fmt in FORMATS:
            self._format.addItem(FORMAT_LABELS[fmt], fmt)
        self._path_edit = QLineEdit()
        browse_path = QPushButton("Browse...")
        browse_path.clicked.connect(self._browse_path)
        path_row = QHBoxLayout()
        path_row.addWidget(self._path_edit, 1)
        path_row.addWidget(browse_path)
        record = QFormLayout()
        record.addRow("", self._record)
        record.addRow("Format:", self._format)
        record.addRow("File:", path_row)

        # Run: stream to the UXG (and maybe record), or record only.
        self._mode_stream = QRadioButton("Stream to UXG")
        self._mode_record = QRadioButton("Record only")
        self._start_button = QPushButton("Start")
        self._start_button.clicked.connect(lambda: self.start_requested.emit(self.settings()))
        self._stop_button = QPushButton("Stop")
        self._stop_button.clicked.connect(self.stop_requested)
        run_row = QHBoxLayout()
        for widget in (self._mode_stream, self._mode_record, self._start_button, self._stop_button):
            run_row.addWidget(widget)

        # Live figures and the per-radar table.
        self._status = QLabel("Idle")
        self._status.setTextFormat(Qt.PlainText)   # the UXG's replies shown as typed, never as HTML
        self._status.setWordWrap(True)
        self._figures = QLabel()
        self._figures.setTextFormat(Qt.PlainText)
        self._figures.setWordWrap(True)
        self._table = QTableWidget(0, 3)
        self._table.setHorizontalHeaderLabels(["Radar", "Pulses/s", "Last amplitude"])
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)

        layout = QVBoxLayout(self)
        for title, inner in (("RF Studio", None), ("Target", target), ("Signal", signal), ("Record", record)):
            box = QGroupBox(title)
            if inner is None:
                inner_layout = QVBoxLayout(box)
                inner_layout.addLayout(folder_row)
                inner_layout.addWidget(self._rf_studio_label)
            else:
                box.setLayout(inner)
            layout.addWidget(box)
        layout.addLayout(run_row)
        layout.addWidget(self._status)
        layout.addWidget(self._figures)
        layout.addWidget(self._table, 1)
        # Every field disabled while running (Stop stays usable).
        self._fields = [self._folder_edit, browse_folder, self._host_edit, self._scpi_port, self._stream_port,
                        self._test_button, self._lead, self._max_level, self._offset, self._rf_on,
                        self._sensitivity, self._record, self._format, self._path_edit, browse_path,
                        self._mode_stream, self._mode_record, self._start_button]
        self.set_running(False)

    # ------------------------------------------------------------ settings
    def rf_studio_folder(self) -> str:
        return self._folder_edit.text().strip()

    def set_rf_studio_folder(self, folder: str) -> None:
        self._folder_edit.setText(folder)

    def settings(self) -> dict:
        """The form's values, in settings_store's pdw_stream shape."""
        return {
            "host": self._host_edit.text().strip(), "scpi_port": self._scpi_port.value(),
            "stream_port": self._stream_port.value(), "lead_ms": self._lead.value(),
            "max_level_dbm": self._max_level.value(), "offset_db": self._offset.value(),
            "rf_on": self._rf_on.isChecked(), "sensitivity_dbm": self._sensitivity.value(),
            "record": self._record.isChecked(), "format": self._format.currentData(),
            "path": self._path_edit.text().strip(),
            "mode": "stream" if self._mode_stream.isChecked() else "record",
        }

    def load_settings(self, settings: dict) -> None:
        """Fills the form from a pdw_stream settings dict."""
        self._host_edit.setText(settings["host"])
        self._scpi_port.setValue(settings["scpi_port"])
        self._stream_port.setValue(settings["stream_port"])
        self._lead.setValue(settings["lead_ms"])
        self._max_level.setValue(settings["max_level_dbm"])
        self._offset.setValue(settings["offset_db"])
        self._rf_on.setChecked(settings["rf_on"])
        self._sensitivity.setValue(settings["sensitivity_dbm"])
        self._record.setChecked(settings["record"])
        self._format.setCurrentIndex(max(0, self._format.findData(settings["format"])))
        self._path_edit.setText(settings["path"])
        (self._mode_stream if settings["mode"] == "stream" else self._mode_record).setChecked(True)
        self._apply_rf_studio_state()

    # ------------------------------------------------------------ states
    def set_rf_studio(self, ok: bool, reason: str) -> None:
        """Whether RF Studio loaded. Without it "Stream to UXG" and the
        UXG binary format are disabled, with reason as their tooltip."""
        self._rf_studio_ok, self._rf_studio_reason = ok, reason
        self._rf_studio_label.setText("RF Studio loaded." if ok else reason)
        self._apply_rf_studio_state()

    def _apply_rf_studio_state(self) -> None:
        """Enables or disables the parts that need RF Studio."""
        tip = "" if self._rf_studio_ok else self._rf_studio_reason
        self._mode_stream.setEnabled(self._rf_studio_ok and self._start_button.isEnabled())
        self._mode_stream.setToolTip(tip)
        self._test_button.setEnabled(self._rf_studio_ok and self._start_button.isEnabled())
        item = self._format.model().item(FORMATS.index("uxg"))
        item.setEnabled(self._rf_studio_ok)
        item.setToolTip(tip)
        if not self._rf_studio_ok:
            self._mode_record.setChecked(True)
            if self._format.currentData() == "uxg":
                self._format.setCurrentIndex(FORMATS.index("csv"))

    def set_running(self, running: bool) -> None:
        """Locks the form while a stream or recording runs."""
        for widget in self._fields:
            widget.setEnabled(not running)
        self._stop_button.setEnabled(running)
        if not running:
            self._apply_rf_studio_state()

    def show_status(self, text: str) -> None:
        self._status.setText(text)

    def show_stats(self, stats: dict, radars: list) -> None:
        """The live figures (PdwSession.stats()) and the per-radar table
        (PdwSession.radar_table(): label, pulses in the last second, last
        amplitude)."""
        parts = [f"State: {stats.get('state', '')}"]
        if "sent" in stats:
            margin = stats["margin_ms"]
            parts += [f"sent {stats['sent']:,}", f"{stats['rate']:,.0f} PDW/s",
                      f"margin {margin:.0f} ms" if margin is not None else "margin --",
                      f"late {stats['late']:,}", f"clipped {stats['clipped']:,}", f"drift {stats['drift_ms']:.1f} ms"]
        if "dumped" in stats:
            parts.append(f"recorded {stats['dumped']:,}")
        errors = list(stats.get("errors", [])) + ([stats["dump_error"]] if stats.get("dump_error") else [])
        self._figures.setText(" | ".join(parts) + ("\n" + "\n".join(errors) if errors else ""))
        self._table.setRowCount(len(radars))
        for row, (label, count, power) in enumerate(radars):
            for column, text in enumerate((label, f"{count:,}", f"{power:.1f} dBm")):
                self._table.setItem(row, column, QTableWidgetItem(text))

    # ------------------------------------------------------------ browse
    def _browse_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Jaitra RF Studio folder", self.rf_studio_folder())
        if folder:
            self._folder_edit.setText(folder)
            self.rf_studio_folder_changed.emit(folder)

    def _browse_path(self) -> None:
        fmt = self._format.currentData()
        path, _ = QFileDialog.getSaveFileName(self, "PDW dump file", self._path_edit.text(),
                                              f"{FORMAT_LABELS[fmt]} (*{FORMAT_SUFFIXES[fmt]})")
        if path:
            self._path_edit.setText(path)
