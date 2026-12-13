"""The Link Budget window (C3a, docs/superpowers/specs/2026-12-12-comm-
links-jamming-c3-design.md section 3.5): one receiver's link budget,
term by term and hop by hop, as read-only monospace text
(fgcore.comms.report.link_budget_text), with a Copy button that puts
the same text on the clipboard. A separate top-level, non-modal window,
so it never covers the embedded FlightGear view. MainWindow refreshes
it every tick. Styling comes only from theme.qss."""

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget


class LinkBudgetWindow(QWidget):
    """title: the window title, or a function returning it (read again on
    every refresh, so a title that names a receiver follows its renames).
    text_fn() returns the budget text to
    show now; refresh() re-reads it (MainWindow connects its
    comm_links_updated and attachments_changed signals to refresh, a
    method of this widget, so Qt drops those connections when the
    window is deleted). Closing the window deletes it."""

    def __init__(self, title: str | Callable[[], str], text_fn: Callable[[], str], parent=None):
        super().__init__(parent, Qt.Window)
        self._title = title if callable(title) else (lambda: title)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self._text_fn = text_fn
        self._view = QPlainTextEdit()
        self._view.setReadOnly(True)
        self._view.setLineWrapMode(QPlainTextEdit.NoWrap)
        self._view.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.copy_button = QPushButton("Copy")
        self.copy_button.setToolTip("Copy the whole budget to the clipboard as plain text.")
        self.copy_button.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.text()))
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.copy_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self._view, stretch=1)
        layout.addLayout(buttons)
        self.resize(560, 640)
        self.refresh()

    def refresh(self) -> None:
        """Shows the current title and text_fn()'s text. Unchanged text is
        not set again, so the scroll position and any selection survive a
        tick."""
        self.setWindowTitle(self._title())
        text = self._text_fn()
        if text != self._view.toPlainText():
            self._view.setPlainText(text)

    def text(self) -> str:
        """The text shown now."""
        return self._view.toPlainText()
