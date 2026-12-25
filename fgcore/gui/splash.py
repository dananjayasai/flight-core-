"""FlightCore's start-up splash screen.

Shown the moment QApplication exists, before the slow part of start-up
(importing the Welcome window and, through it, the whole app: about 700
Python modules, several seconds on a cold start). It closes when the
Welcome window appears.

What it shows: the FlightCore logo and name on the app's dark background,
a status line and a thin progress bar along the bottom. The bar follows the
imports: track_imports() puts a small finder at the front of sys.meta_path
that is asked about every module Python imports; it never finds anything
itself (returns None, so Python's normal finders load the module), but on
every tenth module it moves the bar to (modules loaded so far / modules a
full start-up loads) and lets the splash repaint. Nothing is downloaded:
the logo is fgcore/gui/icons/flightcore_logo.png.
"""

from __future__ import annotations

import sys
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import QEventLoop, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen

LOGO_PATH = Path(__file__).resolve().parent / "icons" / "flightcore_logo.png"
WIDTH, HEIGHT = 520, 300
# sys.modules holds about this many modules once the Welcome window can open
# (measured 2026-12-25: 677). ponytail: a fixed estimate - if the app grows
# or shrinks a lot the bar just stops at 95% a little early or jumps at the
# end; measure again and update it then.
EXPECTED_MODULES = 680
# The bar never passes this while imports run; the last step fills it.
_IMPORT_CAP = 0.95
# The bar moves (and the splash repaints) once per this many new modules.
_STEP_MODULES = 10

_BACKGROUND_TOP = QColor("#101a26")     # the theme's panel colour...
_BACKGROUND_BOTTOM = QColor("#070b11")  # ...fading to its window colour
_ACCENT = QColor("#52dcf5")             # the theme's cyan accent
_TEXT = QColor("#dce6ef")               # the theme's text colour
_DIM_TEXT = QColor("#7f93a6")
_TRACK = QColor("#182635")


def _background() -> QPixmap:
    """The splash picture without the status line and bar: a dark vertical
    gradient with a 1 px accent border, the logo (112 px) near the top and
    "FlightCore" with a one-line description under it. A missing logo file
    just leaves its space empty."""
    pixmap = QPixmap(WIDTH, HEIGHT)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    gradient = QLinearGradient(0, 0, 0, HEIGHT)
    gradient.setColorAt(0.0, _BACKGROUND_TOP)
    gradient.setColorAt(1.0, _BACKGROUND_BOTTOM)
    painter.fillRect(pixmap.rect(), gradient)
    painter.setPen(_ACCENT)
    painter.drawRect(0, 0, WIDTH - 1, HEIGHT - 1)
    logo = QPixmap(str(LOGO_PATH))
    if not logo.isNull():
        size = 112
        painter.drawPixmap((WIDTH - size) // 2, 28, logo.scaled(size, size, Qt.KeepAspectRatio,
                                                                 Qt.SmoothTransformation))
    painter.setPen(_TEXT)
    painter.setFont(QFont("Segoe UI", 24, QFont.Bold))
    painter.drawText(QRectF(0, 148, WIDTH, 44), Qt.AlignCenter, "FlightCore")
    painter.setPen(_DIM_TEXT)
    painter.setFont(QFont("Segoe UI", 10))
    painter.drawText(QRectF(0, 190, WIDTH, 24), Qt.AlignCenter, "Flight-test scenario workstation")
    painter.end()
    return pixmap


class Splash(QSplashScreen):
    """The splash window. set_progress(fraction, message) moves the bar
    (0.0-1.0, clamped) and, when message is given, changes the status
    line; both show at once. Clicking the splash hides it (QSplashScreen's
    own behaviour), which does no harm: start-up carries on."""

    def __init__(self) -> None:
        super().__init__(_background())
        self.fraction = 0.0
        self.status = "Starting..."

    def set_progress(self, fraction: float, message: str | None = None) -> None:
        self.fraction = min(max(fraction, 0.0), 1.0)
        if message is not None:
            self.status = message
        self.repaint()
        # Lets Windows see the app is alive (no "Not responding" ghost during
        # a long import) without running any button or key handler.
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def drawContents(self, painter: QPainter) -> None:
        """Draws the status line and the progress bar over the background:
        the status text above a 4 px bar 32 px in from each side, its
        track in the theme's dark blue and its filled part in the accent."""
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(_DIM_TEXT)
        painter.setFont(QFont("Segoe UI", 9))
        painter.drawText(QRectF(32, HEIGHT - 58, WIDTH - 64, 20), Qt.AlignLeft | Qt.AlignVCenter, self.status)
        track = QRectF(32, HEIGHT - 32, WIDTH - 64, 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(_TRACK)
        painter.drawRoundedRect(track, 2, 2)
        if self.fraction > 0.0:
            painter.setBrush(_ACCENT)
            painter.drawRoundedRect(QRectF(track.x(), track.y(), track.width() * self.fraction, track.height()), 2, 2)


class _ImportCounter:
    """A sys.meta_path finder that only watches: Python asks it about every
    import first; it moves the splash's bar every _STEP_MODULES new modules
    and returns None so the normal finders load the module."""

    def __init__(self, splash: Splash) -> None:
        self._splash = splash
        self._start = len(sys.modules)
        self._last = self._start
        self._busy = False

    def find_spec(self, name, path=None, target=None):
        loaded = len(sys.modules)
        # _busy stops a repaint that itself imports something from calling
        # back in here while the first call is still drawing.
        if loaded - self._last >= _STEP_MODULES and not self._busy:
            self._busy = True
            try:
                self._last = loaded
                span = max(EXPECTED_MODULES - self._start, 1)
                self._splash.set_progress(min(_IMPORT_CAP, (loaded - self._start) / span))
            finally:
                self._busy = False
        return None


@contextmanager
def track_imports(splash: Splash):
    """While the with-block runs, the splash's bar follows the imports;
    the finder is removed afterwards even if an import fails."""
    counter = _ImportCounter(splash)
    sys.meta_path.insert(0, counter)
    try:
        yield
    finally:
        sys.meta_path.remove(counter)
