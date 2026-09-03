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
from PySide6.QtWidgets import QLabel, QSizePolicy, QVBoxLayout, QWidget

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

        Explicitly sized to this container's current geometry right after
        embedding (session 16) rather than trusting createWindowContainer's
        automatic resize alone to reach a raw fromWinId()-wrapped foreign
        window promptly - see window_embed.resize_window's docstring for
        why (this was the actual cause behind a real "the embedded view
        looks squeezed" report). setMinimumSize(0, 0) on the container
        matters too: Qt's window container otherwise inherits a minimum
        size hint from the wrapped native window's own reported minimum,
        which could otherwise stop this widget from ever shrinking back
        down (or being sized smaller than FlightGear's own launch
        --geometry) when the layout wants to."""
        self.clear()
        window_embed.strip_window_decorations(hwnd)
        qwindow = QWindow.fromWinId(hwnd)
        container = QWidget.createWindowContainer(qwindow, self)
        container.setMinimumSize(0, 0)
        container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._placeholder.hide()
        self._layout.addWidget(container)
        self._hwnd = hwnd
        self._container = container
        window_embed.resize_window(hwnd, self.width(), self.height())
        self.activate()

    def clear(self) -> None:
        if self._container is not None:
            if self._hwnd is not None:
                window_embed.recover_cursor_from_embedded_window(self._hwnd)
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

    def deactivate(self) -> None:
        """Real live bug fix (see window_embed.recover_cursor_from_embedded_
        window's own docstring for the full mechanism): called whenever
        this pane STOPS being the visible one (main_window.py's Map/
        FlightGear View toggle handler, the mirror image of activate()
        above) so a stray mouse capture or hidden cursor left behind by
        FlightGear's own click-drag "look around" feature doesn't follow
        the user out into the rest of FlightCore's UI."""
        if self._hwnd is not None:
            window_embed.recover_cursor_from_embedded_window(self._hwnd)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.activate()

    def resizeEvent(self, event) -> None:
        """Keeps the embedded foreign window's actual size in sync with
        this container's - see set_render_window's docstring for why this
        can't just be left to createWindowContainer's own automatic resize
        forwarding. Runs on every resize (window maximized, the Map/
        FlightGear View toggle swapping which stack page is visible and
        therefore sized, the user resizing FlightCore's own window, ...),
        not just once at embed time."""
        super().resizeEvent(event)
        if self._hwnd is not None:
            window_embed.resize_window(self._hwnd, self.width(), self.height())
