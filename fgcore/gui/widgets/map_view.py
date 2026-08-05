"""Custom-painted 2D map widget with a user-loadable background image.

No online map tiles are fetched. Instead, the background is whatever
raster image the user loads via MapView.set_background_image(), placed
according to the geographic bounds (lat/lon of its edges) the user
supplies. Everything else (flight path trail, aircraft icon, markers,
range rings, graticule) is drawn with QPainter on top, using a simple
equirectangular projection with a cosine latitude correction so shapes
don't look stretched east-west.

Mouse wheel zooms toward the cursor; left-drag pans.
"""

import math
from collections import deque
from itertools import islice

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QMenu, QWidget

from fgcore.mapping.models import MapMarker, MarkerKind

# (menu label, MarkerKind) for the right-click "Add Emitter" submenu -
# order matches how the user described the four types.
_EMITTER_MENU_KINDS = (
    ("Static Emitter", MarkerKind.EMITTER_STATIC),
    ("Airborne Emitter", MarkerKind.EMITTER_AIRBORNE),
    ("Marine Emitter", MarkerKind.EMITTER_MARINE),
    ("Ship Emitter", MarkerKind.EMITTER_SHIP),
)

_MIN_SCALE = 4.0
_MAX_SCALE = 4000.0
# At the ~10 Hz telemetry rate, this covers a full hour of flight - cheap to
# retain (a deque of (lat, lon) tuples), unlike the cost of drawing that many
# segments (see _TRAIL_MAX_SEGMENTS below, which handles that separately).
_TRAIL_MAXLEN = 36000
# _paint_trail draws each segment with its own pen color for the fade
# effect, so drawing all _TRAIL_MAXLEN points every paintEvent (up to
# several times a second) was the map's main source of stutter on a long
# flight. Decimating to an evenly-spaced subset keeps the drawn shape
# visually identical (a great-circle-ish arc doesn't need every 0.1s
# sample to look smooth) while capping draw calls regardless of flight
# length.
_TRAIL_MAX_SEGMENTS = 400
_KM_PER_DEG_LAT = 111.0

# Used only until the user loads a custom map image: this app's airport
# preload (fgcore/data/major_airports.csv) and default test flights are
# India-scoped (see scripts/build_airport_list.py --icao-prefix), so the
# default view frames India rather than the whole world - covers all four
# ICAO regions (VA/VE/VI/VO) with a small margin, instead of starting
# zoomed out to a scale where every marker overlaps. Also the bounds
# scripts/fetch_india_map.py fetches imagery for and main_window.py
# auto-loads that image with - keep all three in sync.
INDIA_BOUNDS = {"min_lat": 6.0, "max_lat": 37.5, "min_lon": 67.5, "max_lon": 98.0}
_NEUTRAL_BOUNDS = INDIA_BOUNDS

_MARKER_COLORS = {
    MarkerKind.WAYPOINT: QColor(90, 170, 255),
    MarkerKind.DESTINATION: QColor(90, 230, 130),
    MarkerKind.AIRPORT: QColor(255, 200, 60),
    MarkerKind.EMITTER_STATIC: QColor(255, 90, 90),
    MarkerKind.EMITTER_AIRBORNE: QColor(255, 160, 60),
    MarkerKind.EMITTER_MARINE: QColor(120, 200, 255),
    MarkerKind.EMITTER_SHIP: QColor(190, 150, 255),
}

# Airport markers are bulk-preloaded (thousands of them, see
# fgcore/mapping/airports.py) - only label them once zoomed in enough that
# they're not on top of each other, otherwise the map is unreadable text soup.
_AIRPORT_LABEL_MIN_PX_PER_DEG_LAT = 120.0

# Margin (px) added around the widget rect for the offscreen-marker cull, so
# a marker's glyph/label doesn't visibly pop in right at the viewport edge.
_CULL_MARGIN_PX = 40.0

# Top-down airplane silhouette (nose at -Y, matches heading 0 = up) drawn at
# the aircraft's position/heading - fuselage, swept wings, tail with a
# horizontal stabilizer, rather than the plain dart shape this replaced.
_AIRCRAFT_ICON = QPolygonF(
    [
        QPointF(0, -14),
        QPointF(2.5, -7),
        QPointF(13, 1),
        QPointF(13, 4),
        QPointF(3, 1),
        QPointF(3, 9),
        QPointF(7, 13),
        QPointF(7, 15),
        QPointF(0, 12.5),
        QPointF(-7, 15),
        QPointF(-7, 13),
        QPointF(-3, 9),
        QPointF(-3, 1),
        QPointF(-13, 4),
        QPointF(-13, 1),
        QPointF(-2.5, -7),
    ]
)


class MapView(QWidget):
    hover_position_changed = Signal(float, float)
    # Escape key while this widget has focus - meaningful only while it's
    # been reparented into a fullscreen host by MapPanel; harmless no-op
    # signal otherwise (MapPanel only acts on it when actually fullscreen).
    escape_pressed = Signal()
    # Right-click "Add Waypoint Here" / "Add Emitter" context menu - the way
    # points get added to the map (see contextMenuEvent).
    waypoint_context_requested = Signal(float, float)  # lat, lon
    emitter_context_requested = Signal(float, float, object)  # lat, lon, MarkerKind

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 300)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)

        self._background_pixmap: QPixmap | None = None
        self._background_bounds: dict | None = None
        self._markers: list[MapMarker] = []
        self._trail: deque[tuple[float, float]] = deque(maxlen=_TRAIL_MAXLEN)
        self._aircraft_pos: tuple[float, float] | None = None
        self._aircraft_heading = 0.0
        self._has_aircraft = False
        self._show_aircraft_trail = True
        self._show_markers = True
        # "Lock Map" - disables wheel-zoom and drag-pan so the view can't be
        # nudged by an accidental scroll/drag; +/- buttons and Reset
        # View/Center on Aircraft still work, since those are deliberate.
        self._locked = False

        # The currently active navigation target (set by "Fly To" or a
        # Route Manager destination) - drawn as a dashed line from the
        # aircraft to it, so it's visually obvious where the aircraft is
        # actually headed instead of having to trust the autopilot state.
        self._target_pos: tuple[float, float] | None = None
        self._target_label = ""

        self._center_lat = (_NEUTRAL_BOUNDS["min_lat"] + _NEUTRAL_BOUNDS["max_lat"]) / 2
        self._center_lon = (_NEUTRAL_BOUNDS["min_lon"] + _NEUTRAL_BOUNDS["max_lon"]) / 2
        self._px_per_deg_lat = 20.0
        self._fitted_once = False

        self._drag_anchor_pos: QPointF | None = None
        self._drag_anchor_latlon: tuple[float, float] | None = None

        # Background/graticule/markers (thousands of them once airports are
        # loaded) only change on pan/zoom/marker-list updates, not on every
        # telemetry sample - redrawing all of it at the 10Hz telemetry rate
        # was the map's main source of lag. Cached here and only rebuilt
        # when _invalidate_static() is called; the trail/aircraft/scale bar
        # (cheap, and do change every telemetry sample) are drawn fresh on
        # top of the cache each paintEvent.
        self._static_pixmap: QPixmap | None = None
        self._static_dirty = True
        self._static_render_center = (self._center_lat, self._center_lon)
        self._static_render_scale = self._px_per_deg_lat

    # -- public API -------------------------------------------------------------

    def set_background_image(self, image_path: str, bounds: dict) -> None:
        """Loads a user-supplied raster image as the map background.

        bounds must have min_lat/max_lat/min_lon/max_lon keys giving the
        geographic coordinates of the image's edges.
        """
        pixmap = QPixmap(image_path)
        if pixmap.isNull():
            raise ValueError(f"Could not load image as a map background: {image_path}")
        self._background_pixmap = pixmap
        self._background_bounds = bounds
        self.reset_view()

    def clear_background_image(self) -> None:
        self._background_pixmap = None
        self._background_bounds = None
        self.reset_view()

    def _invalidate_static(self) -> None:
        self._static_dirty = True
        self.update()

    def set_aircraft_position(self, lat: float, lon: float, heading_deg: float) -> None:
        self._aircraft_pos = (lat, lon)
        self._aircraft_heading = heading_deg
        self._has_aircraft = True
        self._trail.append((lat, lon))
        self.update()

    def clear_trail(self) -> None:
        self._trail.clear()
        self.update()

    def set_active_target(self, lat: float, lon: float, label: str) -> None:
        self._target_pos = (lat, lon)
        self._target_label = label
        self.update()

    def clear_active_target(self) -> None:
        self._target_pos = None
        self._target_label = ""
        self.update()

    def set_markers(self, markers: list[MapMarker]) -> None:
        self._markers = markers
        self._invalidate_static()

    def set_show_aircraft_trail(self, enabled: bool) -> None:
        self._show_aircraft_trail = enabled
        self.update()

    def set_show_markers(self, enabled: bool) -> None:
        self._show_markers = enabled
        self._invalidate_static()

    def reset_view(self) -> None:
        b = self._background_bounds or _NEUTRAL_BOUNDS
        lat_span = b["max_lat"] - b["min_lat"]
        lon_span = b["max_lon"] - b["min_lon"]
        self._center_lat = (b["min_lat"] + b["max_lat"]) / 2
        self._center_lon = (b["min_lon"] + b["max_lon"]) / 2

        margin = 0.9
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        scale_for_height = (h * margin) / lat_span
        cos_factor = max(0.15, math.cos(math.radians(self._center_lat)))
        scale_for_width = (w * margin) / (lon_span * cos_factor)
        self._px_per_deg_lat = max(_MIN_SCALE, min(_MAX_SCALE, min(scale_for_height, scale_for_width)))
        self._fitted_once = True
        self._invalidate_static()

    def center_on_aircraft(self) -> None:
        if self._aircraft_pos is None:
            return
        self._center_lat, self._center_lon = self._aircraft_pos
        self._invalidate_static()

    def set_locked(self, locked: bool) -> None:
        self._locked = locked

    def is_locked(self) -> bool:
        return self._locked

    def zoom_by(self, factor: float) -> None:
        """Zooms toward the widget's current center - shared by the +/-
        buttons; wheelEvent implements the same scale change but anchored
        at the cursor instead (see wheelEvent)."""
        if self._locked:
            return
        self._px_per_deg_lat = max(_MIN_SCALE, min(_MAX_SCALE, self._px_per_deg_lat * factor))
        self._invalidate_static()

    # -- projection ---------------------------------------------------------

    def _px_per_deg_lon(self) -> float:
        return self._px_per_deg_lat * max(0.15, math.cos(math.radians(self._center_lat)))

    def _to_pixel(self, lat: float, lon: float) -> QPointF:
        scale_x = self._px_per_deg_lon()
        px = self.width() / 2 + (lon - self._center_lon) * scale_x
        py = self.height() / 2 - (lat - self._center_lat) * self._px_per_deg_lat
        return QPointF(px, py)

    def _to_latlon(self, point: QPointF) -> tuple[float, float]:
        scale_x = self._px_per_deg_lon()
        lon = self._center_lon + (point.x() - self.width() / 2) / scale_x
        lat = self._center_lat - (point.y() - self.height() / 2) / self._px_per_deg_lat
        return lat, lon

    # -- Qt events ------------------------------------------------------------

    def showEvent(self, event) -> None:
        if not self._fitted_once:
            self.reset_view()
        super().showEvent(event)

    def resizeEvent(self, event) -> None:
        if not self._fitted_once:
            self.reset_view()
        super().resizeEvent(event)

    def wheelEvent(self, event) -> None:
        if self._locked:
            return
        anchor_lat, anchor_lon = self._to_latlon(event.position())
        factor = 1.15 if event.angleDelta().y() > 0 else (1 / 1.15)
        self._px_per_deg_lat = max(_MIN_SCALE, min(_MAX_SCALE, self._px_per_deg_lat * factor))

        scale_x = self._px_per_deg_lon()
        cx, cy = event.position().x(), event.position().y()
        self._center_lon = anchor_lon - (cx - self.width() / 2) / scale_x
        self._center_lat = anchor_lat - (self.height() / 2 - cy) / self._px_per_deg_lat
        self._invalidate_static()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and not self._locked:
            self._drag_anchor_pos = event.position()
            self._drag_anchor_latlon = self._to_latlon(event.position())

    def mouseMoveEvent(self, event) -> None:
        lat, lon = self._to_latlon(event.position())
        self.hover_position_changed.emit(lat, lon)

        if self._drag_anchor_pos is not None and (event.buttons() & Qt.LeftButton):
            anchor_lat, anchor_lon = self._drag_anchor_latlon
            scale_x = self._px_per_deg_lon()
            self._center_lon = anchor_lon - (event.position().x() - self.width() / 2) / scale_x
            self._center_lat = anchor_lat - (self.height() / 2 - event.position().y()) / self._px_per_deg_lat
            # Scale is unchanged during a pan, so paintEvent can cheaply
            # translate the existing static-layer cache instead of
            # rebuilding it (thousands of markers) on every mouse-move -
            # _invalidate_static() forces a real rebuild once dragging stops.
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            if self._drag_anchor_pos is not None:
                self._invalidate_static()
            self._drag_anchor_pos = None
            self._drag_anchor_latlon = None

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.escape_pressed.emit()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event) -> None:
        lat, lon = self._to_latlon(event.pos())
        menu = QMenu(self)
        add_waypoint_action = menu.addAction("Add Waypoint Here")
        emitter_menu = menu.addMenu("Add Emitter")
        emitter_actions = {}
        for label, kind in _EMITTER_MENU_KINDS:
            emitter_actions[emitter_menu.addAction(label)] = kind

        chosen = menu.exec(event.globalPos())
        if chosen is None:
            return
        if chosen is add_waypoint_action:
            self.waypoint_context_requested.emit(lat, lon)
        elif chosen in emitter_actions:
            self.emitter_context_requested.emit(lat, lon, emitter_actions[chosen])

    # -- painting -------------------------------------------------------------

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        needs_rebuild = (
            self._static_dirty
            or self._static_pixmap is None
            or self._static_pixmap.size() != self.size()
            or self._static_render_scale != self._px_per_deg_lat
        )
        if needs_rebuild:
            self._rebuild_static_layer()
            painter.drawPixmap(0, 0, self._static_pixmap)
        else:
            # Pure pan since the cache was rendered (scale unchanged): shift
            # the cached image by the pixel delta instead of re-rendering
            # every marker. Corrected by a full rebuild once dragging stops.
            render_lat, render_lon = self._static_render_center
            dx = -(self._center_lon - render_lon) * self._px_per_deg_lon()
            dy = (self._center_lat - render_lat) * self._px_per_deg_lat
            painter.drawPixmap(QPointF(dx, dy), self._static_pixmap)

        if self._show_aircraft_trail:
            self._paint_trail(painter)
            self._paint_aircraft(painter)
        self._paint_target_line(painter)
        self._paint_scale_bar(painter)

    def _rebuild_static_layer(self) -> None:
        pixmap = QPixmap(self.size())
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        self._paint_background(painter)
        self._paint_background_image(painter)
        self._paint_graticule(painter)
        if self._show_markers:
            self._paint_markers(painter)
        painter.end()

        self._static_pixmap = pixmap
        self._static_render_center = (self._center_lat, self._center_lon)
        self._static_render_scale = self._px_per_deg_lat
        self._static_dirty = False

    def _paint_background(self, painter: QPainter) -> None:
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0.0, QColor(12, 24, 40))
        gradient.setColorAt(1.0, QColor(5, 10, 18))
        painter.fillRect(self.rect(), QBrush(gradient))

    def _paint_graticule(self, painter: QPainter) -> None:
        pen = QPen(QColor(255, 255, 255, 22))
        pen.setWidth(1)
        painter.setPen(pen)
        font = QFont()
        font.setPointSize(7)
        painter.setFont(font)

        # iterate a lat/lon grid every 5 degrees, sized to whatever map is loaded
        b = self._background_bounds or _NEUTRAL_BOUNDS
        lat_start = int(math.floor(b["min_lat"] / 5) * 5)
        lat_end = int(math.ceil(b["max_lat"] / 5) * 5)
        lon_start = int(math.floor(b["min_lon"] / 5) * 5)
        lon_end = int(math.ceil(b["max_lon"] / 5) * 5)

        for lat in range(lat_start, lat_end + 1, 5):
            p1 = self._to_pixel(lat, b["min_lon"])
            p2 = self._to_pixel(lat, b["max_lon"])
            painter.drawLine(p1, p2)
        for lon in range(lon_start, lon_end + 1, 5):
            p1 = self._to_pixel(b["min_lat"], lon)
            p2 = self._to_pixel(b["max_lat"], lon)
            painter.drawLine(p1, p2)

    def _paint_background_image(self, painter: QPainter) -> None:
        if self._background_pixmap is None or self._background_bounds is None:
            self._paint_no_map_message(painter)
            return
        b = self._background_bounds
        top_left = self._to_pixel(b["max_lat"], b["min_lon"])
        bottom_right = self._to_pixel(b["min_lat"], b["max_lon"])
        target = QRectF(top_left, bottom_right)
        painter.drawPixmap(target, self._background_pixmap, QRectF(self._background_pixmap.rect()))

    def _paint_no_map_message(self, painter: QPainter) -> None:
        painter.setPen(QPen(QColor(255, 255, 255, 140)))
        font = QFont()
        font.setPointSize(11)
        painter.setFont(font)
        painter.drawText(self.rect(), Qt.AlignCenter, "No map loaded.\nUse \"Load Map...\" to add a custom map image.")

    def _paint_trail(self, painter: QPainter) -> None:
        raw_points = self._trail
        raw_len = len(raw_points)
        if raw_len < 2:
            return
        # islice only materializes the strided subset - unlike
        # list(raw_points)[::stride], this doesn't first copy all
        # _TRAIL_MAXLEN points just to throw most of them away, which
        # defeats the point of decimating draw calls per paintEvent.
        stride = max(1, raw_len // _TRAIL_MAX_SEGMENTS)
        points = list(islice(raw_points, 0, None, stride))
        # Always keep the most recent point (deque's O(1) end access) in
        # the decimated set so the trail's leading edge never visibly lags
        # behind the aircraft icon while it's still building up.
        last_point = raw_points[-1]
        if points[-1] != last_point:
            points.append(last_point)
        n = len(points)
        pen = QPen()
        pen.setWidth(2)
        painter.setBrush(Qt.NoBrush)
        for i in range(1, n):
            alpha = int(60 + 195 * (i / n))
            color = QColor(255, 190, 60, alpha)
            pen.setColor(color)
            painter.setPen(pen)
            p1 = self._to_pixel(*points[i - 1])
            p2 = self._to_pixel(*points[i])
            painter.drawLine(p1, p2)

    def _paint_aircraft(self, painter: QPainter) -> None:
        if not self._has_aircraft:
            return
        pos = self._to_pixel(*self._aircraft_pos)

        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(255, 255, 255, 40)))
        painter.drawEllipse(pos, 16, 16)

        painter.translate(pos)
        painter.rotate(self._aircraft_heading)
        painter.setPen(QPen(QColor(20, 30, 40), 1))
        painter.setBrush(QBrush(QColor(255, 255, 255)))
        painter.drawPolygon(_AIRCRAFT_ICON)
        painter.restore()

    def _paint_target_line(self, painter: QPainter) -> None:
        if self._target_pos is None or not self._has_aircraft:
            return
        start = self._to_pixel(*self._aircraft_pos)
        end = self._to_pixel(*self._target_pos)

        pen = QPen(QColor(90, 230, 130, 210))
        pen.setWidth(2)
        pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        painter.drawLine(start, end)

        painter.setPen(QPen(QColor(90, 230, 130)))
        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)
        mid = QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)
        painter.drawText(mid + QPointF(6, -6), self._target_label)

    def _paint_markers(self, painter: QPainter) -> None:
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)

        cull_rect = self.rect().adjusted(
            -_CULL_MARGIN_PX, -_CULL_MARGIN_PX, _CULL_MARGIN_PX, _CULL_MARGIN_PX
        )
        for marker in self._markers:
            pos = self._to_pixel(marker.lat, marker.lon)
            if not cull_rect.contains(pos.toPoint()):
                continue
            color = _MARKER_COLORS[marker.kind]

            if marker.kind.is_emitter and marker.range_km:
                radius_px = (marker.range_km / _KM_PER_DEG_LAT) * self._px_per_deg_lat
                pen = QPen(color, 1, Qt.DashLine)
                painter.setPen(pen)
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(pos, radius_px, radius_px)

            painter.setPen(QPen(QColor(10, 10, 10, 180), 1))
            painter.setBrush(QBrush(color))
            self._draw_marker_glyph(painter, marker.kind, pos)

            if marker.kind is MarkerKind.AIRPORT and self._px_per_deg_lat < _AIRPORT_LABEL_MIN_PX_PER_DEG_LAT:
                continue
            painter.setPen(QPen(QColor(230, 230, 230)))
            painter.drawText(pos + QPointF(9, 4), marker.name)

    @staticmethod
    def _draw_marker_glyph(painter: QPainter, kind: MarkerKind, pos: QPointF) -> None:
        x, y = pos.x(), pos.y()
        if kind is MarkerKind.WAYPOINT:
            painter.drawPolygon(QPolygonF([QPointF(x, y - 7), QPointF(x + 7, y), QPointF(x, y + 7), QPointF(x - 7, y)]))
        elif kind is MarkerKind.DESTINATION:
            painter.drawPolygon(_star_polygon(x, y, 8, 3.2))
        elif kind in (MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP):
            half = 6 if kind is MarkerKind.EMITTER_MARINE else 8
            painter.drawPolygon(
                QPolygonF(
                    [
                        QPointF(x - half, y + 5),
                        QPointF(x + half, y + 5),
                        QPointF(x + half * 0.6, y - 5),
                        QPointF(x - half * 0.6, y - 5),
                    ]
                )
            )
            painter.drawLine(QPointF(x, y + 5), QPointF(x, y - 9))
        elif kind is MarkerKind.EMITTER_STATIC:
            painter.drawEllipse(pos, 6, 6)
            painter.drawLine(QPointF(x - 9, y), QPointF(x + 9, y))
            painter.drawLine(QPointF(x, y - 9), QPointF(x, y + 9))
        elif kind is MarkerKind.EMITTER_AIRBORNE:
            painter.drawPolygon(
                QPolygonF([QPointF(x, y - 8), QPointF(x + 8, y + 6), QPointF(x, y + 2), QPointF(x - 8, y + 6)])
            )
        elif kind is MarkerKind.AIRPORT:
            painter.drawEllipse(pos, 5, 5)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(pos, 8, 8)

    def _paint_scale_bar(self, painter: QPainter) -> None:
        bar_km = 100.0
        bar_px = (bar_km / _KM_PER_DEG_LAT) * self._px_per_deg_lat
        margin = 16
        y = self.height() - margin
        x0 = margin
        x1 = x0 + bar_px

        pen = QPen(QColor(220, 220, 220))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.drawLine(QPointF(x0, y), QPointF(x1, y))
        painter.drawLine(QPointF(x0, y - 5), QPointF(x0, y + 5))
        painter.drawLine(QPointF(x1, y - 5), QPointF(x1, y + 5))
        painter.drawText(QPointF(x0, y - 8), f"{bar_km:.0f} km")


def _star_polygon(cx: float, cy: float, outer_r: float, inner_r: float, points: int = 5) -> QPolygonF:
    pts = []
    for i in range(points * 2):
        r = outer_r if i % 2 == 0 else inner_r
        angle = math.pi / 2 - i * math.pi / points
        pts.append(QPointF(cx + r * math.cos(angle), cy - r * math.sin(angle)))
    return QPolygonF(pts)
