"""The 3D View frame's contents (sub-project E1, spec section 8): a
toolbar over either a message page or the viewer's embedded window.

The toolbar holds the layer toggles (Beams, Access, the Rings choice,
Trails, Routes, Labels, Edit), the camera buttons (Follow SUT, Look at
selected), Pop out/Dock and Full screen, and a status label on the
right. The message page shows "Starting 3D View…", a failure with a
Restart button, or "open in its own window". The embedded page wraps the
viewer's window exactly the way the FlightGear view does (see
fgcore/gui/widgets/flightgear_view_container.py and
fgcore/launcher/window_embed.py): its decorations are stripped, it is
wrapped with QWindow.fromWinId + QWidget.createWindowContainer, resized
by hand on every resize, and handed the keyboard when the user clicks in
it.

The panel only shows things and emits signals; View3DController decides
what they mean."""

import ctypes
import sys
from ctypes import wintypes

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QWindow
from PySide6.QtWidgets import (QComboBox, QLabel, QPushButton, QSizePolicy, QStackedLayout, QToolBar,
                               QVBoxLayout, QWidget)

from fgcore.gui.widgets.flightgear_view_container import is_child_mouse_press
from fgcore.launcher import window_embed
from fgcore.view3d.scene_feed import DEFAULT_LAYERS

STARTING_TEXT = "Starting 3D View…"
NOT_BUILT_TEXT = ("The 3D viewer (viewer3d/bin/fc3d.exe) isn't built yet. Build it with viewer3d/build.sh from "
                  "the C++ DevKit, or install FlightCore with its setup program, then press Restart.")
STANDALONE_TEXT = "3D View is open in its own window."

# The on/off layer toggles in toolbar order: (layers key, button text,
# tooltip). Rings is a three-way choice and has its own combo box.
_TOGGLES = (
    ("beams", "Beams", "Radar beams and sensor fields of view as translucent volumes"),
    ("access", "Access", "A line from each platform sensor to the SUT: green when it detects, red when not, "
                         "with its Pd"),
    ("access_reasons", "Reasons", "Colour each access line by why it is blocked: red terrain (with an x at the ridge), "
                                  "magenta own body, grey range, amber sector or field of view"),
    ("cut_beams", "Cut beams", "Cut beam volumes where terrain or the platform's own body blocks them"),
    ("fence", "Fence", "Each ground emitter's terrain horizon as a translucent surface (STK's Az-El mask)"),
    ("viewshed", "Viewshed", "Tint the ground by how many chosen emitters see a target there "
                             "(green 1, yellow 2, cyan 3+, dark red none). Choose emitters in their Properties"),
    ("trails", "Trails", "The path the SUT and each aircraft flew in the last 5 minutes"),
    ("routes", "Routes", "The planned routes of the SUT and the airborne emitters"),
    ("contours", "Contours", "Each object's extra range rings (its 2D/3D Graphics > Range Contours)"),
    ("labels", "Labels", "Each object's name above it"),
    ("edit", "Edit", "Drag a ground or sea emitter to move it; drag the ring around it to turn it. "
                     "The change goes to its Properties like an Apply"),
)
# The Rings combo's entries: (shown text, layers value).
_RING_CHOICES = (("Rings: Off", "off"), ("Rings: Ring", "ring"), ("Rings: Dome", "dome"))

_GA_ROOT = 2  # GetAncestor: the top-level window at the root of the parent chain
if sys.platform == "win32":
    _user32 = ctypes.windll.user32
    _user32.GetAncestor.restype = wintypes.HWND
    _user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.IsWindow.argtypes = [wintypes.HWND]


def is_window(hwnd: int) -> bool:
    """True when hwnd names an existing window (Win32 IsWindow). Always
    False off Windows, where nothing is embedded."""
    return sys.platform == "win32" and bool(_user32.IsWindow(wintypes.HWND(hwnd)))


def window_root(hwnd: int) -> int:
    """The top-level window hwnd currently sits in (GetAncestor with
    GA_ROOT): FlightCore's main window or the popped-out 3D View window
    when embedding worked, hwnd itself when it is still a top-level
    window of its own. 0 when hwnd is not a window or off Windows."""
    if not is_window(hwnd):
        return 0
    return int(_user32.GetAncestor(wintypes.HWND(hwnd), _GA_ROOT) or 0)


class _EmbedHost(QWidget):
    """Holds the viewer's foreign window: the FlightGear view container's
    embedding steps without its placeholder."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.hwnd: int | None = None
        self._container: QWidget | None = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

    def set_window(self, hwnd: int) -> None:
        """Strips hwnd's title bar and borders, wraps it as a QWindow and
        puts that in a window container filling this widget, sized to it
        right away, then gives it the keyboard."""
        self.clear()
        window_embed.strip_window_decorations(hwnd)
        container = QWidget.createWindowContainer(QWindow.fromWinId(hwnd), self)
        container.setMinimumSize(0, 0)
        container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._layout.addWidget(container)
        self.hwnd = hwnd
        self._container = container
        window_embed.resize_window(hwnd, self.width(), self.height())
        window_embed.set_window_focus(hwnd)

    def clear(self) -> None:
        """Takes the container out (the viewer's window goes with it) and
        gives back the mouse cursor the viewer may hold."""
        if self._container is not None:
            if self.hwnd is not None:
                window_embed.recover_cursor_from_embedded_window(self.hwnd)
            self._layout.removeWidget(self._container)
            self._container.setParent(None)
            self._container.deleteLater()
            self._container = None
        self.hwnd = None

    def nativeEvent(self, event_type, message):
        """A mouse press inside the viewer's window (WM_PARENTNOTIFY) gives
        it the keyboard, since Qt's own focus can't reach a foreign
        window. Always lets Qt go on processing the message."""
        if sys.platform == "win32" and self.hwnd is not None and bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if is_child_mouse_press(msg.message, msg.wParam):
                window_embed.set_window_focus(self.hwnd)
        return False, 0

    def resizeEvent(self, event) -> None:
        """Keeps the foreign window's size equal to this widget's (the
        window container alone does not resize it promptly; see
        window_embed.resize_window)."""
        super().resizeEvent(event)
        if self.hwnd is not None:
            window_embed.resize_window(self.hwnd, self.width(), self.height())


class View3DPanel(QWidget):
    """The 3D View's content: a toolbar (layer toggles, Rings choice, Follow
    SUT, Look at selected, Pop out, Full screen) above a stacked area that
    shows either a message page (starting, failure, standalone; with an
    optional Restart button) or the embedded viewer window. It only emits
    signals for what the user asked and shows what it is told;
    View3DController decides what each one does."""
    # Every toggle change: the whole layers dict (DEFAULT_LAYERS' keys).
    layers_changed = Signal(dict)
    # A camera message to send as it is, e.g. {"mode": "follow_sut"}.
    camera_requested = Signal(dict)
    # Look at selected was pressed; the controller knows the selection.
    look_at_requested = Signal()
    # Pop out/Dock was pressed.
    pop_out_toggled = Signal()
    # F11 or the Full screen button.
    full_screen_requested = Signal()
    # Esc: leave full screen.
    leave_full_screen_requested = Signal()
    # Restart on the message page.
    restart_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("view3dPanel")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # The toolbar: one checkable action per toggle, the Rings combo
        # after Access, then the camera, frame and status parts.
        self._toolbar = QToolBar("3D View")
        self._toggles = {}
        for key, text, tip in _TOGGLES:
            action = self._toolbar.addAction(text)
            action.setCheckable(True)
            action.setToolTip(tip)
            action.toggled.connect(self._emit_layers)
            self._toggles[key] = action
            if key == "access":
                self._rings = QComboBox()
                self._rings.setToolTip("Range rings: off, a ring at each emitter's range, or a dome")
                for label, value in _RING_CHOICES:
                    self._rings.addItem(label, value)
                self._rings.currentIndexChanged.connect(self._emit_layers)
                self._toolbar.addWidget(self._rings)
        self._toolbar.addSeparator()
        follow = self._toolbar.addAction("Follow SUT")
        follow.setToolTip("Put the camera about 3 km behind the SUT, looking along its heading, and keep following it as it turns")
        follow.triggered.connect(lambda: self.camera_requested.emit({"mode": "follow_sut"}))
        look = self._toolbar.addAction("Look at selected")
        look.setToolTip("Turn the camera to the object selected on the map or in the Object Browser")
        look.triggered.connect(self.look_at_requested.emit)
        self._toolbar.addSeparator()
        self._pop_action = self._toolbar.addAction("Pop out")
        self._pop_action.triggered.connect(self.pop_out_toggled.emit)
        full = self._toolbar.addAction("Full screen")
        full.setToolTip("Full screen (F11); Esc leaves it")
        full.triggered.connect(self.full_screen_requested.emit)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._toolbar.addWidget(spacer)
        self._status = QLabel("")
        self._status.setObjectName("view3dStatus")
        self._toolbar.addWidget(self._status)
        layout.addWidget(self._toolbar)

        # Page 0: a centred message with an optional Restart button.
        # Page 1: the embedded viewer window.
        self._stack = QStackedLayout()
        message_page = QWidget()
        message_layout = QVBoxLayout(message_page)
        message_layout.addStretch(1)
        self._message = QLabel(STARTING_TEXT)
        self._message.setAlignment(Qt.AlignCenter)
        self._message.setWordWrap(True)
        message_layout.addWidget(self._message)
        self._restart = QPushButton("Restart")
        self._restart.setToolTip("Start the 3D viewer again")
        self._restart.clicked.connect(self.restart_requested.emit)
        message_layout.addWidget(self._restart, 0, Qt.AlignHCenter)
        message_layout.addStretch(1)
        self._host = _EmbedHost()
        self._stack.addWidget(message_page)
        self._stack.addWidget(self._host)
        layout.addLayout(self._stack, 1)

        # F11 and Esc from anywhere inside the panel, docked or popped out.
        for key, signal in ((Qt.Key_F11, self.full_screen_requested), (Qt.Key_Escape,
                                                                       self.leave_full_screen_requested)):
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(signal.emit)

        self.set_layers(DEFAULT_LAYERS)
        self.set_popped_out(False)
        self.show_message(STARTING_TEXT)

    # --- layers -----------------------------------------------------------

    def layers(self) -> dict:
        """The toolbar's current layer toggles, with DEFAULT_LAYERS' keys."""
        layers = {key: action.isChecked() for key, action in self._toggles.items()}
        layers["rings"] = self._rings.currentData()
        return layers

    def toggle_actions(self) -> list[tuple[str, object]]:
        """[(label, checkable QAction), ...] for every toolbar toggle but
        Edit: the 3D Global Attributes page mirrors these (group D2)."""
        return [(action.text(), action) for key, action in self._toggles.items() if key != "edit"]

    def rings_combo(self) -> QComboBox:
        """The toolbar's Rings combo (the 3D Global Attributes page mirrors it)."""
        return self._rings

    def set_layers(self, layers: dict) -> None:
        """Shows these toggles (missing keys keep their default) without
        emitting layers_changed."""
        merged = {**DEFAULT_LAYERS, **layers}
        for key, action in self._toggles.items():
            action.blockSignals(True)
            action.setChecked(bool(merged[key]))
            action.blockSignals(False)
        index = self._rings.findData(merged["rings"])
        self._rings.blockSignals(True)
        self._rings.setCurrentIndex(index if index >= 0 else 0)
        self._rings.blockSignals(False)

    def _emit_layers(self, *_args) -> None:
        """A toggle or the Rings choice changed: clears the status note and
        emits layers_changed with every toggle's current value."""
        self.set_status("")
        self.layers_changed.emit(self.layers())

    # --- pages and status -------------------------------------------------

    def show_message(self, text: str, restart: bool = False) -> None:
        """Shows the message page with text, and the Restart button when
        restart is True."""
        self._message.setText(text)
        self._restart.setVisible(restart)
        self._stack.setCurrentIndex(0)

    def message_text(self) -> str:
        """The message page's text (for the checks)."""
        return self._message.text()

    def restart_visible(self) -> bool:
        """True when the Restart button is offered (for the checks)."""
        return not self._restart.isHidden()

    def set_status(self, text: str) -> None:
        """A short note at the toolbar's right end ('' clears it)."""
        self._status.setText(text)

    def status_text(self) -> str:
        """The toolbar status note's current text."""
        return self._status.text()

    def set_popped_out(self, popped_out: bool) -> None:
        """Pop out/Dock shows what pressing it will do."""
        self._pop_action.setText("Dock" if popped_out else "Pop out")
        self._pop_action.setToolTip("Put the 3D View back in the main window" if popped_out
                                    else "Move the 3D View to a window of its own")

    # --- embedding --------------------------------------------------------

    @property
    def hwnd(self) -> int | None:
        """The embedded viewer window, or None."""
        return self._host.hwnd

    def embed(self, hwnd: int) -> bool:
        """Embeds the viewer's window and shows it. False, with nothing
        changed, when hwnd is not a window."""
        if not is_window(hwnd):
            return False
        self._host.set_window(hwnd)
        self._stack.setCurrentIndex(1)
        return True

    def release(self) -> None:
        """Takes the viewer's window out (it stopped, or it now has its own
        window). The caller shows a message next."""
        self._host.clear()
