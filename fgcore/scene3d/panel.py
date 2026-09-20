"""Scene3DPanel - the 3D battlespace view (see PRD.md/architecture.md),
a peer of MapPanel/FlightGearViewContainer/ReplayPanel on the Flight
tab's view-switch stack, not a separate top-level tab - same pattern
MainWindow already uses for full-size views that can't overlap (Qt's
createWindowContainer docs: nothing can be drawn on top of an embedded
foreign window, hence a toggle rather than a split).

Stage 1a/1a+: embeds CesiumJS (via QWebEngineView) showing a globe with
imagery, a small real terrain patch, and working camera controls. No
entities, no Scene3DBridge yet - see architecture.md's staged build plan
for what each later stage adds.
"""

import logging
import os

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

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
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._web_view = QWebEngineView(self)
        self._web_view.setPage(_LoggingWebEnginePage(self._web_view))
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
        self._web_view.load(QUrl.fromLocalFile(_INDEX_HTML_PATH))

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._web_view)
