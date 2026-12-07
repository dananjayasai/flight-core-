from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class LoggingPanel(QGroupBox):
    start_logging = Signal(str)  # session name
    stop_logging = Signal()
    refresh_sessions_requested = Signal()
    export_requested = Signal(int, str, str)  # session_id, format ("csv"/"excel"/"text"), out_path
    manage_sessions_requested = Signal()

    def __init__(self, parent=None):
        # No title here - the dock's title bar already shows "Data
        # Logging"; a QGroupBox title would just duplicate it.
        super().__init__(parent)

        self._session_name = QLineEdit()
        self._session_name.setPlaceholderText("Session name (e.g. KSFO-KLAX)")
        self._start_button = QPushButton("Start Logging")
        self._stop_button = QPushButton("Stop Logging")
        self._stop_button.setEnabled(False)
        self._stop_button.setToolTip("Stop Logging - not logging yet")
        self._status_label = QLabel("Not logging")

        self._start_button.clicked.connect(self._on_start)
        self._stop_button.clicked.connect(self._on_stop)

        record_row = QHBoxLayout()
        record_row.addWidget(self._session_name)
        record_row.addWidget(self._start_button)
        record_row.addWidget(self._stop_button)

        self._session_combo = QComboBox()
        self._refresh_button = QPushButton("Refresh")
        self._refresh_button.clicked.connect(self.refresh_sessions_requested)
        self._manage_sessions_button = QPushButton("Manage Sessions...")
        self._manage_sessions_button.clicked.connect(self.manage_sessions_requested)

        export_select_row = QHBoxLayout()
        export_select_row.addWidget(QLabel("Session:"))
        export_select_row.addWidget(self._session_combo, stretch=1)
        export_select_row.addWidget(self._refresh_button)
        export_select_row.addWidget(self._manage_sessions_button)

        self._export_csv_button = QPushButton("Export CSV")
        self._export_excel_button = QPushButton("Export Excel")
        self._export_text_button = QPushButton("Export Text")
        self._export_csv_button.clicked.connect(lambda: self._on_export("csv", "CSV files (*.csv)", ".csv"))
        self._export_excel_button.clicked.connect(lambda: self._on_export("excel", "Excel files (*.xlsx)", ".xlsx"))
        self._export_text_button.clicked.connect(lambda: self._on_export("text", "Text files (*.txt)", ".txt"))

        export_buttons_row = QHBoxLayout()
        export_buttons_row.addWidget(self._export_csv_button)
        export_buttons_row.addWidget(self._export_excel_button)
        export_buttons_row.addWidget(self._export_text_button)

        layout = QVBoxLayout(self)
        layout.addLayout(record_row)
        layout.addWidget(self._status_label)
        layout.addLayout(export_select_row)
        layout.addLayout(export_buttons_row)

    def _on_start(self) -> None:
        name = self._session_name.text().strip() or "session"
        self.start_logging.emit(name)

    def _on_stop(self) -> None:
        self.stop_logging.emit()

    def _on_export(self, fmt: str, file_filter: str, default_suffix: str) -> None:
        session_id = self.selected_session_id()
        if session_id is None:
            QMessageBox.warning(self, "Export", "Select a session to export first.")
            return
        out_path, _ = QFileDialog.getSaveFileName(self, f"Export {fmt.upper()}", "", file_filter)
        if not out_path:
            return
        if not out_path.endswith(default_suffix):
            out_path += default_suffix
        self.export_requested.emit(session_id, fmt, out_path)

    def selected_session_id(self) -> int | None:
        data = self._session_combo.currentData()
        return int(data) if data is not None else None

    def select_session(self, session_id: int) -> None:
        """Explicitly selects session_id in the combo, if it's present -
        used right after a logging session ends (MainWindow._on_session_
        ended) to override set_sessions' own "restore whatever was
        selected before" behavior for that one specific refresh, so
        stopping a logging session jumps the picker to the session that
        just finished recording even if something else was selected
        beforehand, without disturbing set_sessions' normal
        selection-preservation behavior on other refreshes."""
        index = self._session_combo.findData(session_id)
        if index >= 0:
            self._session_combo.setCurrentIndex(index)

    def set_sessions(self, sessions: list[tuple[int, str]]) -> None:
        """Rebuilds the session combo's contents.

        MainWindow's _refresh_sessions feeds both this panel and
        ReplayPanel from one shared query, so either panel's own Refresh
        button re-populates both combos. Restoring the previous selection
        (if it's still present in the new list) matters because otherwise
        clearing and rebuilding the combo would silently reset whatever
        session was selected here back to the first item whenever the
        OTHER panel's Refresh button was clicked - e.g. select session #5
        to export, click Refresh in Replay, and Export would silently
        export session #1 instead with no visible cue anything changed."""
        previous = self.selected_session_id()
        self._session_combo.clear()
        for session_id, label in sessions:
            self._session_combo.addItem(label, session_id)
        if previous is not None:
            index = self._session_combo.findData(previous)
            if index >= 0:
                self._session_combo.setCurrentIndex(index)

    def on_logging_started(self, session_id: int, name: str) -> None:
        self._start_button.setEnabled(False)
        self._start_button.setToolTip("Start Logging - already logging; stop first")
        self._stop_button.setEnabled(True)
        self._stop_button.setToolTip("")
        self._status_label.setText(f"Logging session #{session_id} '{name}'...")

    def on_logging_stopped(self) -> None:
        self._start_button.setEnabled(True)
        self._start_button.setToolTip("")
        self._stop_button.setEnabled(False)
        self._stop_button.setToolTip("Stop Logging - not logging yet")
        self._status_label.setText("Not logging")
