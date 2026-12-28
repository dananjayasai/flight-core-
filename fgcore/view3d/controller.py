"""Runs the 3D View (sub-project E1, spec sections 5 and 8).

View3DController owns the three parts FlightCore has:
- ViewerLink (link.py), which starts fc3d.exe and carries the messages;
- View3DPanel (panel.py), the toolbar and the embedded viewer window;
- the frame the panel sits in: a dock in the main window, or a plain
  top-level window after Pop out. Never a floating QDockWidget: Qt
  overrides a floating dock's window flags (session 78).

It feeds the viewer from its host (MainWindow; see the host contract in
docs/superpowers/plans/2026-12-16-osgearth-3d-view-e1.md, Task 9):
- a state message every 100 ms while the view is visible;
- the scene every 500 ms, sent only when its text changed, plus at once
  after ready, a toolbar change or an edit;
- visible true/false when the frame is shown, hidden or minimised.

It acts on what the viewer sends: selected (selects that marker in
FlightCore), edit (applied like a Properties Apply, or refused with a
note), key (F11 and Esc), camera_pose (kept and saved), and the four
terrain tool messages (terrain_gesture, terrain_select, terrain_move,
terrain_key: the same edits as the 2D map, refused with a note when bad).
The Terrain Editor's state goes the other way as terrain_ui (send_terrain_ui).

The frame state (docked or popped out, full screen, window geometry,
toggles, last camera) is saved in the settings store whenever the 3D
View closes or FlightCore quits, and restored by open()."""

import logging
import math
from pathlib import Path

from PySide6.QtCore import QByteArray, QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QDockWidget, QVBoxLayout, QWidget

from fgcore.view3d.link import ViewerLink
from fgcore.view3d.panel import NOT_BUILT_TEXT, STANDALONE_TEXT, STARTING_TEXT, View3DPanel, window_root
from fgcore.view3d.scene_feed import EditRejected, scene_text, terrain_changed_area, validate_terrain_message

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
# The built viewer; the installer ships it at the same place under the app
# folder, so this path works in the repository and in an installed copy.
VIEWER_EXE = REPO_ROOT / "viewer3d" / "bin" / "fc3d.exe"
STATE_INTERVAL_MS = 100
SCENE_INTERVAL_MS = 500
EMBED_CHECK_MS = 1000
_DEFAULT_WINDOW_SIZE = (1280, 800)
_CAMERA_KEYS = ("lat", "lon", "alt_m", "heading_deg", "pitch_deg", "range_m")
# The viewer's terrain tool messages and the host call that applies each.
_TERRAIN_CALLS = {"terrain_gesture": "view3d_terrain_gesture", "terrain_select": "view3d_terrain_select",
                  "terrain_move": "view3d_terrain_move", "terrain_key": "view3d_terrain_key"}


class _View3DDock(QDockWidget):
    """The docked frame: movable and closable, not floatable. Emits
    closed when the user closes it."""
    closed = Signal()

    def __init__(self, parent):
        """Creates the dock titled "3D View" under parent, named so its
        place can be saved, with only the movable and closable features
        (no floatable: see the module docstring)."""
        super().__init__("3D View", parent)
        self.setObjectName("view3dDock")
        self.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable)

    def closeEvent(self, event) -> None:
        """Lets Qt close the dock, then emits closed so the controller
        closes the 3D View (hiding or moving the dock never gets here)."""
        super().closeEvent(event)
        self.closed.emit()


class _View3DWindow(QWidget):
    """The popped-out frame: a plain top-level window with the normal
    minimise, maximise and close buttons and its own taskbar button.
    Emits closed when the user closes it."""
    closed = Signal()

    def __init__(self):
        """Creates the hidden top-level window "FlightCore 3D View" with a
        zero-margin vertical layout that holds the panel."""
        super().__init__(None, Qt.Window)
        self.setWindowTitle("FlightCore 3D View")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)

    def hold(self, panel: QWidget) -> None:
        """Moves panel into this window (out of the dock if it was there)."""
        self._layout.addWidget(panel)

    def closeEvent(self, event) -> None:
        """Lets Qt close the window, then emits closed so the controller
        closes the 3D View (hiding it for a re-dock never gets here)."""
        super().closeEvent(event)
        self.closed.emit()


class View3DController(QObject):
    """Owns one 3D View: the viewer process link, the panel and its dock or
    window frame. open() and close() show and hide it; while it is open two
    timers send the host's state (100 ms) and scene (500 ms, only when it
    changed) to the viewer, and _on_message turns the viewer's messages
    (select, edit, key, camera_pose) into host calls. The frame state is
    saved to the settings store on close and restored on open."""

    def __init__(self, host, settings_store, command: list[str] | None = None, log_path: Path | None = None,
                 data_root: Path = REPO_ROOT, dted_dir: Path | None = None, env: dict | None = None, parent=None,
                 dock_host=None):
        """host: the QMainWindow that answers the view3d_* calls, and docks
        the frame unless dock_host is given. dock_host: the QMainWindow
        the dock goes in (MainWindow passes its centre view area, so the 3D
        View docks beside the 2D Map). command: how to start the viewer (default
        VIEWER_EXE; the checks pass the fake viewer). log_path: the
        viewer's --log file, also named in the failure messages."""
        super().__init__(parent)
        self._host = host
        self._dock_host = dock_host if dock_host is not None else host
        self._settings = settings_store
        self._command = command
        self._log_path = Path(log_path) if log_path else REPO_ROOT / "fc3d.log"
        self._data_root = Path(data_root)
        self._dted_dir = Path(dted_dir) if dted_dir else self._data_root / "terrain_data" / "dted"

        # The saved state comes from the settings database, so every part is
        # type-checked: a wrong type falls back to its default (and is
        # logged) instead of raising out of MainWindow.__init__ or open().
        saved = settings_store.get_view3d_state()
        self._popped_out = bool(saved.get("popped_out", False))
        # Whether the 3D View was open when FlightCore last quit (True if
        # never saved): MainWindow opens it at start-up when it was.
        self.open_at_start = bool(saved.get("open", True))
        self._full_screen = bool(saved.get("full_screen", False))
        geometry = saved.get("geometry")
        if geometry is not None and not isinstance(geometry, str):
            logger.warning("3D View: ignoring saved window geometry %r (not text)", geometry)
            geometry = None
        self._geometry = geometry
        self._camera = self._valid_camera(saved.get("camera"))
        layers = saved.get("layers")
        if layers is not None and not isinstance(layers, dict):
            logger.warning("3D View: ignoring saved toggles %r (not a dict)", layers)
            layers = None

        self.panel = View3DPanel()
        self.panel.set_layers(layers or {})
        self.panel.set_popped_out(self._popped_out)
        self.panel.layers_changed.connect(lambda _layers: self._send_scene(force=True))
        self.panel.camera_requested.connect(self._send_camera)
        self.panel.look_at_requested.connect(self._look_at_selected)
        self.panel.pop_out_toggled.connect(self._toggle_pop_out)
        self.panel.full_screen_requested.connect(self._toggle_full_screen)
        self.panel.leave_full_screen_requested.connect(self._leave_full_screen)
        self.panel.restart_requested.connect(self._start)

        self._dock: _View3DDock | None = None
        self._window: _View3DWindow | None = None
        self._open = False
        self._closing = False
        self._standalone = False
        self._visible: bool | None = None
        self._last_scene: str | None = None
        self._last_masks: str | None = None
        self._last_terrain: dict | None = None  # the last terrain message sent (without "changed")
        self._last_terrain_ui: str | None = None  # the text of the last terrain_ui message sent
        # close() asked the viewer to quit and it has not ended yet; open()
        # during that time sets _restart_pending so the exited signal starts
        # a fresh viewer instead of leaving a dead frame.
        self._stop_pending = False
        self._restart_pending = False

        self.link = ViewerLink(command or [str(VIEWER_EXE)], env=env, parent=self)
        self.link.ready.connect(self._on_ready)
        self.link.message.connect(self._on_message)
        self.link.failed.connect(self._on_failed)
        self.link.stopped.connect(self._on_stopped)
        self.link.exited.connect(self._on_exited)

        self._state_timer = QTimer(self)
        self._state_timer.setInterval(STATE_INTERVAL_MS)
        self._state_timer.timeout.connect(self._tick_state)
        self._scene_timer = QTimer(self)
        self._scene_timer.setInterval(SCENE_INTERVAL_MS)
        self._scene_timer.timeout.connect(self._tick_scene)

    # --- opening and closing ---------------------------------------------

    @property
    def is_open(self) -> bool:
        """True from open() until the 3D View is closed."""
        return self._open

    def open(self) -> None:
        """View ▸ 3D View: shows the frame as it was last left (docked or
        popped out, size, full screen) and raises it, then starts the
        viewer unless it is already running."""
        self._open = True
        self._show_frame()
        if not self.link.running:
            self._start()
        elif self._stop_pending:
            # A close() is still waiting for the old viewer to end (up to
            # the quit grace period): start the new one when it has.
            self._restart_pending = True
            self.panel.show_message(STARTING_TEXT)

    def close(self) -> None:
        """Closes the 3D View: saves the frame state, hides the frame and
        asks the viewer to quit (it is killed by PID if still running
        after 3 s)."""
        if self._closing or not self._open:
            return
        self._closing = True
        self._save_state()
        self._open = False
        self._stop_feed()
        self._restart_pending = False
        self._stop_pending = self.link.running
        self.panel.release()
        # Leave the message page showing (release() only drops the embed
        # page), so a reopen before the viewer is up never shows a blank.
        self.panel.show_message(STARTING_TEXT)
        self.link.stop()
        for frame in (self._dock, self._window):
            if frame is not None:
                frame.hide()
        self._closing = False

    def shutdown(self) -> None:
        """FlightCore is quitting: saves the frame state if the 3D View is
        open, then quits the viewer and waits for it to end (or kills
        it), so no fc3d.exe is left running."""
        if self._open:
            self._save_state()
        self._open = False
        self._closing = True
        self._restart_pending = False
        self._stop_feed()
        self.panel.release()
        self.link.stop_blocking()
        if self._window is not None:
            self._window.hide()
            self._window.deleteLater()
            self._window = None

    def _save_state(self) -> None:
        """Writes the frame state to the settings store."""
        if self._window is not None:
            self._full_screen = self._window.isFullScreen()
            self._geometry = bytes(self._window.saveGeometry().toBase64()).decode("ascii")
        self._settings.set_view3d_state({
            # close() saves while _closing is set (the user closed the 3D
            # View: don't reopen it next time); shutdown() saves before.
            "open": self._open and not self._closing,
            "popped_out": self._popped_out, "full_screen": self._full_screen and self._popped_out,
            "geometry": self._geometry, "layers": self.panel.layers(), "camera": self._camera,
        })

    # --- frames -----------------------------------------------------------

    def dock(self) -> QDockWidget:
        """The docked frame (created now if needed), so MainWindow can place
        it beside the 2D Map and save its position with the view area."""
        return self._ensure_dock()

    def _ensure_dock(self) -> _View3DDock:
        """The docked frame, created on first use: a non-floatable dock
        added to the dock host's right dock area (not one of MainWindow's
        managed _docks, so Layout presets never touch it) and hidden until
        shown."""
        if self._dock is None:
            self._dock = _View3DDock(self._dock_host)
            self._dock_host.addDockWidget(Qt.RightDockWidgetArea, self._dock)
            self._dock.closed.connect(self._on_frame_closed)
            self._dock.hide()
        return self._dock

    def _ensure_window(self) -> _View3DWindow:
        """The popped-out frame, created on first use: a top-level window
        with the main window's icon, at the saved geometry or the default
        size."""
        if self._window is None:
            self._window = _View3DWindow()
            self._window.setWindowIcon(self._host.windowIcon())
            if self._geometry:
                self._window.restoreGeometry(QByteArray.fromBase64(self._geometry.encode("ascii")))
            else:
                self._window.resize(*_DEFAULT_WINDOW_SIZE)
            self._window.closed.connect(self._on_frame_closed)
        return self._window

    def _show_frame(self) -> None:
        """Puts the panel in the dock or the window (per _popped_out),
        shows and raises that frame and hides the other one. hide() never
        runs closeEvent, so moving the panel never closes the 3D View."""
        if self._popped_out:
            window = self._ensure_window()
            window.hold(self.panel)
            if self._dock is not None:
                self._dock.hide()
            if self._full_screen:
                window.showFullScreen()
            else:
                window.showNormal()
            window.raise_()
            window.activateWindow()
        else:
            dock = self._ensure_dock()
            dock.setWidget(self.panel)
            if self._window is not None:
                self._window.hide()
            dock.show()
            dock.raise_()
        self.panel.set_popped_out(self._popped_out)

    def _on_frame_closed(self) -> None:
        """The user closed the dock or the window (not a move)."""
        if not self._closing:
            self.close()

    def _toggle_pop_out(self) -> None:
        """Pop out/Dock: moves the panel to the other frame. The viewer
        keeps running; embedding is checked again after the move."""
        if self._popped_out and self._window is not None:
            self._full_screen = False
            if self._window.isFullScreen():
                self._window.showNormal()
            self._geometry = bytes(self._window.saveGeometry().toBase64()).decode("ascii")
        self._popped_out = not self._popped_out
        self._show_frame()
        if self.panel.hwnd is not None:
            QTimer.singleShot(EMBED_CHECK_MS, self._check_embed)

    def _toggle_full_screen(self) -> None:
        """F11 or Full screen: a docked view pops out first; the window
        then switches between full screen and normal."""
        if not self._popped_out:
            self._toggle_pop_out()
        window = self._ensure_window()
        if window.isFullScreen():
            window.showNormal()
        else:
            window.showFullScreen()
        self._full_screen = window.isFullScreen()

    def _leave_full_screen(self) -> None:
        """Esc: back to a normal window if full screen, else nothing."""
        if self._window is not None and self._window.isFullScreen():
            self._window.showNormal()
            self._full_screen = False

    # --- the viewer process ----------------------------------------------

    def _start(self) -> None:
        """Starts the viewer and shows "Starting 3D View…". A missing
        fc3d.exe (and no other command given) shows how to build it."""
        if self.link.running:
            # Restart pressed while the viewer that failed to start is still
            # being killed: start the new one as soon as it has exited.
            self._restart_pending = True
            self.panel.show_message(STARTING_TEXT)
            return
        self.panel.release()
        self._standalone = False
        self._visible = None
        self._last_scene = None
        self._last_masks = None
        self._last_terrain = None  # a restarted viewer needs everything again
        self._last_terrain_ui = None
        if self._command is None and not VIEWER_EXE.is_file():
            self.panel.show_message(NOT_BUILT_TEXT, restart=True)
            logger.warning("3D View: %s is missing", VIEWER_EXE)
            return
        self.panel.show_message(STARTING_TEXT)
        self.link.start(["--log", str(self._log_path), "--data-root", str(self._data_root),
                         "--dted-dir", str(self._dted_dir)])

    def _on_ready(self, hwnd: int) -> None:
        """The viewer is up: embed its window (or let it show its own),
        send the scene and the visibility, restore the saved camera and
        start the feed. The viewer sends ready paused and draws nothing until
        the visible message sent here (or by _go_standalone), so embedding
        never waits for a frame it is drawing, and its first frame already
        holds the scene."""
        if self.panel.embed(hwnd):
            QTimer.singleShot(EMBED_CHECK_MS, self._check_embed)
        else:
            self._go_standalone(f"window {hwnd} is not a window")
        # Each start-up message is sent on its own: one that raises while being
        # built is logged and the rest still go out (the scene timer resends
        # scene, masks and terrain_ui later, but nothing resends the terrain or
        # the saved camera). The viewer stays paused (and the pane blank) until
        # it gets the visible message, so that and the timers always follow.
        for what, send in (("scene", lambda: self._send_scene(force=True)),
                           ("masks", lambda: self._send_masks(force=True)),
                           ("terrain", self.send_terrain),
                           ("terrain_ui", lambda: self.send_terrain_ui(force=True)),
                           ("saved camera", self._send_saved_camera)):
            try:
                send()
            except Exception:
                logger.exception("3D View: sending the %s at start-up failed", what)
        self._update_visible(force=True)
        self._state_timer.start()
        self._scene_timer.start()

    def _send_saved_camera(self) -> None:
        """Sends the camera pose saved from the last session (if any), so the
        viewer opens where the user left it."""
        if self._camera is not None:
            self.link.send({"type": "camera", "mode": "pose", **self._camera})

    def _check_embed(self) -> None:
        """After ready or a move: the viewer's window must sit inside the
        panel's top-level window; if not, the viewer shows its own."""
        hwnd = self.panel.hwnd
        if hwnd is None or not self.link.is_ready:
            return
        if window_root(hwnd) != int(self.panel.window().winId()):
            self._go_standalone("its window did not move into FlightCore's")

    def _go_standalone(self, reason: str) -> None:
        """Embedding failed: drops the embed page, shows the "open in its
        own window" message, tells the viewer to show its own window
        (standalone) and marks the view always visible, since the frame
        can no longer tell whether the viewer is on screen."""
        logger.warning("3D View: embedding failed (%s); the viewer opens its own window", reason)
        self.panel.release()
        self.panel.show_message(STANDALONE_TEXT)
        self._standalone = True
        self.link.send({"type": "standalone"})
        self._update_visible(force=True)

    def _on_failed(self, reason: str) -> None:
        """The viewer never became ready: stops the feed and shows the
        reason, the log path and a Restart button on the message page."""
        self._stop_feed()
        self.panel.release()
        self.panel.show_message(f"3D View did not start: {reason} (see {self._log_path})", restart=True)
        logger.warning("3D View did not start: %s", reason)

    def _on_stopped(self, closed_by_user: bool) -> None:
        """The viewer ended without being asked. Exit 0 means the user
        closed its own (standalone) window: the 3D View closes. Anything
        else is a crash or a lost link: the frame offers Restart."""
        self._stop_feed()
        self.panel.release()
        if closed_by_user:
            self.close()
            return
        self.panel.show_message(f"3D View stopped (see {self._log_path})", restart=True)
        logger.warning("3D View stopped unexpectedly")

    def _on_exited(self) -> None:
        """The viewer process has ended (any reason). If View > 3D View was
        chosen while a close was still waiting for it, starts the new one."""
        self._stop_pending = False
        if self._restart_pending:
            self._restart_pending = False
            if self._open:
                self._start()

    @staticmethod
    def _valid_camera(camera) -> dict | None:
        """The six camera numbers of a saved state or a camera_pose message
        as floats, or None when it is not a dict, lacks one or holds a
        non-number or a NaN/infinity."""
        if not isinstance(camera, dict):
            return None
        try:
            values = {key: float(camera[key]) for key in _CAMERA_KEYS}
        except (KeyError, TypeError, ValueError):
            return None
        return values if all(math.isfinite(v) for v in values.values()) else None

    def _stop_feed(self) -> None:
        """Stops the 100 ms state and 500 ms scene timers."""
        self._state_timer.stop()
        self._scene_timer.stop()

    # --- the feed ---------------------------------------------------------

    def _tick_state(self) -> None:
        """Every 100 ms: the moving objects, beams and access lines,
        only while the view is visible (the viewer pauses otherwise)."""
        if self.link.is_ready and self._visible:
            self.link.send(self._host.view3d_state())

    def _tick_scene(self) -> None:
        """Every 500 ms: the visibility, then the scene if it changed. While
        the frame is not visible (minimised or hidden) the scene is not even
        built; _update_visible forces one when it becomes visible again."""
        self._update_visible()
        if self._visible:
            self._send_scene()
            self._send_masks()
        self.send_terrain_ui()

    def _send_masks(self, force: bool = False) -> None:
        """Sends the masks message (MainWindow.view3d_masks) when its text changed since the last one
        sent, or always with force. Checked with every scene tick and once after ready."""
        if not self.link.is_ready:
            return
        masks = self._host.view3d_masks()
        text = scene_text(masks)
        if (force or text != self._last_masks) and self.link.send(masks):
            self._last_masks = text

    def send_terrain(self) -> None:
        """Sends the terrain message (MainWindow.view3d_terrain) with "changed" set to the area to redraw
        (null = everything), unless nothing differs from the last one sent. A message the viewer would
        refuse is logged and dropped, which FlightCore's own data never produces. Called by MainWindow
        when the terrain changes and once after the viewer is ready."""
        if not self.link.is_ready:
            return
        message = self._host.view3d_terrain()
        problems = validate_terrain_message(message)
        if problems:
            logger.error("3D View: dropping the terrain message: %s", "; ".join(problems))
            return
        area = terrain_changed_area(self._last_terrain, message)
        if area is False:
            return
        if self.link.send({**message, "changed": list(area) if area else None}):
            self._last_terrain = message

    def send_terrain_ui(self, force: bool = False) -> None:
        """Sends the terrain_ui message (MainWindow.view3d_terrain_ui: whether the Terrain Editor is open, its
        tool and the edits' outlines) when its text differs from the last one sent, or always with force.
        MainWindow calls it right away when the outlines, the tool or the panel's open state change; the 500 ms
        scene tick calls it too (it catches a changed brush radius), and it is sent once after ready."""
        if not self.link.is_ready:
            return
        message = self._host.view3d_terrain_ui()
        text = scene_text(message)
        if (force or text != self._last_terrain_ui) and self.link.send(message):
            self._last_terrain_ui = text

    def _send_scene(self, force: bool = False) -> None:
        """Builds the scene from the host and sends it when its text
        differs from the last one sent (or always, with force)."""
        if not self.link.is_ready:
            return
        scene = self._host.view3d_scene(self.panel.layers())
        text = scene_text(scene)
        if (force or text != self._last_scene) and self.link.send(scene):
            self._last_scene = text

    def _frame_visible(self) -> bool:
        """True when the viewer is on screen: always in standalone mode;
        otherwise the frame is shown and not minimised (when docked, the
        main window must not be minimised either)."""
        if self._standalone:
            return True
        if self._popped_out:
            return self._window is not None and self._window.isVisible() and not self._window.isMinimized()
        return self._dock is not None and self._dock.isVisible() and not self._host.isMinimized()

    def _update_visible(self, force: bool = False) -> None:
        """Sends visible true/false when it changed (or always, with force)."""
        visible = self._frame_visible()
        if force or visible != self._visible:
            became_visible = visible and not self._visible
            self._visible = visible
            self.link.send({"type": "visible", "value": visible})
            if became_visible and not force:
                # The scene may have changed while it was not being sent.
                self._send_scene(force=True)

    def _send_camera(self, camera: dict) -> None:
        """Sends a camera message (mode follow_sut, look_at or pose) and
        clears the toolbar's status note. Silently dropped by the link
        before ready."""
        self.panel.set_status("")
        self.link.send({"type": "camera", **camera})

    def look_at(self, object_id: str) -> None:
        """Turns the 3D camera to look at one object (the 3D right-click
        menu's Look at)."""
        self._send_camera({"mode": "look_at", "id": object_id})

    def _look_at_selected(self) -> None:
        """Look at selected: asks the host for the selected emitter's id
        and sends a look_at camera, or tells the user in the toolbar to
        select an object first."""
        object_id = self._host.view3d_selected_id()
        if object_id is None:
            self.panel.set_status("Select an object on the map or in the Object Browser first")
            return
        self._send_camera({"mode": "look_at", "id": object_id})

    # --- messages from the viewer ----------------------------------------

    def _on_message(self, message: dict) -> None:
        """Acts on one viewer message by its type: selected (select that
        marker in FlightCore), context and open_properties (a right-click
        menu or a Properties window, through the host), edit and
        route_point (apply it through the host, show a note if refused,
        then resend the scene either way), terrain_gesture,
        terrain_select, terrain_move and terrain_key (applied through the
        host like the 2D map's terrain tools, with the same note and an
        immediate terrain_ui resend), key (F11/Esc, ignored
        while the viewer has its own window), camera_pose (remember it, and
        when the 3D View is already closed write it into the saved state, as
        the viewer's final pose arrives after close() saved); anything else
        is logged."""
        kind = message.get("type")
        if kind == "selected":
            object_id = message.get("id")
            # The SUT has no marker to select (plan ruling 5).
            if isinstance(object_id, str) and object_id.isdigit():
                self._host.view3d_select(int(object_id))
        elif kind in ("context", "open_properties"):
            # A right-click (menu) or double-click (Properties window) in the
            # 3D View. Run after this message is handled: the menu's own
            # event loop must not run inside the link's read of the socket.
            call = self._host.view3d_context if kind == "context" else self._host.view3d_open_properties
            QTimer.singleShot(0, lambda: call(message))
        elif kind in ("edit", "route_point"):
            # An object (edit) or a route handle (route_point) dragged.
            try:
                if kind == "edit":
                    self._host.view3d_edit(message)
                else:
                    self._host.view3d_route_point(message)
                self.panel.set_status("")
            except EditRejected as error:
                logger.warning("3D View: edit refused: %s", error)
                self.panel.set_status(f"Not applied: {error}")
            # Applied or not, the viewer redraws the object where FlightCore
            # now has it (a refused drag snaps back).
            self._send_scene(force=True)
        elif kind in _TERRAIN_CALLS:
            try:
                getattr(self._host, _TERRAIN_CALLS[kind])(message)
                self.panel.set_status("")
            except EditRejected as error:
                logger.warning("3D View: %s refused: %s", kind, error)
                self.panel.set_status(f"Not applied: {error}")
            # Applied or not, the viewer draws the outlines as FlightCore now has them (a refused move
            # snaps back); the message is resent even when its text did not change.
            self.send_terrain_ui(force=True)
        elif kind == "key":
            # In standalone mode the viewer's own window handles F11 itself (a
            # window-size handler bound to F11 only; Esc does nothing there),
            # so acting here would full-screen FlightCore's placeholder frame.
            if self._standalone:
                return
            if message.get("key") == "F11":
                self._toggle_full_screen()
            elif message.get("key") == "Esc":
                # Esc leaves full screen; otherwise it ends a terrain drawing tool (back to Select).
                if self._window is not None and self._window.isFullScreen():
                    self._leave_full_screen()
                else:
                    self._host.view3d_escape()
        elif kind == "camera_pose":
            camera = self._valid_camera(message)
            if camera is None:
                logger.warning("3D View: bad camera_pose %r", message)
            else:
                self._camera = camera
                if not self._open:
                    # close() already saved the state and this is the pose the
                    # viewer sent on quitting: put it in the stored state too.
                    self._settings.set_view3d_state({**self._settings.get_view3d_state(), "camera": camera})
        else:
            logger.warning("3D View: unknown message %r", message)
