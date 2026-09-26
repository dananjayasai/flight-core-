"""Scene3DPanel - the 3D battlespace view (see PRD.md/architecture.md),
a peer of MapPanel/FlightGearViewContainer/ReplayPanel on the Flight
tab's view-switch stack, not a separate top-level tab - same pattern
MainWindow already uses for full-size views that can't overlap (Qt's
createWindowContainer docs: nothing can be drawn on top of an embedded
foreign window, hence a toggle rather than a split).

Stage 1b: globe, imagery, a real terrain patch, and now live entities -
Scene3DBridge (see bridge.py) is wired to the page via QWebChannel, and
MainWindow pushes the SUT's telemetry and every emitter's position
through it exactly the same way it already pushes to the 2D map. No
Scene3DBridge.request_los_check implementation or custom models yet -
see architecture.md's staged build plan for what each later stage adds.
"""

import logging
import os

from PySide6.QtCore import QUrl, Signal
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from fgcore.scene3d.bridge import Scene3DBridge

_WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
_INDEX_HTML_PATH = os.path.join(_WEB_DIR, "index.html")

_logger = logging.getLogger("scene3d")

# QWebEnginePage.JavaScriptConsoleMessageLevel is a real enum in this
# PySide6 version, not int-convertible (int(level) raises TypeError,
# confirmed by testing rather than assumed) - compared directly against
# its own named members instead.
_CONSOLE_LEVEL_TO_LOG = {
    QWebEnginePage.JavaScriptConsoleMessageLevel.InfoMessageLevel: logging.INFO,
    QWebEnginePage.JavaScriptConsoleMessageLevel.WarningMessageLevel: logging.WARNING,
    QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel: logging.ERROR,
}


class _LoggingWebEnginePage(QWebEnginePage):
    """Routes the embedded page's own JavaScript console output (errors
    included) into FlightCore's Console tab via the standard logging
    module, instead of it vanishing into nothing the way it did by
    default - this exact gap is why a real, live-only bug (the globe not
    rendering at all after a bad camera tilt) took several rounds of
    guessing to track down: nothing about it was visible anywhere in the
    running app itself. Any JS error in this view from now on shows up
    directly in Console, no separate diagnostic tooling needed."""

    def javaScriptConsoleMessage(self, level, message: str, line: int, source: str) -> None:
        log_level = _CONSOLE_LEVEL_TO_LOG.get(level, logging.INFO)
        _logger.log(log_level, "3D view JS console [%s:%d]: %s", source, line, message)


class Scene3DPanel(QWidget):
    # Emitted when the user clicks "Models..." - MainWindow owns
    # ModelManager (it needs the shared SQLite connection MainWindow's
    # other stores already use), so this panel only requests the dialog
    # rather than opening it directly, the same "panel requests, MainWindow
    # handles" pattern map_panel.py's own signals already use.
    models_dialog_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._web_view = QWebEngineView(self)
        # A dedicated, non-persistent profile with disk caching off - the
        # terrain tiles/imagery/scene.js this view reads change during
        # active development of this feature (regenerated tiles at the
        # exact same file:// path more than once already this session),
        # and a stale cached copy of an old, differently-sized tile is a
        # real, concrete way to get exactly the kind of "same tile fails
        # with a DIFFERENT garbage byte-length each time" symptom seen
        # live - a classic stale-cache signature, not something a content
        # fix alone can rule out. QWebEngineProfile(parent) with no
        # storage name is already non-persistent (Qt's own "off the
        # record" behavior); NoCache removes the in-memory HTTP cache
        # layer too.
        profile = QWebEngineProfile(self)
        profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.NoCache)
        self._web_view.setPage(_LoggingWebEnginePage(profile, self._web_view))
        # index.html is loaded from the local filesystem (file://) but
        # loads CesiumJS itself from a CDN (see index.html's own comment -
        # not yet vendored locally) - QtWebEngine's default security
        # policy blocks a local-content page from loading ANY remote
        # resource, which silently breaks the CDN <script> tag with no
        # visible error outside the browser console ("Cesium is not
        # defined" was the actual symptom found testing this). Needed
        # only because of that CDN reference; once Cesium is vendored
        # locally (tracked follow-up, see index.html) this stops being
        # necessary.
        self._web_view.settings().setAttribute(
            QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, True
        )

        # The only Python<->JS contact surface (see bridge.py's own
        # docstring) - registered under the name "bridge", which
        # scene.js's QWebChannel setup looks up by that exact string.
        self.bridge = Scene3DBridge(self)
        self._web_channel = QWebChannel(self._web_view.page())
        self._web_channel.registerObject("bridge", self.bridge)
        self._web_view.page().setWebChannel(self._web_channel)

        self._web_view.load(QUrl.fromLocalFile(_INDEX_HTML_PATH))

        self._models_button = QPushButton("Models...", self)
        self._models_button.clicked.connect(self.models_dialog_requested.emit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        button_row = QHBoxLayout()
        button_row.addWidget(self._models_button)
        button_row.addStretch(1)
        layout.addLayout(button_row)
        layout.addWidget(self._web_view)
