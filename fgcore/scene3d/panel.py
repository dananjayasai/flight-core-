"""Scene3DPanel - the 3D battlespace view (see PRD.md/architecture.md),
a peer of MapPanel/FlightGearViewContainer/ReplayPanel on the Flight
tab's view-switch stack, not a separate top-level tab - same pattern
MainWindow already uses for full-size views that can't overlap (Qt's
createWindowContainer docs: nothing can be drawn on top of an embedded
foreign window, hence a toggle rather than a split).

Stage 1a only: embeds CesiumJS (via QWebEngineView) showing a globe with
imagery and working camera controls, framed on the same India region the
2D map defaults to. No entities, no Scene3DBridge, no terrain elevation
yet - see architecture.md's staged build plan for what each later stage
adds.
"""

import os

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QVBoxLayout, QWidget

_WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
_INDEX_HTML_PATH = os.path.join(_WEB_DIR, "index.html")


class Scene3DPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._web_view = QWebEngineView(self)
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
