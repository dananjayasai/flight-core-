"""RwrScopePanel - a circular, plan-position radar-style scope centered
on the SUT: every placed emitter is plotted at its real compass bearing
and slant range (nose-up, heading-relative), with concentric range rings
and a dropdown to change how far out the scope reaches (up to 640 km).
No rotating sweep line and no detection filtering - if an emitter is
within the selected range, it's shown, the way a real radar's plan-
position indicator just shows what's out there rather than simulating a
particular receiver's detection physics.

This replaces the earlier passive-RWR-only display from sub-project B3
(docs/superpowers/specs/2026-09-30-rwr-scope-widget-design.md), which
only showed the SUT's own 8-antenna array's binary yes/no detection per
octant via fgcore.los.antenna_array/fgcore.los.rwr. That passive-RWR
engine is untouched and still real - it still drives the Emitters panel's
SUT RWR/Emitter RWR columns - it simply no longer has a scope of its
own; this window shows true emitter positions instead, which is what was
actually asked for.

Plain QPainter rendering (paintEvent), matching
fgcore/gui/widgets/map_view.py's own approach - no QtWebEngine, no
compositor of its own, nothing to fight the way the removed 3D view's
Chromium backend did.
"""

import math
from dataclasses import dataclass

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QToolTip, QVBoxLayout, QWidget

from fgcore.gui.unit_widgets import UNITS_NOTIFIER
from fgcore.mapping.models import MarkerKind
from fgcore.units import fmt, fmt_round

# Classic radar doubling-range-ring presets, capped at the 640 km the
# user asked for as the widest useful scope range for this app's scale
# of scenario (beyond that, terrain/radio-horizon limits make most
# emitters unreachable anyway).
RANGE_PRESETS_KM: tuple[float, ...] = (10.0, 20.0, 40.0, 80.0, 160.0, 320.0, 640.0)
DEFAULT_RANGE_KM = 80.0

_NUM_RANGE_RINGS = 4

_KIND_COLOR = {
    MarkerKind.EMITTER_AIRBORNE: QColor(235, 90, 70),
    MarkerKind.EMITTER_STATIC: QColor(90, 170, 235),
    MarkerKind.EMITTER_MARINE: QColor(90, 220, 140),
    MarkerKind.EMITTER_SHIP: QColor(220, 190, 70),
}
_DEFAULT_BLIP_COLOR = QColor(200, 200, 200)


@dataclass
class RadarBlip:
    """One emitter's position as seen from the SUT, for this scope.
    azimuth_deg is a true compass bearing (0 = north, clockwise) FROM
    THE SUT TO the emitter - MainWindow._update_los_readings computes
    this itself rather than reusing AccessReading.azimuth_deg, because
    that field's direction convention flips depending on which LOS check
    produced it (SUT-to-emitter for the airborne straight-line check,
    emitter-to-SUT for the ground/marine/ship AzElMask check - see
    fgcore/los/engine.py's check_access_straight_line vs.
    check_access_from_mask) - a single independently-computed bearing
    avoids that mismatch entirely instead of branching on emitter kind
    here too."""

    azimuth_deg: float
    range_km: float
    label: str
    kind: MarkerKind


class _RadarCanvas(QWidget):
    """The actual circular plot (range rings + blips), split out from
    RwrScopePanel so the range dropdown above it gets its own row in the
    layout instead of competing with this widget's own paintEvent rect."""

    _RING_COLOR = QColor(70, 100, 80)
    _BACKGROUND_COLOR = QColor(12, 26, 18)
    _CENTER_COLOR = QColor(235, 235, 235)
    _LABEL_COLOR = QColor(175, 200, 180)
    _NOSE_COLOR = QColor(90, 120, 95)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(160, 160)
        self._blips: dict[int, RadarBlip] = {}
        self._range_km = DEFAULT_RANGE_KM

    def set_blips(self, blips: dict[int, RadarBlip]) -> None:
        self._blips = blips
        self.update()

    def set_range_km(self, range_km: float) -> None:
        self._range_km = range_km
        self.update()

    def _geometry(self) -> tuple[QPointF, float]:
        """Center point and ring radius for the widget's CURRENT size -
        shared by paintEvent and the hover hit-test below so the two
        never compute the circle differently."""
        side = min(self.width(), self.height())
        radius = side / 2.0 - 10.0
        center = QPointF(self.width() / 2.0, self.height() / 2.0)
        return center, max(radius, 1.0)

    def _blip_point(self, center: QPointF, radius: float, blip: "RadarBlip") -> QPointF | None:
        """Pixel position for one blip, or None if it's beyond the
        currently selected range - dropped entirely (off-scope) rather
        than clamped to the ring's edge, which would misleadingly show a
        far emitter as if it were just outside the max range."""
        if self._range_km <= 0 or blip.range_km > self._range_km:
            return None
        scale = radius * (blip.range_km / self._range_km)
        angle_rad = math.radians(blip.azimuth_deg)
        return QPointF(
            center.x() + scale * math.sin(angle_rad),
            center.y() - scale * math.cos(angle_rad),
        )

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center, radius = self._geometry()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._BACKGROUND_COLOR)
        painter.drawEllipse(center, radius, radius)

        ring_pen = QPen(self._RING_COLOR)
        ring_pen.setWidth(1)
        painter.setPen(ring_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for ring in range(1, _NUM_RANGE_RINGS + 1):
            ring_radius = radius * ring / _NUM_RANGE_RINGS
            painter.drawEllipse(center, ring_radius, ring_radius)

        nose_pen = QPen(self._NOSE_COLOR)
        nose_pen.setWidth(1)
        painter.setPen(nose_pen)
        painter.drawLine(center, QPointF(center.x(), center.y() - radius))

        painter.setPen(self._LABEL_COLOR)
        for ring in range(1, _NUM_RANGE_RINGS + 1):
            ring_radius = radius * ring / _NUM_RANGE_RINGS
            ring_range_km = self._range_km * ring / _NUM_RANGE_RINGS
            painter.drawText(QPointF(center.x() + 3, center.y() - ring_radius - 2), f"{ring_range_km:.0f}")

        for blip in self._blips.values():
            point = self._blip_point(center, radius, blip)
            if point is None:
                continue
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(_KIND_COLOR.get(blip.kind, _DEFAULT_BLIP_COLOR))
            painter.drawEllipse(point, 4.0, 4.0)
            painter.setPen(self._LABEL_COLOR)
            painter.drawText(QPointF(point.x() + 5, point.y() - 5), blip.label)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._CENTER_COLOR)
        center_radius = max(radius * 0.05, 3.0)
        painter.drawEllipse(center, center_radius, center_radius)
        painter.end()

    def mouseMoveEvent(self, event) -> None:
        center, radius = self._geometry()
        pos = event.position()
        hit_text = None
        for blip in self._blips.values():
            point = self._blip_point(center, radius, blip)
            if point is None:
                continue
            if math.hypot(pos.x() - point.x(), pos.y() - point.y()) <= 6.0:
                hit_text = f"{blip.label} - {fmt(blip.range_km, 'distance', 'km', places=1)}"
                break
        if hit_text:
            QToolTip.showText(event.globalPosition().toPoint(), hit_text, self)
        else:
            QToolTip.hideText()
        super().mouseMoveEvent(event)


class RwrScopePanel(QWidget):
    """Range dropdown + the _RadarCanvas plot underneath it. MainWindow
    only ever talks to this outer widget (set_blips/set_range_km), the
    same way it always has - the split into a separate canvas widget is
    an internal detail."""

    def __init__(self, parent=None, on_range_changed=None):
        super().__init__(parent)
        self._on_range_changed = on_range_changed

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Range:"))
        self._range_combo = QComboBox()
        for preset_km in RANGE_PRESETS_KM:
            self._range_combo.addItem(fmt_round(preset_km, "distance", "km"), preset_km)
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self._range_combo.setCurrentIndex(RANGE_PRESETS_KM.index(DEFAULT_RANGE_KM))
        self._range_combo.currentIndexChanged.connect(self._on_combo_changed)
        controls.addWidget(self._range_combo)
        controls.addStretch(1)
        layout.addLayout(controls)

        self._canvas = _RadarCanvas()
        layout.addWidget(self._canvas, stretch=1)

    def set_blips(self, blips: dict[int, RadarBlip]) -> None:
        """Called once per telemetry tick from MainWindow - replaces
        whatever was there before rather than merging, same convention
        as the dock/float toggle's other per-tick panel updates."""
        self._canvas.set_blips(blips)

    def set_range_km(self, range_km: float) -> None:
        """Programmatic set (MainWindow restoring a persisted setting at
        startup) - updates the dropdown to match without re-firing
        on_range_changed, since this is MainWindow telling the widget
        its own prior state back, not a new user choice."""
        self._range_combo.blockSignals(True)
        if range_km in RANGE_PRESETS_KM:
            self._range_combo.setCurrentIndex(RANGE_PRESETS_KM.index(range_km))
        self._range_combo.blockSignals(False)
        self._canvas.set_range_km(range_km)

    def _on_units_changed(self, _units=None) -> None:
        """The scenario's units changed: the range presets relabelled."""
        for index, preset_km in enumerate(RANGE_PRESETS_KM):
            self._range_combo.setItemText(index, fmt_round(preset_km, "distance", "km"))

    def _on_combo_changed(self, _index: int) -> None:
        range_km = self._range_combo.currentData()
        self._canvas.set_range_km(range_km)
        if self._on_range_changed is not None:
            self._on_range_changed(range_km)
