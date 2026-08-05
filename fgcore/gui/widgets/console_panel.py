"""In-app console: shows Python logging output, uncaught exceptions, and
anything printed to stdout/stderr, so errors are visible from inside the
GUI without needing a separate terminal window.

install_as_global_sink() redirects sys.stdout/sys.stderr, adds a logging
handler to the root logger, and installs a sys.excepthook - call it once,
early, from MainWindow.__init__.
"""

import logging
import sys
from typing import TextIO

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

_MAX_LINES = 5000


class _LogRelay(QObject):
    """Qt signal bridge: logging calls and stdout/stderr writes can happen
    on any thread (worker QThreads write to the log too), but QPlainTextEdit
    may only be touched from the GUI thread. Emitting a signal here and
    appending in a connected slot marshals the text onto the GUI thread via
    Qt's automatic cross-thread queued connection."""

    line_written = Signal(str)


class _QtLogHandler(logging.Handler):
    def __init__(self, relay: _LogRelay):
        super().__init__()
        self._relay = relay

    def emit(self, record: logging.LogRecord) -> None:
        self._relay.line_written.emit(self.format(record))


class _StreamTee:
    """Mirrors writes to the real stream (so a terminal, if any, still sees
    them) and to the console panel via the relay."""

    def __init__(self, real_stream: TextIO, relay: _LogRelay):
        self._real_stream = real_stream
        self._relay = relay

    def write(self, text: str) -> int:
        if text.strip():
            self._relay.line_written.emit(text.rstrip("\n"))
        return self._real_stream.write(text)

    def flush(self) -> None:
        self._real_stream.flush()

    def isatty(self) -> bool:
        return False


class ConsolePanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._relay = _LogRelay()
        self._relay.line_written.connect(self._append)

        self._text = QPlainTextEdit()
        self._text.setReadOnly(True)
        self._text.setMaximumBlockCount(_MAX_LINES)
        self._text.setObjectName("consoleOutput")

        clear_button = QPushButton("Clear")
        clear_button.clicked.connect(self._text.clear)

        toolbar = QHBoxLayout()
        toolbar.addWidget(QLabel("Application log - captures errors, status messages, and console output."))
        toolbar.addStretch(1)
        toolbar.addWidget(clear_button)

        layout = QVBoxLayout(self)
        layout.addLayout(toolbar)
        layout.addWidget(self._text)

    def install_as_global_sink(self) -> None:
        """Redirects stdout/stderr and the root logger here, and catches
        uncaught exceptions that would otherwise only print to a terminal."""
        if sys.stdout is not None:
            sys.stdout = _StreamTee(sys.stdout, self._relay)
        if sys.stderr is not None:
            sys.stderr = _StreamTee(sys.stderr, self._relay)

        handler = _QtLogHandler(self._relay)
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(name)s: %(message)s", "%H:%M:%S"))
        root_logger = logging.getLogger()
        root_logger.addHandler(handler)
        root_logger.setLevel(logging.INFO)

        previous_hook = sys.excepthook

        def _hook(exc_type, exc_value, exc_tb) -> None:
            logging.getLogger("uncaught").error("Uncaught exception", exc_info=(exc_type, exc_value, exc_tb))
            previous_hook(exc_type, exc_value, exc_tb)

        sys.excepthook = _hook

    def log(self, message: str) -> None:
        """Direct append, for callers that don't want to go through logging."""
        self._relay.line_written.emit(message)

    def _append(self, text: str) -> None:
        self._text.appendPlainText(text)
