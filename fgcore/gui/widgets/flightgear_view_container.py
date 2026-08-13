"""Embeds FlightGear's own render window inside FlightCore, once
FlightGearLauncher locates it (fgcore/launcher/window_embed.py - see that
module's docstring for the underlying Win32 mechanism, and why the "not
possible" conclusion from an earlier session's research didn't hold up on
closer investigation).

Shows a placeholder until a window is actually embedded; clear() puts the
placeholder back if FlightGear stops or crashes, so a stale embedded
region pointing at a dead window doesn't linger on screen.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from fgcore.launcher import window_embed

_PLACEHOLDER_TEXT = 'FlightGear is not running.\nClick "Launch FlightGear" above to see its view here.'


class FlightGearViewContainer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._hwnd: int | None = None
        self._container: QWidget | None = None

        self._placeholder = QLabel(_PLACEHOLDER_TEXT)
        self._placeholder.setAlignment(Qt.AlignCenter)
        self._placeholder.setWordWrap(True)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.addWidget(self._placeholder)

    @property
    def is_embedded(self) -> bool:
        return self._hwnd is not None

    def set_render_window(self, hwnd: int) -> None:
        """Wraps FlightGear's real render window (found by
        window_embed.find_flightgear_render_window) as a QWindow and drops
        it into this widget's layout via createWindowContainer - Qt's
        documented mechanism for embedding "windows created outside of Qt,
        either manually using native code or via some other framework",
        which is exactly what FlightGear's OpenSceneGraph-owned window is.
        """
        self.clear()
        window_embed.strip_window_decorations(hwnd)
        qwindow = QWindow.fromWinId(hwnd)
        container = QWidget.createWindowContainer(qwindow, self)
        self._placeholder.hide()
        self._layout.addWidget(container)
        self._hwnd = hwnd
        self._container = container
        self.activate()

    def clear(self) -> None:
        if self._container is not None:
            self._layout.removeWidget(self._container)
            self._container.setParent(None)
            self._container.deleteLater()
            self._container = None
        self._hwnd = None
        self._placeholder.show()

    def activate(self) -> None:
        """Forwards keyboard focus to the embedded window - Qt's own focus
        system can't reach a foreign HWND on its own (the documented
        VLC-in-Qt embedding failure mode), so this needs an explicit call
        both right after embedding and whenever this pane becomes the
        visible one (see main_window.py's Map/FlightGear View toggle
        handler)."""
        if self._hwnd is not None:
            window_embed.set_window_focus(self._hwnd)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.activate()
