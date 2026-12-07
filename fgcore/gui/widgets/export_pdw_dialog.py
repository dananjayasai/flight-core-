"""ExportPdwDialog - picks which recorded Flight Log session to export
one emitter's PDW list from, then asks for a save path. Modeled on
ReplayPanel's existing session-picker (fgcore/gui/widgets/replay_panel.py)
- same QComboBox-of-sessions shape - but this dialog is short-lived
(opened fresh each time from the Emitters panel's context menu, not kept
alive like ReplayPanel), so it has no separate Refresh button: the
session list it's given at construction is already current."""

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QLabel, QVBoxLayout,
)


class ExportPdwDialog(QDialog):
    def __init__(self, emitter_name: str, sessions: list[tuple[int, str]], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export PDW List")
        self._save_path: str | None = None

        self._session_combo = QComboBox()
        for session_id, label in sessions:
            self._session_combo.addItem(label, session_id)

        form = QFormLayout()
        form.addRow("Emitter:", QLabel(emitter_name))
        form.addRow("Session:", self._session_combo)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Export...")
        buttons.accepted.connect(self._on_export_clicked)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _on_export_clicked(self) -> None:
        if self._session_combo.count() == 0:
            return
        out_path, _ = QFileDialog.getSaveFileName(self, "Export PDW List", "", "CSV files (*.csv)")
        if not out_path:
            return
        if not out_path.lower().endswith(".csv"):
            out_path += ".csv"
        self._save_path = out_path
        self.accept()

    def selected_session_id(self) -> int | None:
        data = self._session_combo.currentData()
        return int(data) if data is not None else None

    def selected_save_path(self) -> str | None:
        return self._save_path
