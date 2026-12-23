"""Checks the centre view area of MainWindow: the 2D Map, 3D View and
FlightGear docks (session 123, replacing the Map / FlightGear tabs).

- By default the 2D Map and the 3D View sit side by side, and FlightGear is
  a tab behind the 2D Map; all three are movable and closable, the 2D Map
  can float, FlightGear and the 3D View can't.
- View > Layout raises (and reopens) the 2D Map or the FlightGear dock;
  FlightGear coming into or out of view calls activate()/deactivate() on
  the embedded FlightGear view, and the Layout choice follows.
- The FlightGear dock title follows the FlightGear running state.
- An embed while the 2D Map is in front neither switches nor activates.
- An old "split" (or unknown) layout name shows the 2D Map.
- The view area's layout is saved and restored; the 3D View opens on the
  first show when it was open last time (or on a first run) and its dock is
  hidden otherwise; Reset Layout brings the default back.

Offscreen, temporary database; the 3D viewer itself is never started (the
open call is recorded instead). Prints WORKSPACE_TABS_OK."""

import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDockWidget  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)

import fgcore.gui.main_window as mw  # noqa: E402

tmp = Path(tempfile.mkdtemp(prefix="ws_docks_"))
main = mw.MainWindow(db_path=str(tmp / "mw.sqlite3"))
opened = []
main._open_view3d = lambda: (opened.append(True), main._view3d.dock().show())
try:
    main.resize(1400, 900)
    main.show()
    for _ in range(3):
        app.processEvents()
    area = main._view_area
    map_dock, fg_dock, view3d_dock = main._map_dock, main._flightgear_dock, main._view3d.dock()
    fg = main._flightgear_view_container

    # First run: the 3D View opens; 2D Map and 3D View side by side, FlightGear behind the map.
    assert opened == [True], opened
    assert view3d_dock.parent() is area and map_dock.parent() is area
    assert area.tabifiedDockWidgets(map_dock) == [fg_dock]
    assert map_dock.isVisible() and view3d_dock.isVisible() and fg.visibleRegion().isEmpty()
    assert map_dock.geometry().right() < view3d_dock.geometry().left(), "3D View not beside the 2D Map"
    assert map_dock.width() > 200 and view3d_dock.width() > 200
    movable_closable = QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetClosable
    assert map_dock.features() == movable_closable | QDockWidget.DockWidgetFloatable
    assert fg_dock.features() == movable_closable
    assert not view3d_dock.features() & QDockWidget.DockWidgetFloatable

    # Layout menu: exactly Map and FlightGear; starts on Map.
    assert [a.text() for a in main._layout_actions.values()] == ["Map", "FlightGear"]
    assert main._layout_actions["map"].isChecked()

    # Stand-in for an embedded FlightGear window: record the calls.
    calls = []
    fg.deactivate = lambda: calls.append("deactivate")
    fg.activate = lambda: calls.append("activate")
    main._layout_actions["flightgear"].trigger()
    app.processEvents()
    assert not fg.visibleRegion().isEmpty() and fg.width() > 0 and fg.height() > 0
    assert main._layout_actions["flightgear"].isChecked() and "activate" in calls
    calls.clear()
    main._layout_actions["map"].trigger()
    app.processEvents()
    assert calls == ["deactivate"], calls
    assert fg.visibleRegion().isEmpty() and main._map_panel.isVisible()
    assert main._layout_actions["map"].isChecked()

    # A closed 2D Map comes back from View > Layout > Map.
    map_dock.close()
    app.processEvents()
    assert map_dock.isHidden()
    main._layout_actions["map"].trigger()
    app.processEvents()
    assert map_dock.isVisible() and main._map_panel.isVisible()

    # Dock title follows the running state.
    assert fg_dock.windowTitle() == "FlightGear"
    main._on_flightgear_status_changed("Running")
    assert fg_dock.windowTitle() == "FlightGear (running)"
    main._on_flightgear_status_changed("Starting")
    assert fg_dock.windowTitle() == "FlightGear (running)"
    main._on_flightgear_status_changed("Error")
    assert fg_dock.windowTitle() == "FlightGear"

    # An embed while the 2D Map is in front neither switches nor activates.
    import fgcore.gui.widgets.flightgear_view_container as fvc
    fvc.window_embed.strip_window_decorations = lambda h: None
    fvc.window_embed.resize_window = lambda h, w, ht: None
    fvc.QWindow.fromWinId = staticmethod(lambda h: fvc.QWindow())
    fg.activate = type(fg).activate.__get__(fg)  # real activate, hwnd-gated
    fvc.window_embed.set_window_focus = lambda h: calls.append("focus")
    main.set_workspace_layout("map")
    app.processEvents()
    calls.clear()
    fg.set_render_window(12345)
    app.processEvents()
    assert fg.visibleRegion().isEmpty() and "focus" not in calls, calls
    main.set_workspace_layout("flightgear")
    app.processEvents()
    assert "focus" in calls, calls
    fg.clear()

    # An old "split" (or unknown) layout shows the 2D Map.
    for old in ("split", "nonsense"):
        main.set_workspace_layout("flightgear")
        main.set_workspace_layout(old)
        app.processEvents()
        assert main._map_panel.isVisible() and main._layout_actions["map"].isChecked(), old

    # Moving the 3D View above the 2D Map is saved and restored.
    area.addDockWidget(Qt.TopDockWidgetArea, view3d_dock)
    app.processEvents()
    above = lambda: view3d_dock.geometry().bottom() < map_dock.geometry().top()  # noqa: E731
    assert above(), (view3d_dock.geometry(), map_dock.geometry())
    main._save_workspace_state()
    main._on_reset_layout()
    for _ in range(3):
        app.processEvents()
    assert map_dock.geometry().right() < view3d_dock.geometry().left(), "Reset Layout didn't restore side by side"
    main._restore_workspace_state()
    app.processEvents()
    assert above(), "saved layout not restored"

    # A 3D View closed last time stays closed (its dock hidden, nothing opened).
    opened.clear()
    main._view3d.open_at_start = False
    main._restore_workspace_state()
    app.processEvents()
    assert opened == [] and view3d_dock.isHidden()
finally:
    main.close()
print("WORKSPACE_TABS_OK")
