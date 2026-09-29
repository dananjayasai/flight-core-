"""Entry point: launches FlightCore.

See README.md for how to launch FlightGear itself so this app has
something to connect to.
"""

import os

# Must be set before QtWebEngineWidgets is imported anywhere (Qt reads it
# once, at Chromium init) - fgcore.gui.app -> fgcore.gui.main_window ->
# fgcore.scene3d.panel imports it at module load time below, so this has
# to run first. Pins the D3D11 ANGLE backend instead of Qt's automatic
# selection: on this machine the 3D View's floating window (the only
# Map/3D window backed by a real QWebEngineView/Chromium compositor, vs.
# the 2D map's plain QPainter widget) was reported live with no
# minimize/maximize/restore/close at all, alongside repeated "Compositor
# returned null texture" in the terminal - a known Windows QtWebEngine
# symptom of ANGLE backend auto-detection picking a backend whose
# compositor surface doesn't stay correctly attached to its owning Qt
# window. **Not yet confirmed this actually fixes the live symptom** -
# a reasonable, low-risk first thing to try (doesn't disable GPU
# acceleration, so Cesium's WebGL rendering shouldn't slow down), not a
# verified-root-cause fix.
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--use-angle=d3d11")

import sys

from fgcore.gui.app import main

if __name__ == "__main__":
    sys.exit(main())
