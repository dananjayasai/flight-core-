"""ExportPdwDialog - "Export PDW dump": picks a recorded Flight Log
session and a format (UXG binary, CSV or Excel), then asks for the save
path. Every radar in the scenario goes into the dump (PDW live-stream spec
2.6). The session list it is given at construction is already current, so
it has no Refresh button. UXG binary needs RF Studio; without it that
choice is disabled with the reason as its tooltip."""

from PySide6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QLabel, QVBoxLayout,
)

from fgcore.pdw.dump import FORMAT_LABELS, FORMAT_SUFFIXES, FORMATS


class ExportPdwDialog(QDialog):
    def __init__(self, sessions: list[tuple[int, str]], uxg_reason: str = "", parent=None):
        """sessions: (session id, label). uxg_reason: why UXG binary can't
        be written ("" = it can)."""
        super().__init__(parent)
        self.setWindowTitle("Export PDW dump")
        self._save_path: str | None = None

        self._session_combo = QComboBox()
        for session_id, label in sessions:
            self._session_combo.addItem(label, session_id)
        self._format_combo = QComboBox()
        for fmt in FORMATS:
            self._format_combo.addItem(FORMAT_LABELS[fmt], fmt)
        uxg = self._format_combo.model().item(FORMATS.index("uxg"))
        uxg.setEnabled(not uxg_reason)
        uxg.setToolTip(uxg_reason)
        self._format_combo.setCurrentIndex(FORMATS.index("csv"))

        form = QFormLayout()
        form.addRow("Radars:", QLabel("Every radar in the scenario, merged by time of arrival"))
        form.addRow("Session:", self._session_combo)
        form.addRow("Format:", self._format_combo)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Export...")
        buttons.accepted.connect(self._on_export_clicked)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(buttons)

    def _on_export_clicked(self) -> None:
        """Asks for the file (the chosen format's suffix added if missing)."""
        if self._session_combo.count() == 0:
            return
        fmt = self.selected_format()
        suffix = FORMAT_SUFFIXES[fmt]
        out_path, _ = QFileDialog.getSaveFileName(self, "Export PDW dump", "", f"{FORMAT_LABELS[fmt]} (*{suffix})")
        if not out_path:
            return
        if not out_path.lower().endswith(suffix):
            out_path += suffix
        self._save_path = out_path
        self.accept()

    def selected_session_id(self) -> int | None:
        data = self._session_combo.currentData()
        return int(data) if data is not None else None

    def selected_format(self) -> str:
        return self._format_combo.currentData()

    def selected_save_path(self) -> str | None:
        return self._save_path
