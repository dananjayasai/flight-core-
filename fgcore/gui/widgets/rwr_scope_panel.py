"""RwrScopePanel - a circular, cockpit-style RWR (Radar Warning Receiver)
scope: 8 pie-slice wedges around a center aircraft glyph, nose-up
(heading-relative - this widget never reads the SUT's actual compass
heading, since fgcore.los.antenna_array's octant_index is already
heading-relative). Shows only the SUT-RWR direction from sub-project B2
(fgcore.los.rwr) - whether the SUT's own antenna array currently detects
an emitter, and in which of its 8 octants. "Emitter RWR" (an emitter
detecting the SUT) has no scope of its own - it stays a table column on
the Emitters tab, since it's a different aircraft's own instrument for
every different emitter, not a single glanceable dial. See
docs/superpowers/specs/2026-09-30-rwr-scope-widget-design.md.

Plain QPainter rendering (paintEvent), matching
fgcore/gui/widgets/map_view.py's own approach - no QtWebEngine, no
compositor of its own, nothing to fight the way the 3D view's Chromium
backend did.
"""

import math

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QToolTip, QWidget

from fgcore.los.antenna_array import NUM_OCTANTS, octant_is_dorsal, resolve_octant

_OCTANT_WIDTH_DEG = 360.0 / NUM_OCTANTS


class RwrScopePanel(QWidget):
    _DORSAL_COLOR = QColor(60, 90, 130)
    _VENTRAL_COLOR = QColor(55, 55, 60)
    _ACTIVE_COLOR = QColor(220, 60, 50)
    _BORDER_COLOR = QColor(210, 210, 210)
    _CENTER_COLOR = QColor(235, 235, 235)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(160, 160)
        self._octant_labels: dict[int, list[str]] = {}

    def set_active_octants(self, octant_labels: dict[int, list[str]]) -> None:
        """octant_labels maps octant_index (0-7) -> the emitter label(s)
        (e.g. ["E1", "E3"], from EmitterIdentityRegistry) currently
        SUT-RWR-detected in that octant. An octant missing from this dict
        means no detection there right now. Called once per tick from
        MainWindow, the same way EmittersPanel.refresh() already is -
        replaces whatever was there before rather than merging."""
        self._octant_labels = octant_labels
        self.update()

    def _wedge_color(self, octant_index: int) -> QColor:
        if octant_index in self._octant_labels:
            return self._ACTIVE_COLOR
        return self._DORSAL_COLOR if octant_is_dorsal(octant_index) else self._VENTRAL_COLOR

    def _geometry(self) -> tuple[QPointF, float]:
        """Center point and ring radius for the widget's CURRENT size -
        shared by paintEvent and the hover-geometry methods below so the
        two never compute the circle differently."""
        side = min(self.width(), self.height())
        radius = side / 2.0 - 8.0
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        return center, max(radius, 1.0)

    def _octant_at_point(self, pos: QPoint) -> int | None:
        """Which octant (if any) contains pos, in this widget's own
        coordinates. Compass-style: 0 degrees is straight up (the nose),
        increasing clockwise - matching antenna_coverage()'s own
        convention exactly. Delegates the actual binning to
        fgcore.los.antenna_array.resolve_octant (heading=0, since this
        widget's own frame IS the nose-relative frame) instead of
        reimplementing the same round-to-nearest-octant formula, so the
        two can never silently drift apart."""
        center, radius = self._geometry()
        dx = pos.x() - center.x()
        dy = pos.y() - center.y()
        distance = math.hypot(dx, dy)
        if distance > radius:
            return None
        compass_angle_deg = math.degrees(math.atan2(dx, -dy)) % 360.0
        return resolve_octant(0.0, compass_angle_deg)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center, radius = self._geometry()
        rect = QPointF(center.x() - radius, center.y() - radius)
        pen = QPen(self._BORDER_COLOR)
        pen.setWidth(1)
        painter.setPen(pen)
        for octant_index in range(NUM_OCTANTS):
            start_angle_deg = 112.5 - octant_index * _OCTANT_WIDTH_DEG
            painter.setBrush(self._wedge_color(octant_index))
            painter.drawPie(
                int(rect.x()), int(rect.y()), int(radius * 2), int(radius * 2),
                round(start_angle_deg * 16), round(-_OCTANT_WIDTH_DEG * 16),
            )
        painter.setBrush(self._CENTER_COLOR)
        painter.setPen(Qt.PenStyle.NoPen)
        center_radius = max(radius * 0.08, 3.0)
        painter.drawEllipse(center, center_radius, center_radius)
        painter.end()

    def mouseMoveEvent(self, event) -> None:
        octant_index = self._octant_at_point(event.position().toPoint())
        labels = self._octant_labels.get(octant_index) if octant_index is not None else None
        if labels:
            QToolTip.showText(event.globalPosition().toPoint(), ", ".join(labels), self)
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)
