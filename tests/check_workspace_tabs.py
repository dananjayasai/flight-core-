"""Checks the central Map / FlightGear tabs of MainWindow (replaces the old
side-by-side View > Layout): switching tabs calls deactivate()/activate() on
the embedded FlightGear view and shows/hides it, the tab title follows the
FlightGear running state, a stored "split" (or anything unknown) opens on
Map, and View > Layout offers exactly Map and FlightGear. Offscreen,
temporary database. Prints WORKSPACE_TABS_OK."""

import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication(sys.argv)

import fgcore.gui.main_window as mw

tmp = Path(tempfile.mkdtemp(prefix="ws_tabs_"))
main = mw.MainWindow(db_path=str(tmp / "mw.sqlite3"))
try:
    main.resize(1200, 800)
    main.show()
    app.processEvents()
    tabs = main._workspace_tabs
    fg = main._flightgear_view_container

    # Layout menu: exactly Map and FlightGear; starts on Map.
    assert [a.text() for a in main._layout_actions.values()] == ["Map", "FlightGear"]
    assert tabs.tabText(0) == "Map" and tabs.currentIndex() == 0
    assert not fg.isVisible() and main._map_panel.isVisible()

    # Stand-in for an embedded FlightGear window: record the calls.
    calls = []
    fg.deactivate = lambda: calls.append("deactivate")
    fg.activate = lambda: calls.append("activate")

    main._layout_actions["flightgear"].trigger()
    app.processEvents()
    assert tabs.currentWidget() is fg and fg.isVisible()
    assert fg.width() > 0 and fg.height() > 0
    assert main._layout_actions["flightgear"].isChecked()
    assert "activate" in calls
    calls.clear()
    main._layout_actions["map"].trigger()
    app.processEvents()
    assert calls == ["deactivate"], calls
    assert not fg.isVisible() and main._map_panel.isVisible()
    assert main._layout_actions["map"].isChecked()

    # Clicking the tab itself behaves the same as the menu.
    tabs.setCurrentWidget(fg)
    assert main._layout_actions["flightgear"].isChecked() and "activate" in calls

    # Tab title follows the running state.
    assert tabs.tabText(1) == "FlightGear"
    main._on_flightgear_status_changed("Running")
    assert tabs.tabText(1) == "FlightGear (running)"
    main._on_flightgear_status_changed("Starting")
    assert tabs.tabText(1) == "FlightGear (running)"
    main._on_flightgear_status_changed("Error")
    assert tabs.tabText(1) == "FlightGear"
    main._on_flightgear_status_changed("Running")
    main._on_flightgear_status_changed("Not Running")
    assert tabs.tabText(1) == "FlightGear"

    # An embed while on the Map tab neither switches tabs nor activates.
    import fgcore.gui.widgets.flightgear_view_container as fvc
    fvc.window_embed.strip_window_decorations = lambda h: None
    fvc.window_embed.resize_window = lambda h, w, ht: None
    fvc.QWindow.fromWinId = staticmethod(lambda h: fvc.QWindow())
    fg.activate = type(fg).activate.__get__(fg)  # real activate, hwnd-gated
    fvc.window_embed.set_window_focus = lambda h: calls.append("focus")
    main.set_workspace_layout("map")
    calls.clear()
    fg.set_render_window(12345)
    assert tabs.currentIndex() == 0 and "focus" not in calls, calls
    tabs.setCurrentWidget(fg)
    assert "focus" in calls, calls
    fg.clear()

    # An old "split" (or unknown) layout opens the Map tab.
    for old in ("split", "nonsense"):
        main.set_workspace_layout("flightgear")
        main.set_workspace_layout(old)
        app.processEvents()
        assert tabs.currentIndex() == 0 and main._layout_actions["map"].isChecked(), old
finally:
    main.close()
print("WORKSPACE_TABS_OK")
