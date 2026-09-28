"""ManageSessionsDialog - lets the user permanently delete old flight-log
sessions (and every telemetry/emitter/pattern-event row that references
them) so the session picker doesn't get cluttered with stale test runs
over time. Opened from LoggingPanel's "Manage Sessions..." button. Same
"dialog construction split from .exec()" pattern as ModelAssignmentDialog
- MainWindow builds and wires the dialog in one method, then calls
.exec() separately, so offscreen tests can exercise the wiring without
ever calling .exec() (which hangs under QT_QPA_PLATFORM=offscreen, same
as QMessageBox.warning/question - see Stage 1c's own carryover gotcha).
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)


class ManageSessionsDialog(QDialog):
    # Emitted only after the user confirms the destructive prompt -
    # MainWindow does the actual database.delete_session calls.
    delete_selected_requested = Signal(list)  # list[int] session_ids
    delete_except_latest_requested = Signal(int)  # keep_count

    def __init__(self, sessions: list[tuple[int, str, str]], parent=None):
        """sessions: (session_id, label, date_str) tuples - MainWindow
        builds these from database.list_sessions() rows so this dialog
        has no database dependency of its own."""
        super().__init__(parent)
        self.setWindowTitle("Manage Sessions")

        self._list = QListWidget()
        for session_id, label, date_str in sessions:
            item = QListWidgetItem(f"{label}   —   {date_str}")
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked)
            item.setData(Qt.UserRole, session_id)
            self._list.addItem(item)

        self._delete_selected_button = QPushButton("Delete Selected")
        self._delete_selected_button.clicked.connect(self._on_delete_selected_clicked)

        self._keep_count_spin = QSpinBox()
        self._keep_count_spin.setRange(0, 9999)
        self._keep_count_spin.setValue(5)
        self._delete_except_button = QPushButton("Delete All Except Last N")
        self._delete_except_button.clicked.connect(self._on_delete_except_latest_clicked)

        except_row = QHBoxLayout()
        except_row.addWidget(QLabel("Keep the most recent"))
        except_row.addWidget(self._keep_count_spin)
        except_row.addWidget(QLabel("session(s):"))
        except_row.addWidget(self._delete_except_button)
        except_row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Check the sessions you want to permanently delete:"))
        layout.addWidget(self._list, stretch=1)
        layout.addWidget(self._delete_selected_button)
        layout.addLayout(except_row)

    def checked_session_ids(self) -> list[int]:
        """The session_ids currently checked - used both by the real
        button click and directly by tests, so the checkbox-reading logic
        itself is covered without needing to click through a QMessageBox
        confirmation."""
        return [
            self._list.item(i).data(Qt.UserRole)
            for i in range(self._list.count())
            if self._list.item(i).checkState() == Qt.Checked
        ]

    def _on_delete_selected_clicked(self) -> None:
        session_ids = self.checked_session_ids()
        if not session_ids:
            QMessageBox.information(self, "Manage Sessions", "No sessions are checked.")
            return
        confirmed = QMessageBox.question(
            self,
            "Delete Sessions",
            f"Permanently delete {len(session_ids)} session(s) and all their "
            "recorded data? This cannot be undone.",
        )
        if confirmed != QMessageBox.StandardButton.Yes:
            return
        self.delete_selected_requested.emit(session_ids)
        self.accept()

    def _on_delete_except_latest_clicked(self) -> None:
        keep_count = self._keep_count_spin.value()
        confirmed = QMessageBox.question(
            self,
            "Delete Sessions",
            f"Permanently delete every session except the {keep_count} most "
            "recently started? This cannot be undone.",
        )
        if confirmed != QMessageBox.StandardButton.Yes:
            return
        self.delete_except_latest_requested.emit(keep_count)
        self.accept()
