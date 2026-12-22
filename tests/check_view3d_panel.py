"""Self-check of the 3D View's FlightCore side above the link (sub-project
E1, spec section 8): the saved settings, the map getters the scene uses,
the panel's toolbar, the controller against tests/fake_fc3d.py (start,
embed or standalone, scene/state/visible feed, viewer messages in, pop
out and full screen, close and reopen with the camera restored, crash
with Restart, a missing viewer) and the MainWindow wiring. Run from the
repository root:

    python tests/check_view3d_panel.py

Qt runs offscreen, and the controller's embed is replaced by a stand-in
(the real embed is checked by tests/check_view3d_embed.py). Prints
VIEW3D_PANEL_OK when every check passes and stops at the first failing
assert otherwise."""

import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

from fgcore.gui.widgets.map_view import MapView  # noqa: E402
from fgcore.settings_store import AppSettingsStore  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="view3d_panel_"))

# 1. Settings: nothing saved reads as {}, a saved state reads back equal.
settings = AppSettingsStore(tmp / "settings.sqlite3")
assert settings.get_view3d_state() == {}
saved = {"popped_out": True, "full_screen": False, "geometry": None,
         "layers": {"beams": False, "rings": "dome"}, "camera": {"lat": 13.0, "lon": 77.0}}
settings.set_view3d_state(saved)
assert settings.get_view3d_state() == saved
settings.set_view3d_state({})
print("ok settings round trip")

# 2. MapView getters: the active layer's folder (labels only on satellite)
#    and copies of the pattern previews.
view = MapView()
assert view.active_tile_dirs() == (None, None)
view.set_layer_tile_cache_dir("satellite", str(tmp / "sat"))
view.set_layer_tile_cache_dir("terrain", str(tmp / "ter"))
view.set_label_tile_cache_dir(str(tmp / "labels"))
assert view.active_tile_dirs() == (str(tmp / "sat"), str(tmp / "labels"))
view.set_map_layer("terrain")
assert view.active_tile_dirs() == (str(tmp / "ter"), None)
view.set_sut_pattern_preview([(13.0, 77.0), (13.1, 77.1)])
view.set_emitter_pattern_preview(5, [(12.0, 76.0), (12.2, 76.2)])
sut_points, emitter_points = view.pattern_previews()
assert sut_points == [(13.0, 77.0), (13.1, 77.1)] and emitter_points == {5: [(12.0, 76.0), (12.2, 76.2)]}
sut_points.append((0.0, 0.0))
assert len(view.pattern_previews()[0]) == 2, "pattern_previews must return copies"
print("ok map getters")

from fgcore.view3d import controller as controller_module  # noqa: E402
from fgcore.view3d.controller import View3DController  # noqa: E402
from fgcore.view3d.panel import NOT_BUILT_TEXT, STANDALONE_TEXT, View3DPanel  # noqa: E402
from fgcore.view3d.scene_feed import DEFAULT_LAYERS, EditRejected  # noqa: E402

FAKE = str(ROOT / "tests" / "fake_fc3d.py")


def wait_until(predicate, timeout_s: float) -> bool:
    """Runs the Qt event loop until predicate() is true or timeout_s passes."""
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return predicate()


def recorded(path: Path) -> list[dict]:
    """The messages the fake viewer received, in order."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def types(path: Path) -> list[str]:
    return [m["type"] for m in recorded(path)]


class FakeHost(QMainWindow):
    """The MainWindow side of the host contract, recording each call."""

    def __init__(self):
        super().__init__()
        self.scenes = 0
        self.selected: list[int] = []
        self.edits: list[dict] = []
        self.selection: str | None = None

    def view3d_scene(self, layers: dict) -> dict:
        self.scenes += 1
        return {"type": "scene", "objects": [], "routes": [], "basemap": None, "labels_dir": None,
                "layers": dict(layers), "trail_seconds": 300.0}

    def view3d_state(self) -> dict:
        return {"type": "state", "t": time.monotonic(), "moving": [], "beams": [], "access": []}

    def view3d_masks(self):
        return {"type": "masks", "emitters": []}

    def view3d_terrain(self):
        return {"type": "terrain", "imports": [], "tiles": []}

    def view3d_terrain_ui(self):
        return {"type": "terrain_ui", "active": False, "tool": {"gesture": "select", "radius_m": 0.0}, "outlines": []}

    def view3d_escape(self):
        pass

    def view3d_select(self, marker_id: int) -> None:
        self.selected.append(marker_id)

    def view3d_edit(self, message: dict) -> None:
        self.edits.append(message)
        if "facing_deg" in message:
            raise EditRejected("turning refused for the check")

    def view3d_selected_id(self) -> str | None:
        return self.selection


def make_controller(mode: str, record: Path, embed_ok: bool = True) -> tuple[View3DController, list[int]]:
    """A controller running the fake viewer in mode, with the panel's
    embed replaced by a stand-in returning embed_ok (and recording the
    hwnd it was given)."""
    embedded: list[int] = []
    control = View3DController(host, settings, command=[sys.executable, FAKE], log_path=tmp / "fc3d.log",
                               env={"FAKE_FC3D_MODE": mode, "FAKE_FC3D_RECORD": str(record)})

    def fake_embed(hwnd: int) -> bool:
        embedded.append(hwnd)
        return embed_ok

    control.panel.embed = fake_embed
    control._check_embed = lambda: None  # no real window to check offscreen
    return control, embedded


# 3. The panel alone: default toggles, a toggle emits the whole dict, the
#    Rings choice, F11/Esc signals exist, message page with Restart.
panel = View3DPanel()
assert panel.layers() == DEFAULT_LAYERS, panel.layers()
emitted: list[dict] = []
panel.layers_changed.connect(emitted.append)
panel._toggles["beams"].setChecked(False)
assert emitted and emitted[-1]["beams"] is False
panel._rings.setCurrentIndex(panel._rings.findData("dome"))
assert emitted[-1]["rings"] == "dome"
panel.set_layers({"labels": False})
assert panel.layers()["labels"] is False and panel.layers()["beams"] is True
panel.show_message("x", restart=True)
assert panel.restart_visible() and panel.message_text() == "x"
print("ok panel toolbar")

host = FakeHost()
host.show()

# 4. A normal start: embed gets the viewer's hwnd; the scene, visible true
#    and states arrive; the chatty viewer's messages reach the host.
record = tmp / "chatty.txt"
control, embedded = make_controller("chatty", record)
control.open()
assert wait_until(lambda: embedded, 10), "the controller never embedded"
assert embedded == [12345]
assert wait_until(lambda: types(record).count("state") >= 3, 5), types(record)
got = types(record)
assert got[0] == "scene" and "visible" in got, got
assert recorded(record)[got.index("visible")]["value"] is True
assert wait_until(lambda: host.selected == [7] and len(host.edits) == 2, 5), (host.selected, host.edits)
assert control.panel.status_text().startswith("Not applied: turning refused"), control.panel.status_text()
assert control._camera == {"lat": 13.0, "lon": 77.0, "alt_m": 900.0, "heading_deg": 10.0, "pitch_deg": -40.0,
                           "range_m": 5000.0}, control._camera
# The fake sent F11: the view popped out to full screen.
assert control._popped_out and control._window is not None and control._window.isFullScreen()
print("ok start, feed and viewer messages")

# 5. Edits resend the scene; a toolbar change resends it at once; camera
#    buttons send camera messages; Look at with nothing selected says so.
scenes_before = types(record).count("scene")
control.panel._toggles["labels"].setChecked(False)
assert wait_until(lambda: types(record).count("scene") > scenes_before, 3)
assert recorded(record)[-1]["type"] in ("scene", "state", "visible")
control.panel.look_at_requested.emit()
assert control.panel.status_text().startswith("Select an object")
host.selection = "7"
control.panel.look_at_requested.emit()
control.panel.camera_requested.emit({"mode": "follow_sut"})
assert wait_until(lambda: [m for m in recorded(record) if m["type"] == "camera"], 3)
cameras = [m for m in recorded(record) if m["type"] == "camera"]
assert cameras[0] == {"type": "camera", "mode": "look_at", "id": "7"}, cameras
assert cameras[-1] == {"type": "camera", "mode": "follow_sut"}, cameras
print("ok scene resend and camera buttons")

# 6. Esc leaves full screen; Dock puts it back in the main window; a
#    minimised window sends visible false and stops states.
control._leave_full_screen()
assert not control._window.isFullScreen()
control._toggle_pop_out()
assert not control._popped_out and control._dock.isVisible() and not control._window.isVisible()
control._toggle_pop_out()
assert control._popped_out and control._window.isVisible()
control._window.showMinimized()
assert wait_until(lambda: control._visible is False, 3), "minimising never sent visible false"
# The fake viewer writes its record from another process, so the line can
# land a moment after the controller sent it: wait for it.
assert wait_until(lambda: {"type": "visible", "value": False} in recorded(record), 3)
states = types(record).count("state")
wait_until(lambda: False, 0.5)
assert types(record).count("state") == states, "states kept coming while minimised"
# No scene is built while minimised (the host is not even asked), and one is
# sent as soon as the view shows again, even though its text is unchanged.
scenes_built, scenes_sent = host.scenes, types(record).count("scene")
wait_until(lambda: False, 1.2)
assert host.scenes == scenes_built, "a scene was built while minimised"
control._window.showNormal()
assert wait_until(lambda: control._visible is True, 3)
assert wait_until(lambda: types(record).count("scene") > scenes_sent, 3), "no scene after showing again"
print("ok full screen, dock/pop out, minimise")

# 7. Closing sends quit, ends the viewer and saves the frame state.
control.close()
assert wait_until(lambda: not control.link.running, 6), "viewer still running after close"
assert types(record)[-1] == "quit", types(record)[-3:]
state = settings.get_view3d_state()
assert state["popped_out"] is True and state["layers"]["labels"] is False and state["camera"]["range_m"] == 5000.0
assert state["geometry"], "the window geometry was not saved"
print("ok close saves state")

# 8. Reopening restores the toggles and the camera (sent as a pose).
record2 = tmp / "reopen.txt"
control2, _embedded = make_controller("ok", record2)
assert control2.panel.layers()["labels"] is False
control2.open()
assert wait_until(lambda: "camera" in types(record2), 10), types(record2)
pose = [m for m in recorded(record2) if m["type"] == "camera"][0]
assert pose["mode"] == "pose" and pose["range_m"] == 5000.0, pose
control2.shutdown()
assert not control2.link.running, "shutdown left the viewer running"
print("ok reopen restores camera and toggles")

# 9. Embedding refused: the viewer is told to go standalone.
settings.set_view3d_state({})
record3 = tmp / "standalone.txt"
control3, _embedded = make_controller("ok", record3, embed_ok=False)
control3.open()
assert wait_until(lambda: "standalone" in types(record3), 10), types(record3)
assert control3.panel.message_text() == STANDALONE_TEXT
control3.shutdown()
print("ok standalone fallback")

# 10. A crash shows "3D View stopped" with Restart; Restart starts again.
record4 = tmp / "crash.txt"
control4, embedded4 = make_controller("crash", record4)
control4.open()
assert wait_until(lambda: control4.panel.message_text().startswith("3D View stopped"), 10)
assert control4.panel.restart_visible() and str(tmp / "fc3d.log") in control4.panel.message_text()
control4.panel.restart_requested.emit()
assert wait_until(lambda: len(embedded4) == 2, 10), "Restart did not start the viewer again"
control4.shutdown()
print("ok crash and restart")

# 11. The user closing a standalone viewer (exit 0) closes the 3D View.
control5, _embedded = make_controller("userclose", tmp / "userclose.txt")
control5.open()
assert wait_until(lambda: not control5.is_open, 10), "a user close did not close the 3D View"
print("ok user close")

# 12. No viewer built: the frame says so, with Restart, and starts nothing.
real_exe = controller_module.VIEWER_EXE
controller_module.VIEWER_EXE = tmp / "missing" / "fc3d.exe"
control6 = View3DController(host, settings, log_path=tmp / "fc3d.log")
control6.open()
assert control6.panel.message_text() == NOT_BUILT_TEXT and not control6.link.running
control6.shutdown()
controller_module.VIEWER_EXE = real_exe
print("ok viewer not built")

# 12b. (a) Close then reopen the SAME controller within the quit grace period:
#      the old viewer is still ending, so a fresh one must start after it, and
#      the frame must not be blank meanwhile.
record7 = tmp / "reopen_grace.txt"
control7, embedded7 = make_controller("ok", record7)
control7.open()
assert wait_until(lambda: len(embedded7) == 1, 10)
first_pid = control7.link.pid
control7.close()
assert control7.panel.message_text() and control7.panel._stack.currentIndex() == 0, "close left a blank panel"
control7.open()
assert control7.panel._stack.currentIndex() == 0 and control7.panel.message_text()
assert wait_until(lambda: len(embedded7) == 2, 10), "no fresh viewer after reopen during the quit grace"
assert control7.link.pid not in (0, first_pid) and control7.link.is_ready
control7.shutdown()
print("ok reopen during quit grace")

# (c) An edit message is followed by a forced scene resend (the scene text is
#     unchanged, so only the force can send it).
record8 = tmp / "edit_resend.txt"
control8, _e = make_controller("ok", record8)
control8.open()
assert wait_until(lambda: "visible" in types(record8), 10)
wait_until(lambda: False, 0.3)
before = types(record8).count("scene")
control8._on_message({"type": "edit", "id": "5", "lat": 13.0, "lon": 77.0})
assert wait_until(lambda: types(record8).count("scene") > before, 0.4), "edit did not force a scene resend"
assert host.edits[-1]["id"] == "5"
control8.shutdown()
print("ok edit resends the scene")

# (d) F11 while the viewer is standalone does nothing (its own window
#     handles it); Esc likewise.
control9, _e = make_controller("ok", tmp / "standalone_key.txt", embed_ok=False)
control9.open()
assert wait_until(lambda: control9._standalone, 10)
control9._on_message({"type": "key", "key": "F11"})
assert not control9._popped_out and control9._window is None, "F11 acted in standalone mode"
control9.shutdown()
print("ok standalone ignores F11")

# (e) M3: the viewer's final camera_pose arrives after close() already saved
#     the state; it must still reach the stored state.
control11, _e = make_controller("ok", tmp / "final_pose.txt")
control11.open()
assert wait_until(lambda: control11.link.is_ready, 10)
control11.close()
final_pose = {"lat": 14.5, "lon": 78.5, "alt_m": 1200.0, "heading_deg": 45.0, "pitch_deg": -30.0, "range_m": 8000.0}
control11._on_message({"type": "camera_pose", **final_pose})
assert settings.get_view3d_state()["camera"] == final_pose, settings.get_view3d_state()
control11.shutdown()
print("ok final camera pose saved after close")

# (g) M9: Restart pressed while the old process is still ending starts a new
#     viewer once it has exited instead of doing nothing.
control12, embedded12 = make_controller("ok", tmp / "restart_busy.txt")
control12.open()
assert wait_until(lambda: len(embedded12) == 1, 10)
control12.link.stop()
assert control12.link.running, "the viewer ended at once; the test needs it still ending"
control12.panel.restart_requested.emit()
assert control12._restart_pending
assert wait_until(lambda: len(embedded12) == 2, 10), "Restart during the old viewer's exit was lost"
control12.shutdown()
print("ok restart while the old viewer is still ending")

# (f) Bad saved settings fall back to defaults instead of raising.
settings.set_view3d_state({"popped_out": True, "layers": "oops", "geometry": 12345,
                           "camera": {"lat": "x", "lon": 1, "alt_m": 1, "heading_deg": 1, "pitch_deg": 1,
                                      "range_m": 1}})
control10 = View3DController(host, settings, command=[sys.executable, FAKE], log_path=tmp / "fc3d.log")
assert control10.panel.layers() == DEFAULT_LAYERS and control10._geometry is None and control10._camera is None
control10._ensure_window()
control10.shutdown()
settings.set_view3d_state({})
print("ok bad saved settings")

# 13. MainWindow: the View menu action, the host methods and shutdown.
#     A temporary database, so nothing touches the real one.
import fgcore.gui.main_window as mw  # noqa: E402
from fgcore.mapping.models import MarkerKind  # noqa: E402

main = mw.MainWindow(db_path=str(tmp / "main.sqlite3"))
assert main._view3d_action.text() == "3D View"
assert main._view3d_action in main._menus["view"].actions()
main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 1", 50.0, 10.0, None, None, None, None, None)
marker = [m for m in main._marker_store.load_all() if m.kind.is_emitter][0]
scene = main.view3d_scene(dict(DEFAULT_LAYERS))
assert scene["type"] == "scene" and scene["objects"][0]["id"] == "sut"
sam = [o for o in scene["objects"] if o["id"] == str(marker.id)][0]
assert sam["kind"] == "facility" and sam["editable"] and abs(sam["lat"] - 13.2) < 1e-9
state = main.view3d_state()
assert state["type"] == "state" and state["access"] == [], "no telemetry: no access lines"
assert all(m["id"] != "sut" for m in state["moving"]), "no telemetry: no SUT pose"
main.view3d_edit({"type": "edit", "id": str(marker.id), "facing_deg": 450.0})
assert main._marker_by_id(marker.id).facing_deg == 90.0
try:
    main.view3d_edit({"type": "edit", "id": "999999", "facing_deg": 0.0})
    raise AssertionError("an unknown id must be refused")
except EditRejected:
    pass
# (b) A lat/lon move reaches the store and an open Properties window, which
#     keeps its unapplied edit to another field and does not undo the move.
main._on_object_properties_requested(marker.id)
window = main._properties_windows.window(("marker", marker.id))
assert window is not None
form = window.bindings()[0]._form
form.name_edit.setText("Renamed, not applied")
main.view3d_edit({"type": "edit", "id": str(marker.id), "lat": 13.5, "lon": 77.9})
stored = main._marker_by_id(marker.id)
assert abs(stored.lat - 13.5) < 1e-9 and abs(stored.lon - 77.9) < 1e-9
assert abs(form.lat_spin.value() - 13.5) < 1e-6 and abs(form.lon_spin.value() - 77.9) < 1e-6
assert form.heading_spin is None or abs(form.heading_spin.value() - 90.0) < 1e-6
assert form.name_edit.text() == "Renamed, not applied"
window.apply()
stored = main._marker_by_id(marker.id)
assert abs(stored.lat - 13.5) < 1e-9 and stored.name == "Renamed, not applied", "Apply undid the 3D edit"
window.reject()
main.view3d_select(marker.id)
assert main._selected_object_id == marker.id and main.view3d_selected_id() == str(marker.id)
now_s, items = main._coverage_items()
assert isinstance(now_s, float) and all(isinstance(i, mw._CoverageItem) for i in items)
assert isinstance(main._coverage_wedges(), list)
main._view3d.shutdown()
print("ok MainWindow wiring")

# 14. I1: over high ground a tracking radar's 3D beam elevation is the angle
#     detection measures (terrain + mast at the facility), not one taken
#     from the bare mast. A synthetic 900 m plateau stands in for DTED.
import math  # noqa: E402
import time  # noqa: E402
from fgcore.attachments.model import (  # noqa: E402
    SCAN_TRACK, Attachment, AttachmentType, AntennaSettings, RadarSettings,
)
from fgcore.los.attachment_detection import target_az_el_range  # noqa: E402
from fgcore.models.telemetry import TelemetrySample  # noqa: E402


class Plateau:
    """Stand-in elevation source: 900 m everywhere, covering everywhere."""
    def has_coverage(self, lat, lon):
        return True

    def height_m(self, lat, lon):
        return 900.0


main._elevation_grid = Plateau()
main._elevation_grid_load_attempted = True
main._marker_store.add_attachment(Attachment(
    AttachmentType.RADAR, "Tracker", radar=RadarSettings(
        preset_id="Long-range search radar", antenna=AntennaSettings(scan=SCAN_TRACK, el_deg=0.0)),
    owner_marker_id=marker.id))
main._reload_attachments()
sample = TelemetrySample(0.0, 13.68, 77.9, 1524.0 / 0.3048, 0.0, 100.0, 100.0, 0.0, 90.0, 0.0, 0.0, 0.5, 2000.0, 50.0,
                         False)
main._last_sut_sample = sample
main._last_aircraft_position = (sample.latitude_deg, sample.longitude_deg)
main._last_aircraft_altitude_ft = sample.altitude_ft
main._last_aircraft_heading_deg = sample.heading_deg
placed = main._platform_end_state(main._marker_by_id(marker.id), *main._emitter_lat_lon_height_m(
    main._marker_by_id(marker.id), main._elevation_grid))
expected_el = target_az_el_range(placed, main._sut_end_state())[1]
beams = [b for b in main.view3d_state()["beams"] if b["owner_id"] == str(marker.id) and b["shape"] == "cone"]
assert beams, "tracking radar drew no cone"
assert abs(beams[0]["el_deg"] - expected_el) < 0.1, (beams[0]["el_deg"], expected_el)
bare = math.degrees(math.atan2(1524.0, target_az_el_range(placed, main._sut_end_state())[2] * 1000.0))
assert abs(bare - expected_el) > 1.0, "the plateau must make the old and new angles differ"
# 2D wedges keep the bare-mast placement (byte-identical to before).
assert [i for i in main._coverage_items()[1] if i.owner_id == marker.id][0].observer.height_m == (main._marker_by_id(marker.id).mast_height_agl_m or 0.0)
print("ok I1 terrain-aware 3D beam elevation: beam %.3f deg, detection %.3f deg, old %.3f deg"
      % (beams[0]["el_deg"], expected_el, bare))

# 15. M6: the real MainWindow.view3d_state() with 64 emitters (min of 5
#     batches of 20 calls, per call).
for i in range(63):
    main._on_emitter_added(13.0 + i * 0.01, 77.0, MarkerKind.EMITTER_STATIC, f"E{i}", 50.0, 10.0, None, None, None,
                           None, None)
for extra in main._marker_store.load_all():
    if extra.kind.is_emitter and extra.id != marker.id:  # every one gets a tracking radar, the costly case
        main._marker_store.add_attachment(Attachment(
            AttachmentType.RADAR, "Tracker", radar=RadarSettings(
                preset_id="Long-range search radar", antenna=AntennaSettings(scan=SCAN_TRACK, el_deg=0.0)),
            owner_marker_id=extra.id))
main._reload_attachments()
batches = []
for _batch in range(5):
    t0 = time.perf_counter()
    for _ in range(20):
        main.view3d_state()
    batches.append((time.perf_counter() - t0) / 20 * 1000.0)
print("view3d_state with %d emitters: min %.3f ms per call (batches %s)"
      % (len(main._emitter_markers), min(batches), ", ".join("%.3f" % b for b in batches)))

import numpy as np  # noqa: E402

# 16. E3: the masks message goes out when MainWindow.view3d_masks() changes and not
#     otherwise. A real MainWindow and a real controller, with the fake viewer
#     recording what arrives. The scene ticks are called by hand (the timers are stopped).
record16 = tmp / "masks.txt"
masks_main = mw.MainWindow(db_path=str(tmp / "masks.sqlite3"))


class SlowPlateau(Plateau):
    """The plateau with the vectorised calls a horizon table reads, each taking delay_s. close()
    counts its calls and notes whether a table build was still running."""
    def __init__(self):
        self.delay_s, self.closed, self.closed_while_building = 0.0, 0, False

    def heights_m(self, lats, lons):
        time.sleep(self.delay_s)
        return np.full(np.shape(lats), 900.0)

    def post_spacing_m(self, lat, lon):
        return 900.0

    def fingerprint_items(self):
        return [("plateau", 0, 0)]

    def close(self):
        self.closed += 1
        if not all(f.done() for f in masks_main._mask_builder._futures):
            self.closed_while_building = True


masks_main._elevation_grid = SlowPlateau()
masks_main._elevation_grid_load_attempted = True
control16 = View3DController(masks_main, settings, command=[sys.executable, FAKE], log_path=tmp / "fc3d.log",
                             env={"FAKE_FC3D_MODE": "ok", "FAKE_FC3D_RECORD": str(record16)})
control16.panel.embed = lambda hwnd: True
control16._check_embed = lambda: None
control16.open()
assert wait_until(lambda: "masks" in types(record16), 10), types(record16)
control16._scene_timer.stop()


def masks_sent() -> list[dict]:
    """The masks messages the fake viewer has received so far."""
    return [m for m in recorded(record16) if m["type"] == "masks"]


def masks_after_send() -> list[dict]:
    """Calls _send_masks once, then sends a marker message and waits for it, so any masks message
    sent before it has certainly been recorded (the link keeps the order)."""
    control16._send_masks()
    count = types(record16).count("visible")
    control16.link.send({"type": "visible", "value": True})
    assert wait_until(lambda: types(record16).count("visible") > count, 5)
    return masks_sent()


assert masks_sent()[-1]["emitters"] == []
sent_count = len(masks_sent())
masks_main._on_emitter_added(13.2, 77.7, MarkerKind.EMITTER_STATIC, "SAM 2", 50.0, 10.0, None, None, None, None, None)
sam2 = [m for m in masks_main._marker_store.load_all() if m.kind.is_emitter][0]
masks_main.view3d_masks()  # requests the table
assert wait_until(lambda: sam2.id in masks_main._az_el_masks, 30), masks_main._mask_status(sam2.id)
got16 = masks_after_send()
assert len(got16) == sent_count + 1, "a finished table did not send one masks message"
assert [e["id"] for e in got16[-1]["emitters"]] == [str(sam2.id)] and Path(got16[-1]["emitters"][0]["file"]).is_file()
assert got16[-1]["emitters"][0]["viewshed"]["range_m"] == 50000.0, "range ring below the table reach"
masks_after_send()
assert len(masks_after_send()) == sent_count + 1, "an unchanged masks message was sent again"
masks_main._apply_marker_fields(sam2.id, {"viewshed": {"on": True, "mode": "agl", "height_m": 150.0}})
masks_main.view3d_masks()  # the edit dropped the table; ask again
assert wait_until(lambda: sam2.id in masks_main._az_el_masks, 30)
got16 = masks_after_send()
assert len(got16) > sent_count + 1 and got16[-1]["emitters"][0]["viewshed"]["on"] is True, got16[-1]
control16.shutdown()
print("ok masks sent only when changed")

# 17. E3: a terrain reload waits for the running table build BEFORE closing the terrain files (a
#     build still running would map them again and block an import from replacing them).
terrain17 = masks_main._elevation_grid
terrain17.delay_s = 0.05
masks_main._drop_az_el_mask(sam2.id)
masks_main._mask_builder.request(sam2.id, 13.2, 77.7, 933.0, terrain17)  # a new height: not in the cache
time.sleep(0.02)
assert not all(f.done() for f in masks_main._mask_builder._futures), "the build must still be running"
masks_main._reload_terrain()
assert terrain17.closed == 1 and not terrain17.closed_while_building, "terrain closed under a running build"
assert masks_main._elevation_grid is None and not masks_main._az_el_masks
masks_main._mask_builder.shutdown()
masks_main._view3d.shutdown()
print("ok terrain reload closes the files after the build")

print("VIEW3D_PANEL_OK")
