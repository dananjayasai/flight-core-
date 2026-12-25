"""Terrain views for the Properties windows (docs/superpowers/specs/
2026-12-14-stk-property-pages-d-design.md, sections 4.3 and 4.4):

- ground_height_lines: the two read-only lines on a Facility/Ship/Marine
  Position page (ground height under the site, antenna height above sea
  level), from the same terrain library and 0 m fallback line of sight
  uses.
- HorizonMaskPlot: a chart of an AzElMask's horizon (azimuth 0-360
  across, elevation angle up, terrain filled below the curve, dashed 0
  degree line), drawn with QPainter in the palette's colours.
- AzElMaskPage: the AzElMask page body: the chart, a summary line and a
  note. It asks for the mask each time it is shown, so it always shows
  the platform's applied position.

Qt only for the widgets; ground_height_lines and mask_summary are plain
functions so tests can check the text."""

from typing import Callable

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from fgcore.units import fmt
from fgcore.los.engine import AzElMask


def ground_height_lines(terrain, lat: float, lon: float, mast_height_m: float) -> tuple[str, str]:
    """(ground line, antenna line) for a platform at lat/lon with its
    antenna mast_height_m above the ground. terrain is the line-of-sight
    terrain library (has_coverage/height_m) or None when none is loaded;
    without coverage the ground counts as sea level, as line of sight
    does."""
    if terrain is not None and terrain.has_coverage(lat, lon):
        ground_m = terrain.height_m(lat, lon)
        ground = f"Ground height: {fmt(ground_m, 'height', 'm', places=1)} (terrain)"
    else:
        ground_m = 0.0
        ground = f"Ground height: no terrain data here (sea level, {fmt(0.0, 'height', 'm', places=0)}, is used)"
    return ground, f"Antenna height: {fmt(ground_m + mast_height_m, 'height', 'm', places=1)} above sea level"


def mask_summary(mask: AzElMask) -> str:
    """One line under the chart: the highest and lowest horizon angles
    with their azimuths, and whether DTED was found at the site."""
    profile = mask.horizon_profile()
    high_az, high_el = max(profile, key=lambda point: point[1])
    low_az, low_el = min(profile, key=lambda point: point[1])
    source = "DTED terrain" if mask.has_terrain else "no terrain data at the site: smooth earth"
    return (
        f"Highest: {high_el:.2f}° at azimuth {high_az:.0f}°.  Lowest: {low_el:.2f}° at azimuth {low_az:.0f}°.  "
        f"Antenna {fmt(mask.height_m, 'height', 'm', places=1)} above sea level, {source}."
    )


class HorizonMaskPlot(QWidget):
    """Azimuth across (0 at the left, 360 at the right, ticks every 45),
    elevation up. The vertical scale spans the profile's lowest to
    highest angle plus half a degree each side, always including 0. The
    terrain below the curve is filled with the highlight colour at low
    alpha; the curve itself is drawn in the highlight colour. profile is
    the [(azimuth_deg, elevation_deg), ...] list drawn, or empty with
    message shown instead (tests read both)."""

    _MARGIN_LEFT = 44
    _MARGIN_BOTTOM = 22
    _MARGIN = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(360, 200)
        self.profile: list[tuple[float, float]] = []
        self.message = "No mask"

    def set_profile(self, profile: list[tuple[float, float]], message: str = "") -> None:
        self.profile = list(profile)
        self.message = message
        self.update()

    def _scale(self) -> tuple[float, float]:
        """(bottom, top) elevation of the chart in degrees."""
        values = [el for _az, el in self.profile] + [0.0]
        return min(values) - 0.5, max(values) + 0.5

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        text_color = self.palette().color(QPalette.Text)
        curve_color = self.palette().color(QPalette.Highlight)
        painter.setPen(QPen(text_color, 1))
        if not self.profile:
            painter.drawText(QRectF(self.rect()), Qt.AlignCenter | Qt.TextWordWrap, self.message)
            return
        plot = QRectF(
            self._MARGIN_LEFT, self._MARGIN,
            self.width() - self._MARGIN_LEFT - self._MARGIN, self.height() - self._MARGIN - self._MARGIN_BOTTOM,
        )
        bottom, top = self._scale()

        def point(az: float, el: float) -> QPointF:
            return QPointF(plot.left() + plot.width() * az / 360.0,
                           plot.bottom() - plot.height() * (el - bottom) / (top - bottom))

        painter.drawRect(plot)
        for az in range(0, 361, 45):
            x = point(az, bottom).x()
            painter.drawText(QRectF(x - 20, plot.bottom() + 2, 40, 16), Qt.AlignCenter, f"{az}°")
        for el in (bottom, 0.0, top):
            y = point(0.0, el).y()
            painter.drawText(QRectF(0, y - 8, self._MARGIN_LEFT - 4, 16), Qt.AlignRight | Qt.AlignVCenter,
                             f"{el:.1f}°")
        painter.setPen(QPen(text_color, 1, Qt.DashLine))
        painter.drawLine(point(0.0, 0.0), point(360.0, 0.0))

        # The profile closed at 360 with its 0 degree value, so the curve
        # spans the full width.
        points = [point(az, el) for az, el in self.profile] + [point(360.0, self.profile[0][1])]
        terrain = QPainterPath(point(0.0, bottom))
        for p in points:
            terrain.lineTo(p)
        terrain.lineTo(point(360.0, bottom))
        terrain.closeSubpath()
        fill = QColor(curve_color)
        fill.setAlpha(70)
        painter.fillPath(terrain, fill)
        painter.setPen(QPen(curve_color, 2))
        for a, b in zip(points, points[1:]):
            painter.drawLine(a, b)


class AzElMaskPage(QWidget):
    """The AzElMask page: get_mask() returns the platform's mask as line
    of sight uses it (MainWindow._get_az_el_mask for the applied marker),
    or None when it can't be built. Rebuilt on every show, and by the
    Emitter window right after Apply so the chart never shows a stale mask.
    get_status() is the background builder's status text ("building", "ready ...", or ""); while it says
    "building" the page re-reads every 300 ms. viewshed_form (optional) is shown under the summary."""

    def __init__(self, get_mask: Callable[[], AzElMask | None], get_status: Callable[[], str] = lambda: "",
                 viewshed_form: QWidget | None = None, parent=None):
        super().__init__(parent)
        self._get_mask = get_mask
        self._get_status = get_status
        self.plot = HorizonMaskPlot()
        self.summary = QLabel()
        self.summary.setWordWrap(True)
        self.status = QLabel()
        self._retry = QTimer(self)
        self._retry.setSingleShot(True)
        self._retry.setInterval(300)
        self._retry.timeout.connect(self.refresh)
        note = QLabel(
            "The terrain horizon line of sight uses for this platform: for each azimuth, the lowest elevation "
            "angle a target must be above to be seen past terrain, out to the radio horizon of a 20 km-high target (about 600 km). It shows the applied position "
            "and mast height; Apply after changing them."
        )
        note.setWordWrap(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(note)
        layout.addWidget(self.plot, stretch=1)
        layout.addWidget(self.summary)
        layout.addWidget(self.status)
        if viewshed_form is not None:
            layout.addWidget(viewshed_form)

    def refresh(self) -> None:
        """Redraws the chart and texts from the mask and the builder status. While the status is
        "building" and the page is visible it schedules itself again, so the chart appears when done."""
        mask = self._get_mask()
        status = self._get_status()
        self.status.setText(f"Mask: {status}" if status else "")
        if status == "building" and self.isVisible():
            self._retry.start()
        if mask is None:
            building = status == "building"
            self.plot.set_profile([], "Mask: building in the background..." if building else
                                  "No mask: the terrain library is unavailable or the platform was deleted.")
            self.summary.setText("")
            return
        self.plot.set_profile(mask.horizon_profile())
        self.summary.setText(mask_summary(mask))

    def showEvent(self, event) -> None:
        self.refresh()
        super().showEvent(event)
