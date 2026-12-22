"""The 2D map's terrain tools and the elevation edits' outlines (E2 spec 7.2).

TerrainOverlay sits on top of MapView. MapView offers it every mouse and key event first (the four mouse hooks
and key_press); an overlay method returns True when it used the event, and MapView then does nothing else with
it. MapView.paintEvent calls paint() after the cached static layer, so the outlines and the gesture in progress
are drawn fresh on every paint with the current projection: panning never needs the static layer rebuilt, and
a mouse move only asks for a plain repaint.

Gestures, by the Terrain Editor panel's tool:
  click   hill, pit, pad, point - one click gives [[lat, lon]]
  line    ridge, berm           - a click adds a point, Enter or a double-click finishes (two points at least)
  polygon area                  - the same, three points at least
  brush   brush                 - press, drag, release gives the whole path
  select  select                - a click on an outline selects it; dragging its handle moves it
Backspace removes the last point, Esc drops the points (a second Esc returns to Select), Delete removes the
selected edit. The overlay only emits signals; MainWindow turns them into edits through the controller.
"""

import math

from PySide6.QtCore import QObject, QPointF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QPolygonF

from fgcore.gui.widgets.map_view import _MARKER_HIT_RADIUS_PX
from fgcore.los.terrain_edits import M_PER_DEG
from fgcore.mapping import web_mercator

# The gesture each panel tool uses (see the module docstring).
GESTURES = {"select": "select", "hill": "click", "pit": "click", "pad": "click", "point": "click",
            "ridge": "line", "berm": "line", "area": "polygon", "brush": "brush"}
_MIN_POINTS = {"line": 2, "polygon": 3}
_CLICK_SLOP_PX = 4.0     # a press and release closer than this is a click, not a drag
_BRUSH_STEP_PX = 3.0     # a brush path point is recorded once the cursor is this far from the last one
_SEGMENT_HIT_PX = 6.0    # Select: how near an outline line must be clicked
_HANDLE_HIT_PX = 8.0     # Select: how near an edit's handle must be pressed
_HIGHLIGHT = QColor(255, 196, 0)
_HALO = QColor(0, 0, 0, 170)


class TerrainOverlay(QObject):
    """See the module docstring. Signals: gesture_finished(gesture, [[lat, lon], ...]) (the gesture is one of
    click, line, polygon, brush); edit_selected(id or None); edit_moved(id, d_lat, d_lon) after a handle drag;
    edit_delete_requested(id) for the Delete key; tool_reset_requested() when Esc or disarm_all drops a
    drawing tool (the panel goes back to Select)."""

    gesture_finished = Signal(str, list)
    edit_selected = Signal(object)
    edit_moved = Signal(str, float, float)
    edit_delete_requested = Signal(str)
    tool_reset_requested = Signal()

    def __init__(self, map_view):
        """map_view: the MapView drawn on (its projection and update() are used)."""
        super().__init__(map_view)
        self._map = map_view
        self._active = False          # the panel is open: outlines and tools work
        self._tool = "select"
        self._radius_m = 0.0
        self.radius_source = None     # optional callable giving the live brush radius (the panel's field)
        self._outlines: list[dict] = []
        self._boxes: list[tuple] = []   # per outline (south, west, north, east), for cheap culling
        self._points: list[tuple[float, float]] = []   # line / polygon points so far
        self._brush: list[tuple[float, float]] = []    # the brush path being dragged
        self._press: QPointF | None = None             # where a drawing-tool left press happened
        self._cursor: QPointF | None = None            # the mouse, for the rubber band and brush circle
        self._drag: dict | None = None                 # a handle drag: id, handle px, start px, delta px
        self._version = 0               # bumped by set_outlines; part of the outline cache's key
        self._cache: tuple | None = None   # (key, QPixmap) of the outlines drawn at the last rebuild

    # --- state -----------------------------------------------------------------------------------

    def set_active(self, on: bool) -> None:
        """Outlines and tools exist only while the Terrain Editor panel is open."""
        if on == self._active:
            return
        self._active = on
        if not on:
            self._reset_gesture()
        self._map.update()

    def is_active(self) -> bool:
        """True while the panel is open."""
        return self._active

    def set_tool(self, tool: str, radius_m: float = 0.0) -> None:
        """Makes tool (a panel tool name) current, dropping a gesture in progress. radius_m sizes the brush
        circle (radius_source, when set, overrides it live)."""
        self._tool = tool
        self._radius_m = radius_m
        self._reset_gesture()
        if self.drawing_tool():
            self._map.setCursor(Qt.CrossCursor)
        elif not self._map._other_armed():
            self._map.setCursor(Qt.ArrowCursor)
        self._map.update()

    def is_live(self) -> bool:
        """True when a drawing tool is active and no other placement (route builder, emitter, pattern...) is
        armed: only then does the overlay own the mouse (left draws, right pans, no context menu)."""
        return self.drawing_tool() and not self._map._other_armed()

    def drawing_tool(self) -> bool:
        """True while a drawing tool (not Select) is active on an open panel; it then owns the left button."""
        return self._active and self._tool != "select"

    def cancel(self) -> None:
        """MapView.disarm_all (Esc, scenario close): drops the gesture and leaves any drawing tool, asking the
        panel to return to Select."""
        had_tool = self.drawing_tool()
        self._reset_gesture()
        if had_tool:
            self.tool_reset_requested.emit()

    def set_outlines(self, outlines: list[dict]) -> None:
        """The outlines to draw: [{"id", "name", "selected", "handle": [lat, lon], "lines": [{"closed",
        "points"}]}]. A bounding box per outline is kept so paint can skip the ones off screen."""
        self._outlines = outlines
        self._version += 1
        self._boxes = []
        for o in outlines:
            pts = [p for line in o["lines"] for p in line["points"]] or [o["handle"]]
            lats, lons = [p[0] for p in pts], [p[1] for p in pts]
            self._boxes.append((min(lats), min(lons), max(lats), max(lons)))
        if self._active:
            self._map.update()

    def cursor_left(self) -> None:
        """The mouse left the map: the brush circle and rubber band go away."""
        if self._cursor is not None:
            self._cursor = None
            self._map.update()

    def _reset_gesture(self) -> None:
        """Forgets every gesture in progress."""
        self._points = []
        self._brush = []
        self._press = None
        self._drag = None

    def _live(self) -> bool:
        """True when this overlay may take events: open, and no other armed placement owns the click."""
        return self._active and not self._map._other_armed()

    def _gesture(self) -> str:
        """The current tool's gesture name."""
        return GESTURES.get(self._tool, "select")

    # --- events ----------------------------------------------------------------------------------

    def mouse_press(self, event) -> bool:
        """Left press: a drawing tool takes it (the click or brush is judged on release); Select takes it
        when it lands on a handle (starts a drag, and selects) or an outline (selects), else lets the map
        pan and select emitters as before. Other buttons are never taken."""
        if not self._live() or event.button() != Qt.LeftButton:
            return False
        pos = event.position()
        if self.drawing_tool():
            self._press = pos
            self._cursor = pos
            if self._gesture() == "brush":
                self._brush = [self._map._to_latlon(pos)]
            return True
        handle = self._handle_at(pos)
        if handle is not None:
            o = self._outlines[handle]
            hpx = self._map._to_pixel(*o["handle"])
            self._drag = {"id": o["id"], "handle": hpx, "start": pos, "delta": QPointF(0, 0)}
            if not o["selected"]:
                self.edit_selected.emit(o["id"])
            return True
        segment = self._segment_at(pos)
        if segment is not None:
            self.edit_selected.emit(self._outlines[segment]["id"])
            return True
        return False

    def mouse_move(self, event) -> bool:
        """Tracks the cursor (rubber band, brush circle), extends a brush path and moves a handle drag. Takes
        the event only while it is dragging something; the map still reports the hover position otherwise."""
        if not self._live():
            return False
        pos = event.position()
        if self.drawing_tool():
            self._cursor = pos
            if self._brush and self._press is not None:
                last = self._map._to_pixel(*self._brush[-1])
                if math.hypot(pos.x() - last.x(), pos.y() - last.y()) >= _BRUSH_STEP_PX:
                    self._brush.append(self._map._to_latlon(pos))
                self._map.hover_position_changed.emit(*self._map._to_latlon(pos))
                self._map.update()
                return True
            if self._points or self._gesture() == "brush":
                self._map.update()  # the rubber band / brush circle follows the mouse
            return False
        if self._drag is not None:
            self._drag["delta"] = pos - self._drag["start"]
            self._map.hover_position_changed.emit(*self._map._to_latlon(pos))
            self._map.update()
            return True
        return False

    def mouse_release(self, event) -> bool:
        """Left release: finishes a brush path or a handle drag, or counts a click for a drawing tool."""
        if not self._live() or event.button() != Qt.LeftButton:
            return False
        pos = event.position()
        if self._drag is not None:
            drag, self._drag = self._drag, None
            d = pos - drag["start"]
            if math.hypot(d.x(), d.y()) >= _CLICK_SLOP_PX:
                old = self._map._to_latlon(drag["handle"])
                new = self._map._to_latlon(drag["handle"] + d)
                self.edit_moved.emit(drag["id"], new[0] - old[0], new[1] - old[1])
            self._map.update()
            return True
        if self._press is None:
            return False
        press, self._press = self._press, None
        gesture = self._gesture()
        if gesture == "brush":
            path, self._brush = self._brush, []
            if path:
                self.gesture_finished.emit("brush", [list(p) for p in path])
            self._map.update()
            return True
        if math.hypot(pos.x() - press.x(), pos.y() - press.y()) >= _CLICK_SLOP_PX:
            return True  # a drag with a click tool does nothing
        latlon = self._map._to_latlon(pos)
        if gesture == "click":
            self.gesture_finished.emit("click", [list(latlon)])
        elif self._points:
            last = self._map._to_pixel(*self._points[-1])
            # The same double-click guard the route builder uses: a second click on the last point is ignored.
            if math.hypot(pos.x() - last.x(), pos.y() - last.y()) >= _MARKER_HIT_RADIUS_PX:
                self._points.append(latlon)
        else:
            self._points.append(latlon)
        self._map.update()
        return True

    def mouse_double_click(self, event) -> bool:
        """A double-click finishes a line or polygon (its first click already added the last point)."""
        if not self._live() or event.button() != Qt.LeftButton or not self.drawing_tool():
            return False
        if self._gesture() in _MIN_POINTS:
            self._finish()
            return True
        return self.mouse_press(event)  # a quick second click or stroke is a new press, not a double-click

    def key_press(self, event) -> bool:
        """Enter finishes a line or polygon, Backspace removes its last point, Esc drops the points (when
        there are any; a bare Esc falls through to MapView, whose disarm_all returns to Select), Delete
        removes the selected edit."""
        if not self._live():
            return False
        key = event.key()
        gesture = self._gesture() if self.drawing_tool() else "select"
        if key in (Qt.Key_Return, Qt.Key_Enter) and gesture in _MIN_POINTS:
            self._finish()
            return True
        if key == Qt.Key_Backspace and gesture in _MIN_POINTS:
            if self._points:
                self._points.pop()
                self._map.update()
            return True
        if key == Qt.Key_Escape and (self._points or self._brush):
            self._reset_gesture()
            self._map.update()
            return True
        if key == Qt.Key_Delete and gesture == "select":
            selected = next((o["id"] for o in self._outlines if o["selected"]), None)
            if selected is not None:
                self.edit_delete_requested.emit(selected)
                return True
        return False

    def _finish(self) -> None:
        """Emits the line or polygon when it has enough points; otherwise nothing happens."""
        gesture = self._gesture()
        if len(self._points) < _MIN_POINTS[gesture]:
            return
        points, self._points = self._points, []
        self.gesture_finished.emit(gesture, [list(p) for p in points])
        self._map.update()

    # --- hit tests -------------------------------------------------------------------------------

    def _handle_at(self, pos: QPointF) -> int | None:
        """Index of the outline whose handle is nearest pos within _HANDLE_HIT_PX, or None."""
        best, best_d = None, _HANDLE_HIT_PX
        for i, o in enumerate(self._outlines):
            h = self._map._to_pixel(*o["handle"])
            d = math.hypot(pos.x() - h.x(), pos.y() - h.y())
            if d <= best_d:
                best, best_d = i, d
        return best

    def _segment_at(self, pos: QPointF) -> int | None:
        """Index of the outline with a line segment nearest pos within _SEGMENT_HIT_PX, or None."""
        best, best_d = None, _SEGMENT_HIT_PX
        for i, o in enumerate(self._outlines):
            for line in o["lines"]:
                px = [self._map._to_pixel(*p) for p in line["points"]]
                if line["closed"] and len(px) > 2:
                    px.append(px[0])
                for a, b in zip(px, px[1:]):
                    d = _point_segment_px(pos, a, b)
                    if d <= best_d:
                        best, best_d = i, d
        return best

    # --- painting --------------------------------------------------------------------------------

    def paint(self, painter) -> None:
        """Draws nothing when the panel is closed. Otherwise: the outlines from a cache (see _outline_layer), the
        edit being dragged fresh, then the gesture in progress, rubber band and brush circle fresh. The cache
        means a repaint with an unchanged view (each 10 Hz telemetry update) costs one pixmap draw."""
        if not self._active:
            return
        m = self._map
        layer, offset = self._outline_layer()
        painter.drawPixmap(offset, layer)
        painter.save()
        self._set_font(painter)
        if self._drag is not None:
            for o in self._outlines:
                if o["id"] == self._drag["id"]:
                    self._draw_outline(painter, o, self._projector(), self._drag["delta"])
        if self.is_live():
            self._paint_gesture(painter)
        painter.restore()

    @staticmethod
    def _set_font(painter) -> None:
        """9 pt text, no fill."""
        font = QFont(painter.font())
        font.setPointSizeF(9.0)
        painter.setFont(font)
        painter.setBrush(Qt.NoBrush)

    def _outline_layer(self):
        """(pixmap, top-left QPointF) holding every outline except the one being dragged. Rebuilt only when the
        centre, zoom, size, pixel ratio, outlines or dragged edit changed. While the user pans (zoom, size and
        outlines unchanged) the old pixmap is just shifted, like the map's static layer, and rebuilt after."""
        m = self._map
        dpr = m.devicePixelRatioF()
        drag_id = self._drag["id"] if self._drag else None
        rest = (m._zoom, m.width(), m.height(), dpr, self._version, drag_id)
        key = ((m._center_lat, m._center_lon),) + rest
        if self._cache is not None:
            old_key, pixmap = self._cache
            if old_key == key:
                return pixmap, QPointF(0, 0)
            if m._drag_anchor_pos is not None and old_key[1:] == rest:
                ox, oy = web_mercator.lonlat_to_world_px(old_key[0][1], old_key[0][0], m._zoom)
                cx, cy = m._center_world_px()
                return pixmap, QPointF(ox - cx, oy - cy)
        pixmap = QPixmap(int(m.width() * dpr), int(m.height() * dpr))
        pixmap.setDevicePixelRatio(dpr)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        self._set_font(painter)
        la1, lo1 = m._to_latlon(QPointF(0, 0))
        la2, lo2 = m._to_latlon(QPointF(m.width(), m.height()))
        south, north, west, east = min(la1, la2), max(la1, la2), min(lo1, lo2), max(lo1, lo2)
        px = self._projector()
        # Unselected first, the selected one last so it is on top; edits off screen are skipped by their boxes.
        for i in sorted(range(len(self._outlines)), key=lambda i: self._outlines[i]["selected"]):
            o = self._outlines[i]
            s, w, n, e = self._boxes[i]
            if o["id"] != drag_id and not (n < south or s > north or e < west or w > east):
                self._draw_outline(painter, o, px, QPointF(0, 0))
        painter.end()
        self._cache = (key, pixmap)
        return pixmap, QPointF(0, 0)

    def _draw_outline(self, painter, o: dict, px, offset: QPointF) -> None:
        """One edit: its lines (thin, white over a dark halo; amber when selected), its handle dot and, for the
        selected or a big-enough edit, its name."""
        color = _HIGHLIGHT if o["selected"] else QColor(255, 255, 255)
        xs, ys = [], []
        for line in o["lines"]:
            poly = QPolygonF([px(p[0], p[1]) + offset for p in line["points"]])
            xs += [p.x() for p in poly]
            ys += [p.y() for p in poly]
            self._stroke(painter, poly, line["closed"], color, Qt.SolidLine)
        handle = px(*o["handle"]) + offset
        self._dot(painter, handle, color, 3.5 if o["selected"] else 2.5)
        big = bool(xs) and max(max(xs) - min(xs), max(ys) - min(ys)) >= 12.0
        if o["selected"] or big:
            self._label(painter, handle + QPointF(6, -5), o["name"], color)

    def _projector(self):
        """A function (lat, lon) -> QPointF for the map as it is now. The map's centre in world pixels is
        worked out once here instead of once per point, which halves the cost of drawing many outlines."""
        m = self._map
        center_x, center_y = m._center_world_px()
        half_w, half_h, zoom = m.width() / 2, m.height() / 2, m._zoom

        def project(lat: float, lon: float) -> QPointF:
            x, y = web_mercator.lonlat_to_world_px(lon, lat, zoom)
            return QPointF(half_w + x - center_x, half_h + y - center_y)
        return project

    def _paint_gesture(self, painter) -> None:
        """The line, polygon or brush path in progress (dashed, with its rubber band to the cursor) and the
        brush circle at the cursor."""
        m = self._map
        pts = [m._to_pixel(*p) for p in (self._brush or self._points)]
        if pts:
            polygon = self._gesture() == "polygon"
            if self._cursor is not None and not self._brush:
                pts.append(self._cursor)
            self._stroke(painter, QPolygonF(pts), polygon and len(pts) > 2, _HIGHLIGHT, Qt.DashLine)
            for p in pts[:len(self._points)]:
                self._dot(painter, p, _HIGHLIGHT, 3.0)
        if self._gesture() == "brush" and self.drawing_tool() and self._cursor is not None:
            radius = self._radius_px(self._cursor)
            painter.setPen(QPen(_HALO, 3.0))
            painter.drawEllipse(self._cursor, radius, radius)
            painter.setPen(QPen(QColor(255, 255, 255), 1.5))
            painter.drawEllipse(self._cursor, radius, radius)

    def _radius_px(self, at: QPointF) -> float:
        """The brush radius in pixels at the cursor: the pixel gap of two points radius_m apart in latitude."""
        radius_m = self.radius_source() if self.radius_source else self._radius_m
        lat, lon = self._map._to_latlon(at)
        north = self._map._to_pixel(min(lat + radius_m / M_PER_DEG, 85.0), lon)
        return abs(north.y() - at.y())

    @staticmethod
    def _stroke(painter, poly: QPolygonF, closed: bool, color: QColor, style) -> None:
        """Draws a polyline or polygon as two strokes: a wide dark halo, then the thin coloured line."""
        for pen in (QPen(_HALO, 3.5, style), QPen(color, 1.5, style)):
            painter.setPen(pen)
            if closed:
                painter.drawPolygon(poly)
            else:
                painter.drawPolyline(poly)

    @staticmethod
    def _dot(painter, at: QPointF, color: QColor, radius: float) -> None:
        """A small round handle: coloured with a dark rim."""
        painter.setPen(QPen(_HALO, 1.0))
        painter.setBrush(color)
        painter.drawEllipse(at, radius, radius)
        painter.setBrush(Qt.NoBrush)

    @staticmethod
    def _label(painter, at: QPointF, text: str, color: QColor) -> None:
        """Text with a one-pixel dark shadow so it reads on any map imagery."""
        painter.setPen(_HALO)
        painter.drawText(at + QPointF(1, 1), text)
        painter.setPen(color)
        painter.drawText(at, text)


def _point_segment_px(p: QPointF, a: QPointF, b: QPointF) -> float:
    """Distance in pixels from point p to the segment a-b."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / length2))
    return math.hypot(p.x() - (a.x() + t * dx), p.y() - (a.y() + t * dy))
