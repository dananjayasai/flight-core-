"""Live latency/performance readouts: GUI<->FlightGear telnet round trips
(get vs. set, separately - set() has a fixed extra wait baked into
telnet_client.py, see its docstring), UDP telemetry delivery interval,
FlightGear's own self-reported frame rate/frame time, and OS-level CPU/
memory for this app's process and (best-effort) FlightGear's fgfs process.

No GPU utilization readout: there's no simple cross-platform way to get
that without a vendor-specific library. FlightGear's own frame rate/frame
time is used instead, as the practical answer to "is rendering keeping up."
"""

import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from fgcore.autopilot.controller import (
    FG_FRAME_LATENCY_MAX_MS_PATH,
    FG_FRAME_RATE_PATH,
    FG_FRAME_RATE_WORST_PATH,
)
from fgcore.perf.process_metrics import ProcessMetrics
from fgcore.perf.stats import RollingStats, StatsSnapshot

_LATENCY_ROWS = ("telnet_get", "telnet_set", "udp_interval")
_LATENCY_ROW_LABELS = {
    "telnet_get": "Telnet GET (GUI -> FlightGear -> GUI)",
    "telnet_set": "Telnet SET (includes telnet_client.py's fixed drain wait)",
    "udp_interval": "UDP telemetry sample interval",
}
_TABLE_COLUMNS = ("Metric", "Count", "Last (ms)", "Min (ms)", "Mean (ms)", "P95 (ms)", "Max (ms)")


class PerformancePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)

        self._stats: dict[str, RollingStats] = {row: RollingStats() for row in _LATENCY_ROWS}
        self._last_telemetry_at: float | None = None

        # -- latency table --------------------------------------------------

        self._table = QTableWidget(len(_LATENCY_ROWS), len(_TABLE_COLUMNS))
        self._table.setHorizontalHeaderLabels(_TABLE_COLUMNS)
        self._table.horizontalHeaderItem(0).setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._table.verticalHeader().setVisible(False)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionMode(QTableWidget.NoSelection)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, len(_TABLE_COLUMNS)):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        for row, key in enumerate(_LATENCY_ROWS):
            self._table.setItem(row, 0, QTableWidgetItem(_LATENCY_ROW_LABELS[key]))
        self._refresh_table_values()
        # QTableWidget's sizeHint doesn't shrink-wrap to its actual row
        # count by default - without this it claims a tall, mostly-empty
        # block of space below the 3 real rows instead of just fitting them.
        self._table.resizeRowsToContents()
        fixed_height = self._table.horizontalHeader().height() + 2 * self._table.frameWidth()
        fixed_height += sum(self._table.rowHeight(row) for row in range(self._table.rowCount()))
        self._table.setFixedHeight(fixed_height)

        latency_group = QGroupBox("GUI ↔ FlightGear Latency (real, measured round trips)")
        latency_layout = QVBoxLayout(latency_group)
        latency_layout.addWidget(self._table)

        # -- FlightGear's own self-reported rendering performance -----------

        self._fps_label = QLabel("--")
        self._fps_label.setObjectName("telemetryValue")
        self._fps_worst_label = QLabel("--")
        self._fps_worst_label.setObjectName("telemetryValue")
        self._frame_latency_label = QLabel("--")
        self._frame_latency_label.setObjectName("telemetryValue")

        fg_form = QFormLayout()
        fg_form.addRow("Frame rate:", self._fps_label)
        fg_form.addRow("Worst frame rate:", self._fps_worst_label)
        fg_form.addRow("Max frame latency:", self._frame_latency_label)

        fg_group = QGroupBox("FlightGear Rendering (self-reported - stand-in for GPU latency)")
        fg_layout = QVBoxLayout(fg_group)
        fg_layout.addLayout(fg_form)
        fg_layout.addWidget(
            QLabel(
                "No direct GPU utilization readout - that needs a vendor-specific "
                "library we don't depend on. Frame rate/frame time directly reflects "
                "whether the graphics pipeline is keeping up, which is the practical "
                "version of that question."
            )
        )

        # -- process CPU / memory --------------------------------------------

        self._own_cpu_label = QLabel("--")
        self._own_cpu_label.setObjectName("telemetryValue")
        self._own_mem_label = QLabel("--")
        self._own_mem_label.setObjectName("telemetryValue")
        self._fgfs_cpu_label = QLabel("--")
        self._fgfs_cpu_label.setObjectName("telemetryValue")
        self._fgfs_mem_label = QLabel("--")
        self._fgfs_mem_label.setObjectName("telemetryValue")

        proc_form = QFormLayout()
        proc_form.addRow("This app - CPU:", self._own_cpu_label)
        proc_form.addRow("This app - Memory:", self._own_mem_label)
        proc_form.addRow("FlightGear (fgfs) - CPU:", self._fgfs_cpu_label)
        proc_form.addRow("FlightGear (fgfs) - Memory:", self._fgfs_mem_label)

        proc_group = QGroupBox("Process CPU / Memory")
        proc_layout = QVBoxLayout(proc_group)
        proc_layout.addLayout(proc_form)

        # -- controls ---------------------------------------------------------

        self._reset_button = QPushButton("Reset Stats")
        self._reset_button.clicked.connect(self.reset_stats)
        controls_row = QHBoxLayout()
        controls_row.addStretch(1)
        controls_row.addWidget(self._reset_button)

        layout = QVBoxLayout(self)
        layout.addWidget(latency_group)
        layout.addWidget(fg_group)
        layout.addWidget(proc_group)
        layout.addLayout(controls_row)
        layout.addStretch(1)

    # -- recording (cheap, called as events happen) ---------------------------

    def record_command_timing(self, label: str, elapsed_sec: float) -> None:
        key = "telnet_get" if label.startswith("get:") else "telnet_set" if label.startswith("set:") else None
        if key is not None:
            self._stats[key].record(elapsed_sec)

    def record_telemetry_arrival(self) -> None:
        now = time.perf_counter()
        if self._last_telemetry_at is not None:
            self._stats["udp_interval"].record(now - self._last_telemetry_at)
        self._last_telemetry_at = now

    def record_fg_perf(self, path: str, raw_value: str) -> None:
        try:
            value = float(raw_value)
        except ValueError:
            return
        if path == FG_FRAME_RATE_PATH:
            self._fps_label.setText(f"{value:.0f} fps")
        elif path == FG_FRAME_RATE_WORST_PATH:
            self._fps_worst_label.setText(f"{value:.0f} fps")
        elif path == FG_FRAME_LATENCY_MAX_MS_PATH:
            self._frame_latency_label.setText(f"{value:.1f} ms")

    def clear_fg_perf(self) -> None:
        self._fps_label.setText("--")
        self._fps_worst_label.setText("--")
        self._frame_latency_label.setText("--")

    # -- periodic refresh (called by MainWindow on a ~1s timer) ---------------

    def refresh_latency_table(self) -> None:
        self._refresh_table_values()

    def refresh_process_metrics(self, own: ProcessMetrics, fgfs: ProcessMetrics) -> None:
        self._own_cpu_label.setText(f"{own.cpu_percent:.1f} %" if own.found else "--")
        self._own_mem_label.setText(f"{own.memory_mb:.1f} MB" if own.found else "--")
        self._fgfs_cpu_label.setText(f"{fgfs.cpu_percent:.1f} %" if fgfs.found else "not running / not found")
        self._fgfs_mem_label.setText(f"{fgfs.memory_mb:.1f} MB" if fgfs.found else "--")

    def reset_stats(self) -> None:
        for stats in self._stats.values():
            stats.reset()
        self._last_telemetry_at = None
        self._refresh_table_values()

    def _refresh_table_values(self) -> None:
        for row, key in enumerate(_LATENCY_ROWS):
            snap = self._stats[key].snapshot()
            self._set_row(row, snap)

    def _set_row(self, row: int, snap: StatsSnapshot) -> None:
        values = (
            str(snap.count),
            f"{snap.last_ms:.2f}" if snap.count else "--",
            f"{snap.min_ms:.2f}" if snap.count else "--",
            f"{snap.mean_ms:.2f}" if snap.count else "--",
            f"{snap.p95_ms:.2f}" if snap.count else "--",
            f"{snap.max_ms:.2f}" if snap.count else "--",
        )
        for col, text in enumerate(values, start=1):
            self._table.setItem(row, col, QTableWidgetItem(text))
