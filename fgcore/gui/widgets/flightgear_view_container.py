"""Embeds FlightGear's own render window inside FlightCore, once
FlightGearLauncher locates it (see fgcore/launcher/window_embed.py's
docstring for the underlying Win32 mechanism).

Shows a placeholder until a window is actually embedded; clear() puts the
placeholder back if FlightGear stops or crashes, so a stale embedded
region pointing at a dead window doesn't linger on screen.
"""

import sys
from ctypes import wintypes

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QWindow
from PySide6.QtWidgets import QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from fgcore.gui.icons import icon
from fgcore.launcher import window_embed

_PLACEHOLDER_TEXT = "FlightGear isn't running."

# Win32 messages: a child window (here FlightGear's embedded render window)
# sends WM_PARENTNOTIFY to its parent when the user presses a mouse button
# inside it, with the button message in the low word of wParam.
_WM_PARENTNOTIFY = 0x0210
_MOUSE_PRESS_MESSAGES = frozenset({0x0201, 0x0204, 0x0207})  # WM_L/R/MBUTTONDOWN


def is_child_mouse_press(message: int, wparam: int) -> bool:
    """True for a WM_PARENTNOTIFY announcing a left, right or middle button
    press inside a child window (the button message is wParam's low word)."""
    return message == _WM_PARENTNOTIFY and (wparam & 0xFFFF) in _MOUSE_PRESS_MESSAGES


class FlightGearViewContainer(QWidget):
    # Emitted when the placeholder's Launch FlightGear button is clicked;
    # MainWindow connects it to its own launch handler.
    launch_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hwnd: int | None = None
        self._container: QWidget | None = None
        # True from activate() until deactivate()/clear(): FlightGear has
        # been handed the keyboard and may hold a mouse capture.
        self._active = False

        # The placeholder is a small centred column: the launch icon, a
        # one-line message and a primary Launch FlightGear button. It stays
        # in the layout, hidden, while a FlightGear window is embedded.
        self._placeholder = QWidget()
        self._placeholder.setObjectName("fgPlaceholder")
        icon_label = QLabel()
        icon_label.setPixmap(icon("launch").pixmap(48, 48))
        icon_label.setAlignment(Qt.AlignCenter)
        message_label = QLabel(_PLACEHOLDER_TEXT)
        message_label.setAlignment(Qt.AlignCenter)
        self._launch_button = QPushButton("Launch FlightGear")
        self._launch_button.setObjectName("primaryButton")
        self._launch_button.setToolTip("Launch FlightGear")
        self._launch_button.clicked.connect(self.launch_requested)
        placeholder_layout = QVBoxLayout(self._placeholder)
        placeholder_layout.setSpacing(8)
        placeholder_layout.addStretch(1)
        placeholder_layout.addWidget(icon_label)
        placeholder_layout.addWidget(message_label)
        placeholder_layout.addWidget(self._launch_button, alignment=Qt.AlignCenter)
        placeholder_layout.addStretch(1)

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
        embedding rather than trusting createWindowContainer's automatic
        resize alone to reach a raw fromWinId()-wrapped foreign window
        promptly - see window_embed.resize_window's docstring for why.
        setMinimumSize(0, 0) on the container matters too: Qt's window
        container otherwise inherits a minimum size hint from the wrapped
        native window's own reported minimum, which could otherwise stop
        this widget from ever shrinking back down (or being sized smaller
        than FlightGear's own launch --geometry) when the layout wants
        to."""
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
        # Only take the keyboard when the FlightGear tab is showing; otherwise
        # the dock coming into view (MainWindow._on_flightgear_dock_visibility) activates.
        # A dock behind another tab still counts as visible to Qt (it is
        # only moved out of sight), so the visible region decides.
        if not self.visibleRegion().isEmpty():
            self.activate()

    def set_launch_enabled(self, enabled: bool) -> None:
        """Enables the placeholder's Launch button; MainWindow disables it
        while FlightGear is starting or running."""
        self._launch_button.setEnabled(enabled)
        self._launch_button.setToolTip("Launch FlightGear" if enabled else "Launch FlightGear - FlightGear is already starting or running")

    @property
    def is_active(self) -> bool:
        """True while FlightGear has been given the keyboard (activate())
        and not yet released (deactivate())."""
        return self._active

    def clear(self) -> None:
        self._active = False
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
        both right after embedding, whenever the FlightGear tab is shown again (see
        MainWindow._on_flightgear_dock_visibility) and when the user presses a mouse
        button inside the embedded window (see nativeEvent)."""
        if self._hwnd is not None:
            self._active = True
            window_embed.set_window_focus(self._hwnd)

    def deactivate(self) -> None:
        """Called when the FlightGear tab is left or keyboard focus moves to another
        FlightCore widget (MainWindow._on_app_focus_changed, the mirror
        image of activate() above) so a stray mouse capture or hidden
        cursor left behind by FlightGear's own click-drag "look around"
        feature doesn't follow the user out into the rest of FlightCore's
        UI. See window_embed.recover_cursor_from_embedded_window's
        docstring for the full mechanism."""
        self._active = False
        if self._hwnd is not None:
            window_embed.recover_cursor_from_embedded_window(self._hwnd)

    def nativeEvent(self, event_type, message):
        """Hands the embedded window the keyboard when the user clicks in
        it. Qt's focus system can't see a foreign child window, but Windows
        sends this widget's window a WM_PARENTNOTIFY for every mouse press
        inside the child; a left, right or middle press calls activate().
        Always returns (False, 0) so Qt keeps processing the message.
        Windows only: other platforms never embed."""
        if sys.platform == "win32" and self._hwnd is not None and bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if is_child_mouse_press(msg.message, msg.wParam):
                self.activate()
        return False, 0

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.activate()

    def resizeEvent(self, event) -> None:
        """Keeps the embedded foreign window's actual size in sync with
        this container's - see set_render_window's docstring for why this
        can't just be left to createWindowContainer's own automatic resize
        forwarding. Runs on every resize (window maximized, the
        switching to the FlightGear tab, the user resizing FlightCore's own window, ...),
        not just once at embed time."""
        super().resizeEvent(event)
        if self._hwnd is not None:
            window_embed.resize_window(self._hwnd, self.width(), self.height())
