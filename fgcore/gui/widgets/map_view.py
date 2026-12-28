"""Custom-painted 2D map widget - either a real high-resolution world tile
cache (fgcore/data/tile_cache/, fetched offline via
scripts/fetch_map_tiles.py) or a user-loadable single background image via
MapView.set_background_image(), whichever was set most recently.

Projection is Web Mercator - the same projection every standard XYZ tile
provider (Esri, Google, Bing, OSM) publishes imagery in, so tiles render
pixel-accurate instead of visibly warped. See
fgcore/mapping/web_mercator.py for the actual math. Everything else
(flight path trail, aircraft icon, markers, range rings, graticule) is
drawn with QPainter on top, positioned via _to_pixel/_to_latlon, which
keeps the projection isolated behind those two methods.

Mouse wheel zooms toward the cursor; left-drag pans.
"""

import math
import time
from collections import deque
from dataclasses import dataclass
from itertools import chain, islice
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QMenu, QWidget

from fgcore.comms.link_budget import STATUS_DOWN, STATUS_MARGINAL, STATUS_UP
from fgcore.mapping import web_mercator
from fgcore.gui.unit_widgets import UNITS_NOTIFIER
from fgcore.units import convert, fmt_round, unit_of
from fgcore.mapping.emitter_identity import EmitterIdentityRegistry
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.fonts import font_value, smaller
from fgcore.mapping.object_graphics import SYMBOL_SIZES, ObjectGraphics, effective_show, label_for

# Coverage wedge colours (attached objects C1): radar sectors orange,
# sensor fields of view light blue; translucent fill, firmer outline.
_RADAR_WEDGE_RGB = (255, 170, 60)
_SENSOR_WEDGE_RGB = (90, 200, 255)
_WEDGE_FILL_ALPHA = 45
_WEDGE_FAINT_FILL_ALPHA = round(_WEDGE_FILL_ALPHA / 3)
_SWEEP_LINE_ALPHA = 220
# The "find it" flash (MapView.flash_at): how long it shows, and how long
# one ring takes to grow out from the point.
_FLASH_SEC = 2.5
_FLASH_CYCLE_SEC = 0.8
_WEDGE_EDGE_ALPHA = 150


@dataclass(frozen=True)
class CoverageWedge:
    """One attached radar's sector or sensor's field of view for the 2D
    map: a pie slice centred on center_az_deg (compass, clockwise from
    north), half_width_deg either side, radius_km long, drawn from
    (lat, lon). is_radar picks the radar or sensor colour. style: "fill" a
    translucent pie slice (C1's wedges and a radar's -3 dB beam), "faint"
    a fainter one (a scanning radar's coverage over a full scan), "line"
    a single line from the centre at center_az_deg (a scanning radar's
    sweep line; half_width_deg is ignored)."""
    lat: float
    lon: float
    center_az_deg: float
    half_width_deg: float
    radius_km: float
    is_radar: bool
    style: str = "fill"


# Comm link line colours by status (C3 spec 3.4): green Up, amber
# Marginal, red Down; alpha as the sweep line.
_COMM_LINK_RGB = {STATUS_UP: (90, 230, 130), STATUS_MARGINAL: (255, 200, 60), STATUS_DOWN: (255, 90, 90)}
# A CommLinkLine with this status is a jamming line (C3 spec 4.7): from a
# jammer's owner to an owner it jams, drawn 1 pixel wide, dotted, purple.
JAM_LINE_STATUS = "jamming"
_JAM_LINE_RGB = (190, 110, 255)
_RIDGE_RGB = (230, 60, 40)  # E3: terrain-reason colour for blocking-ridge x markers


@dataclass(frozen=True)
class CommLinkLine:
    """One communication-link hop for the 2D map: a line from the
    transmitter's owner (lat1, lon1) to the receiver's owner (lat2,
    lon2), coloured by the receiver's status ("Up", "Marginal", "Down")
    and dashed when terrain blocks the hop. status JAM_LINE_STATUS makes
    it a jamming line instead: jammer's owner (1) to victim owner (2)."""
    lat1: float
    lon1: float
    lat2: float
    lon2: float
    status: str
    blocked: bool

# The map's right-click Add Emitter submenu and the Scenario Options tree
# list these (label, kind) pairs. The labels are MarkerKind.display_name,
# the same words Insert Object and the Object Browser use.
EMITTER_MENU_KINDS = tuple(
    (kind.display_name, kind)
    for kind in (MarkerKind.EMITTER_STATIC, MarkerKind.EMITTER_AIRBORNE, MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP)
)

# Shared MIME type for dragging an emitter kind from EmitterPalettePanel
# onto this widget (see dragEnterEvent/dropEvent below) - the payload is
# just the MarkerKind's enum .name, ASCII-encoded. Defined here rather
# than in the palette module since this is the side that both drags
# (palette) and drops (map) need to agree on.
EMITTER_DRAG_MIME_TYPE = "application/x-flightcore-emitter-kind"

# (menu label, pattern kind) for the right-click "Fly Pattern Here"
# submenu - same three kinds the Patterns panel offers, just with sensible
# default dimensions instead of a form to fill in first, for "right-click
# and go" convenience. See MainWindow._on_pattern_context_requested for
# the actual default values.
_PATTERN_MENU_KINDS = (
    ("Circle", "circle"),
    ("Racetrack", "racetrack"),
    ("Figure-8", "figure8"),
    ("S-Turn", "s_turn"),
)

# Continuous zoom level (see fgcore/mapping/web_mercator.py) - not "pixels
# per degree" anymore now that the projection is Web Mercator. 0 is the
# whole planet in one tile-width (the standard XYZ minimum, and what
# _paint_tiles already clamps down to for tile lookups regardless of this
# constant - see its own "zoom = int(round(max(0.0, min(19.0..." line);
# 19 is a practical ceiling for real imagery availability (Esri's own
# stated max is 23, but very few areas actually have data that dense -
# easy constant to raise later). The minimum is 0.0 (the whole planet in
# one tile-width) since nothing about the projection math or tile lookup
# requires a higher floor - it matches the actual minimum everything else
# already assumes.
_MIN_ZOOM = 0.0
_MAX_ZOOM = 19.0


def _scan_layer_content_bounds(cache_dir: str) -> dict | None:
    """Finds the COARSEST zoom level actually present in a basemap
    layer's tile cache dir and returns the real lon/lat bounds its tiles
    there cover - used as that layer's own zoom-out floor (see
    MapView._min_zoom_for_content). None if the dir has no tiles at all.

    Why the coarsest level specifically: a layer fetched only for a
    bounded region (e.g. --region india) has NO tiles below whatever
    --min-zoom it was fetched with, so its real content literally stops
    existing anywhere once you zoom out past that level - the coarsest
    present level's own extent IS the true "nothing more to see past
    this" boundary. A layer that WAS fetched at world scope down to
    zoom 0 (today's satellite cache) naturally gets a bounds covering
    the whole globe here, which _fit_zoom_for_bounds turns back into
    essentially no floor at all - the same "zoom out to the whole
    planet" behavior already explicitly wanted for that case (session
    61), with no separate per-layer special-casing needed to preserve it."""
    root = Path(cache_dir)
    try:
        zoom_levels = [int(p.name) for p in root.iterdir() if p.is_dir() and p.name.isdigit()]
    except OSError:
        return None
    if not zoom_levels:
        return None
    zoom = min(zoom_levels)
    xs: list[int] = []
    ys: list[int] = []
    for x_dir in (root / str(zoom)).iterdir():
        if not x_dir.is_dir() or not x_dir.name.isdigit():
            continue
        x = int(x_dir.name)
        for tile_file in x_dir.iterdir():
            y_str = tile_file.stem
            if y_str.isdigit():
                xs.append(x)
                ys.append(int(y_str))
    if not xs:
        return None
    # Both corner tiles' own bounds, min/max'd together - robust
    # regardless of which corner (min_x,min_y) vs (max_x,max_y) maps to
    # geographic north/south/east/west under the tiling scheme's own Y
    # convention, rather than assuming one particular orientation.
    lon_a, lat_a, lon_b, lat_b = web_mercator.tile_bounds(min(xs), min(ys), zoom)
    lon_c, lat_c, lon_d, lat_d = web_mercator.tile_bounds(max(xs), max(ys), zoom)
    lons = (lon_a, lon_b, lon_c, lon_d)
    lats = (lat_a, lat_b, lat_c, lat_d)
    return {"min_lon": min(lons), "max_lon": max(lons), "min_lat": min(lats), "max_lat": max(lats)}


def _scan_layer_max_zoom(cache_dir: str) -> int | None:
    """The FINEST zoom level actually present in a basemap layer's tile
    cache dir - used as that layer's own zoom-in ceiling (see
    MapView._max_zoom_for_content). None if the dir has no tiles at all.
    Past this level every tile is a guaranteed cache miss, so there is
    nothing to gain by letting the view zoom in any further."""
    root = Path(cache_dir)
    try:
        zoom_levels = [int(p.name) for p in root.iterdir() if p.is_dir() and p.name.isdigit()]
    except OSError:
        return None
    return max(zoom_levels) if zoom_levels else None
# Cap on how many points _DecimatedTrail ever keeps for one trail
# (the aircraft's own, or one per airborne emitter) - bounds both memory
# and draw cost regardless of flight length. See _DecimatedTrail's own
# docstring for how decimation happens (incrementally, as points arrive)
# and why - replaces an earlier approach that recomputed a stride/islice
# decimation of the full raw history on every single paintEvent, which
# made the rendered trail visibly reshuffle rather than hold still (see
# PROGRESS_LOG.md).
_TRAIL_MAX_SEGMENTS = 400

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
# they're not on top of each other, otherwise the map is unreadable text
# soup. Tuned to the Web Mercator zoom scale, roughly "regional/city
# level."
_AIRPORT_LABEL_MIN_ZOOM = 7.0

# Margin (px) added around the widget rect for the offscreen-marker cull, so
# a marker's glyph/label doesn't visibly pop in right at the viewport edge.
_CULL_MARGIN_PX = 40.0

# How close (in pixels) a right-click has to land to an existing marker's
# glyph to offer "Remove" for it, instead of the usual "Add Waypoint Here"/
# "Add Emitter" menu - generous enough to hit reliably without needing
# pixel-perfect aim, small enough not to shadow nearby-but-different points.
_MARKER_HIT_RADIUS_PX = 14.0

# Labels the main aircraft "SUT" (System Under Test) on the map so it reads
# distinctly from the airborne emitters' own glyphs/labels at a glance,
# rather than needing color/shape alone to tell them apart.
_MAIN_AIRCRAFT_LABEL = "SUT"
_REPLAY_LABEL = "REPLAY"
_REPLAY_COLOR = QColor(190, 120, 255)
# Full recorded path is drawn as one static line, not a fading trail - a
# session can be far longer than the live trail's own decimation target,
# so this gets its own (larger, since it's the *whole* flight, not a
# recent window) segment cap.
_REPLAY_ROUTE_MAX_SEGMENTS = 800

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


class _DecimatedTrail:
    """Incrementally-decimated point buffer for one flight-path trail
    (the aircraft's own, or one per airborne emitter).

    Replaces an earlier approach that stored every raw sample and
    recomputed a stride/islice decimation of the WHOLE history on every
    single paintEvent. That looked fine in isolation but was never
    actually stable: the stride (raw count // target count) jumped to a
    new value every time the raw count crossed a multiple of the target,
    reselecting an entirely different subset of points - and once the
    raw buffer's own maxlen started evicting from the front (long
    flights), the stride's anchor point (always "whatever is currently
    at index 0") kept moving too, reshuffling the selection on literally
    every tick. The rendered trail visibly "swam" rather than holding
    still, worst at high zoom where the same point-selection change
    covers many more screen pixels.

    Here, the decision to keep or drop a point is made once, when it
    arrives, and never revisited - a kept point's screen position never
    changes after being drawn. `cap` bounds memory/draw cost forever: a
    point is kept only once every `_stride` samples, and whenever the
    kept set reaches `cap`, it's thinned to every other point (halving
    it) and `_stride` doubles for future points. Kept points are only
    ever DROPPED by that thinning, never reshuffled - an infrequent,
    legitimate "lower resolution for very old history" step, not jitter.
    """

    def __init__(self, cap: int = _TRAIL_MAX_SEGMENTS) -> None:
        self._cap = cap
        self._stride = 1
        self._countdown = 1
        self.points: deque[tuple[float, float]] = deque()
        # The true current position, tracked separately from `points` so
        # the trail's own tip never visibly lags behind the aircraft/
        # emitter icon between kept samples - display_points() appends it
        # as one extra, live-tracking final segment without it ever
        # being "kept" (and therefore without it ever destabilizing an
        # already-drawn point).
        self.latest: tuple[float, float] | None = None

    def append(self, lat: float, lon: float) -> None:
        self.latest = (lat, lon)
        self._countdown -= 1
        if self._countdown > 0:
            return
        self._countdown = self._stride
        self.points.append((lat, lon))
        if len(self.points) > self._cap:
            self.points = deque(islice(self.points, 0, None, 2))
            self._stride *= 2

    def clear(self) -> None:
        self._stride = 1
        self._countdown = 1
        self.points.clear()
        self.latest = None

    def display_points(self) -> list[tuple[float, float]]:
        pts = list(self.points)
        if self.latest is not None and (not pts or pts[-1] != self.latest):
            pts.append(self.latest)
        return pts



SCALE_BAR_MAX_PX = 200.0  # the scale bar is the longest 1, 2 or 5 x 10^n metres that fits in this many pixels


def scale_bar_length(meters_per_px: float) -> tuple[float, str]:
    """(length in metres, label) of the 2D map's scale bar: the longest 1, 2 or 5 x 10^n of the
    scenario's distance unit (km, nmi or mi; group D) that is at most SCALE_BAR_MAX_PX pixels long,
    or of its short unit (m or ft) when even 1 of the distance unit doesn't fit. Consecutive choices
    differ by at most 2.5x, so the bar is always between 80 and 200 px. Labels read "500 m", "2 km",
    "5 nmi", "1000 ft"."""
    longest_m = max(meters_per_px, 1e-9) * SCALE_BAR_MAX_PX
    unit = unit_of("distance")
    if longest_m < convert(1.0, unit, "m"):
        unit = unit_of("short")
    per_unit_m = convert(1.0, unit, "m")
    longest = longest_m / per_unit_m
    power = 10.0 ** math.floor(math.log10(longest))
    length = max(m * power for m in (1.0, 2.0, 5.0) if m * power <= longest * (1 + 1e-9))
    return length * per_unit_m, f"{length:g} {unit}"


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
    # Insert Object's "Click on 2D Map" (set_armed_insert_kind): lat, lon,
    # MarkerKind. MainWindow creates the object with defaults and opens
    # its Properties, instead of the Add Emitter dialog / waypoint prompt
    # an ordinary armed click leads to.
    insert_click_requested = Signal(float, float, object)
    # "Fly Pattern Here" - lat, lon, pattern kind
    # ("circle"/"racetrack"/"figure8"), and whether to fly it with the main
    # aircraft (True) or a brand-new airborne emitter (False) - see
    # MainWindow._on_pattern_context_requested.
    pattern_context_requested = Signal(float, float, str, bool)
    # Right-click directly on an existing marker offers "Remove" instead -
    # see contextMenuEvent's marker hit-test.
    marker_remove_requested = Signal(int)  # marker id
    # A user-placed marker was clicked (left button). Clicking empty map does
    # not clear the selection (ruling 14 of the workspace plan).
    marker_selected = Signal(int)
    # Quick map-based access to the same stop actions the Patterns panel's
    # own "Stop SUT Pattern"/"Clear All Emitter Patterns" buttons already
    # provide, offered right where you're looking instead of needing a
    # trip to that tab.
    sut_pattern_stop_requested = Signal()
    emitter_pattern_stop_requested = Signal(int)  # marker id
    # "Add Route Waypoint To" - appends the right-clicked point to an
    # already-placed airborne emitter's route, so a route can be built by
    # clicking the map instead of hand-typing lat/lon into its control
    # dialog. Offered for every currently-placed airborne emitter - see
    # set_route_waypoint_targets_provider; the target's control dialog
    # opens itself on demand if it wasn't already.
    emitter_waypoint_context_requested = Signal(int, float, float)  # marker_id, lat, lon
    # "Move SUT Here...": teleports the SUT to the clicked point instead of
    # a takeoff sequence. Reuses the exact same reposition_aircraft
    # mechanism the existing "Fly Pattern Here > Main Aircraft (SUT)"
    # teleport checkbox already drives (see docs/superpowers/plans/
    # 2026-10-08-sut-pattern-teleport.md) - this is the same primitive,
    # just offered standalone (no pattern attached).
    move_sut_requested = Signal(float, float)  # lat, lon
    # EmitterPalettePanel's armed button was consumed by a one-shot
    # placement (see mousePressEvent) and needs to visually un-check
    # itself - MapPanel wires this to EmitterPalettePanel.clear_armed().
    armed_kind_consumed = Signal()
    # Standoff Orbit needs an existing emitter MARKER as its center, not
    # an arbitrary click point - MainWindow resolves marker_id to a live
    # position and opens the same MapPatternParamsDialog every other
    # pattern kind uses (see _on_standoff_orbit_target_requested).
    standoff_orbit_target_requested = Signal(int, bool)  # marker_id, fly_with_sut
    # Straight-Line Run needs two points, not one - MainWindow builds a
    # 2-waypoint "custom" route directly, no dialog (see spec: "no new
    # pattern_kind needed").
    straight_line_run_requested = Signal(float, float, float, float, bool)  # lat_a, lon_a, lat_b, lon_b, fly_with_sut
    multi_point_route_requested = Signal(list, bool)  # [(lat, lon), ...], fly_with_sut
    # A scenario route waypoint was dragged to a new place: its index in
    # ScenarioInfo.route (0 = waypoint 1), new lat, new lon.
    scenario_route_point_moved = Signal(int, float, float)
    # A planned-route waypoint was dragged: (marker id, waypoint index,
    # new lat, new lon), reported once on release.
    planned_route_point_moved = Signal(int, int, float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 300)
        self.setMouseTracking(True)
        # Scale bar and ring labels use the scenario's units: repaint when they change.
        UNITS_NOTIFIER.changed.connect(self._on_units_changed)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAcceptDrops(True)
        # The marker the selection ring is drawn around, or None.
        self._selected_marker_id: int | None = None
        # Set by ScenarioOptionsTree's click-to-arm Emitter/Waypoint leaves
        # (via set_armed_emitter_kind) - the next plain left-click places
        # this kind at the clicked point instead of starting a pan-drag,
        # then disarms itself (one placement per arm, same as a single
        # drag-drop). Holds an emitter kind or MarkerKind.WAYPOINT; see
        # _request_marker_kind_placement for where each one goes. Dragging
        # a leaf onto the map (dropEvent below) goes through that same
        # helper without ever touching this field.
        self._armed_emitter_kind: MarkerKind | None = None
        # True while _armed_emitter_kind was armed by set_armed_insert_kind,
        # so the click goes to insert_click_requested. Cleared everywhere
        # _armed_emitter_kind is cleared: by every set_armed_emitter_kind
        # call (disarming, or arming from the tree) and by every other
        # set_armed_* method that arms its own mode, so the flag is never
        # left True with no kind armed.
        self._armed_insert = False

        # (kind, fly_with_sut) while a Pattern tree leaf is armed - None
        # means nothing armed. Mutually exclusive with
        # _armed_emitter_kind (arming one disarms the other, same single-
        # "thing you're about to place" rule the tree enforces visually
        # by unchecking its own other items).
        self._armed_pattern: tuple[str, bool] | None = None

        # bool (fly_with_sut) while armed, None otherwise - see
        # set_armed_standoff_orbit.
        self._armed_standoff_orbit: bool | None = None
        # (lat_a, lon_a, fly_with_sut) once the first of the two clicks has
        # landed; None before the first click or once disarmed/completed.
        self._straight_line_run_fly_with_sut: bool | None = None
        self._straight_line_run_first_point: tuple[float, float] | None = None
        self._route_builder_fly_with_sut: bool | None = None
        self._route_builder_points: list[tuple[float, float]] = []
        # The scenario route (set_scenario_route): the start point, then
        # one (lat, lon, label) per waypoint. Drawn on the live layer so a
        # drag repaints only this, not the cached marker layer.
        self._scenario_route_start: tuple[float, float] | None = None
        self._scenario_route: list[tuple[float, float, str]] = []
        # True while the scenario isn't running: waypoints can be dragged.
        self._scenario_route_editable = False
        # Index of the waypoint being dragged, or None.
        self._scenario_route_drag_index: int | None = None
        # The airborne emitters' planned routes (set_planned_routes): one
        # (marker id, name, flown path points, waypoint dots (lat, lon,
        # label)) per emitter, and the (route, waypoint) being dragged.
        self._planned_routes: list[tuple[int, str, list, list]] = []
        self._planned_drag: tuple[int, int] | None = None

        self._background_pixmap: QPixmap | None = None
        self._background_bounds: dict | None = None
        self._markers: list[MapMarker] = []
        # Per-object graphics: styled emitters by id (set_markers) and the SUT's (set_sut_graphics).
        self._graphics_by_id: dict[int, ObjectGraphics] = {}
        self._sut_graphics: ObjectGraphics | None = None
        # The scenario's 2D fonts (ScenarioInfo.fonts, fgcore/fonts.py); None = the defaults.
        self._fonts: dict | None = None
        # Always-present, non-removable reference data (e.g. bulk-loaded
        # major airports) - kept OUT of self._markers deliberately: folding
        # them into the same list that _refresh_markers() rebuilds would
        # break _marker_at's hit-testing (an airport marker could shadow a
        # user-placed marker at the same spot, silently hiding "Remove")
        # and would tie static reference data to
        # _refresh_markers()'s hot-path callers (e.g. the 250ms airborne-
        # emitter tick), forcing a full static-layer rebuild through 120+
        # extra markers on every call. Set once via set_reference_markers()
        # instead of being recomputed on every refresh; painted underneath
        # self._markers (see _paint_markers) so a coincident user marker is
        # never visually hidden; excluded from _marker_at on purpose so
        # they can never be selected for removal in the first place.
        self._reference_markers: list[MapMarker] = []
        # True-shape pattern preview: dense polylines
        # (fgcore.mapping.emitters.sample_flight_path), NOT the sparse
        # waypoint markers a pattern also places, so the actual circle/
        # figure-8/racetrack shape is visible at a glance - drawn as part
        # of the static layer since they only change when a pattern starts/
        # stops, not every frame. One shared SUT preview (it can only fly
        # one pattern at a time) plus one per airborne emitter (several can
        # each run their own pattern simultaneously).
        self._sut_pattern_preview: list[tuple[float, float]] = []
        # Where the current SUT pattern began - a fixed point, distinct
        # from the aircraft's own live position which moves around the
        # loop. See docs/superpowers/specs/2026-10-08-sut-pattern-
        # teleport-design.md. None whenever no SUT pattern is active.
        self._sut_pattern_start: tuple[float, float] | None = None
        self._emitter_pattern_previews: dict[int, list[tuple[float, float]]] = {}
        self._trail = _DecimatedTrail()
        # Attached radar/sensor wedges (set_coverage_wedges), drawn each
        # paint over the cached static layer.
        self._coverage_wedges: list[CoverageWedge] = []
        self._show_coverage = True
        self._comm_links: list[CommLinkLine] = []
        self._show_comm_links = True
        self._ridge_markers: list[tuple[float, float]] = []
        self._show_ridges = True
        # Per-airborne-emitter trails, keyed by marker id since there can be
        # several emitters flying at once, each with its own independent
        # trail rather than one shared line. Same _DecimatedTrail approach
        # as the aircraft's own _trail above, just one instance per emitter
        # instead of a single one.
        self._emitter_trails: dict[int, _DecimatedTrail] = {}
        self._aircraft_pos: tuple[float, float] | None = None
        # The "find it" flash (flash_at): (lat, lon, time.monotonic() it
        # started), or None. _flash_timer repaints it until _FLASH_SEC ends.
        self._flash: tuple[float, float, float] | None = None
        self._flash_timer = QTimer(self)
        self._flash_timer.setInterval(30)
        self._flash_timer.timeout.connect(self._on_flash_tick)
        self._aircraft_heading = 0.0
        self._has_aircraft = False
        self._show_aircraft_trail = True
        self._show_emitter_trails = True
        self._show_markers = True
        # The single shared EmitterIdentityRegistry MainWindow owns (see
        # fgcore/mapping/emitter_identity.py's own module docstring). None
        # until set_identity_registry is called; every airborne emitter
        # falls back to the shared kind-level color
        # (_MARKER_COLORS[EMITTER_AIRBORNE]) until then, so a caller that
        # never wires this up (e.g. a test) still works.
        self._identity_registry: EmitterIdentityRegistry | None = None
        self._show_legend = True
        # Independent layer toggles alongside Aircraft & Trail/Emitter
        # Trails/Points on Map. Both default True (show everything) so
        # existing behavior is unchanged until a user actually unchecks
        # one.
        self._show_pattern_previews = True
        self._show_replay = True
        # "Lock Map" - disables wheel-zoom and drag-pan so the view can't be
        # nudged by an accidental scroll/drag; +/- buttons and Reset
        # View/Center on Aircraft still work, since those are deliberate.
        self._locked = False

        # Zero-arg callable returning {marker_id: name} for every currently-
        # placed airborne emitter, regardless of whether its control dialog
        # is open - queried fresh on every right-click (not cached) so
        # contextMenuEvent always reflects whichever emitters currently
        # exist. Same "give me the latest value" callable pattern as
        # PatternsPanel's own _position_provider, set via
        # set_route_waypoint_targets_provider.
        self._route_waypoint_targets_provider = None

        # Session replay (see ReplayPanel/MainWindow._on_replay_tick) - the
        # full recorded path (drawn once, uniform color, not a fading
        # trail - unlike the live aircraft/emitter trails this doesn't grow
        # over time, it's the *whole* session loaded up front) plus the
        # current scrub position, a visually distinct marker from the live
        # "SUT" aircraft icon since both can be on screen at once.
        # Decimated once by set_replay_route, not redone every paintEvent -
        # see that method's own docstring for the inefficiency this avoids.
        # Only the decimated points are kept - the raw, full-resolution
        # list has no other consumer, so keeping it around would just
        # duplicate a potentially tens-of-thousands-of-points-long list in
        # memory for the entire time a session's loaded, for nothing.
        self._replay_route_points: list[tuple[float, float]] = []
        self._replay_pos: tuple[float, float] | None = None
        self._replay_heading = 0.0
        # Every emitter present during the recorded session - marker_id ->
        # (lat, lon, heading_deg, kind_value, name), replaced wholesale
        # every replay tick/seek (see
        # MainWindow._display_replay_position), not appended to like a
        # trail.
        self._replay_emitters: dict[int, tuple[float, float, float, str, str]] = {}

        # The currently active navigation target (set by "Fly To" or a
        # Route Manager destination) - drawn as a dashed line from the
        # aircraft to it, so it's visually obvious where the aircraft is
        # actually headed instead of having to trust the autopilot state.
        self._target_pos: tuple[float, float] | None = None
        self._target_label = ""

        self._center_lat = (_NEUTRAL_BOUNDS["min_lat"] + _NEUTRAL_BOUNDS["max_lat"]) / 2
        self._center_lon = (_NEUTRAL_BOUNDS["min_lon"] + _NEUTRAL_BOUNDS["max_lon"]) / 2
        self._zoom = 5.0
        self._fitted_once = False

        # Three independent world tile caches - one per basemap layer
        # (fgcore/data/tile_cache{,_standard,_terrain}/{z}/{x}/{y}.*,
        # fetched offline via scripts/fetch_map_tiles.py) - mutually
        # exclusive with a custom single-image background, whichever was
        # set most recently wins (see set_layer_tile_cache_dir/
        # set_background_image). _active_layer picks which one
        # _paint_tiles actually reads from (see set_map_layer); switching
        # layers never changes _tile_mode_active - only set_background_image
        # and set_layer_tile_cache_dir do, so picking a layer that hasn't
        # been fetched yet still gets _paint_tiles' own "no cached tiles"
        # hint rather than silently falling back to a custom background
        # image. Each *_pixmap_cache dict is in-memory only (cleared on
        # that layer's cache-dir change), separate from the on-disk cache -
        # avoids re-reading the same tile file from disk every static-
        # layer rebuild.
        self._layer_tile_dirs: dict[str, str | None] = {"satellite": None, "standard": None, "terrain": None}
        self._layer_tile_pixmap_caches: dict[str, dict[tuple[int, int, int], QPixmap | None]] = {
            "satellite": {}, "standard": {}, "terrain": {},
        }
        # Memoizes _tile_with_source_rect's ancestor search (see its own
        # docstring) per (zoom, tile_x, tile_y) - a coarser-zoom fallback
        # walks potentially several directory stats per miss, and the same
        # tile is re-requested on every static-layer rebuild while panned/
        # zoomed to the same spot. Cleared alongside the pixmap cache
        # whenever that layer's cache dir changes.
        self._layer_tile_fallback_caches: dict[str, dict[tuple[int, int, int], tuple[QPixmap, QRectF] | None]] = {
            "satellite": {}, "standard": {}, "terrain": {},
        }
        self._active_layer = "satellite"
        self._tile_mode_active = False
        # The real geographic extent each layer's cache was actually
        # fetched for (scanned from disk - see _scan_layer_content_bounds
        # - whenever set_layer_tile_cache_dir sets a path) - used as the
        # active layer's own zoom-out floor in _min_zoom_for_content, so
        # zooming out never goes past where that layer's own real content
        # ends. None until scanned (or if the cache dir has no tiles at
        # all yet).
        self._layer_content_bounds: dict[str, dict | None] = {"satellite": None, "standard": None, "terrain": None}
        # The finest zoom level each layer's cache actually has (scanned
        # alongside _layer_content_bounds) - used as the active layer's
        # own zoom-in ceiling in _max_zoom_for_content, so zooming in
        # never goes past where that layer's real tiles stop existing
        # (past it, every tile is a guaranteed "No cached tiles" miss -
        # see _paint_tiles). None until scanned, or if the cache dir has
        # no tiles at all yet.
        self._layer_max_zoom: dict[str, int | None] = {"satellite": None, "standard": None, "terrain": None}

        # Optional second tile set (fgcore/data/label_tile_cache/{z}/{x}/{y}.png,
        # fetched via scripts/fetch_map_tiles.py --layer labels) drawn on top
        # of each imagery tile at the same rect - place names and borders
        # from Esri's Reference/World_Boundaries_and_Places service, which
        # publishes the exact same z/x/y grid as World_Imagery specifically
        # so the two composite directly. Independent of _tile_cache_dir:
        # missing/unset just means imagery renders unlabeled, same
        # missing-tile tolerance as the imagery layer itself.
        self._label_tile_cache_dir: str | None = None
        self._label_tile_pixmap_cache: dict[tuple[int, int, int], QPixmap | None] = {}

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
        self._static_render_zoom = self._zoom

        # The Terrain Editor's tools and outlines (E2): it gets every mouse/key event first and paints after the
        # static layer. Imported here, not at the top, because it reads this module's _MARKER_HIT_RADIUS_PX.
        from fgcore.gui.widgets.terrain_overlay import TerrainOverlay
        self.terrain_overlay = TerrainOverlay(self)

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
        self._tile_mode_active = False
        self.reset_view()

    def clear_background_image(self) -> None:
        self._background_pixmap = None
        self._background_bounds = None
        self.reset_view()

    def set_layer_tile_cache_dir(self, layer: str, path: str | None) -> None:
        """Enables (or disables, if None) rendering the named basemap
        layer ("satellite"/"standard"/"terrain") from a world tile cache
        fetched by scripts/fetch_map_tiles.py - mutually exclusive with a
        custom single-image background (set_background_image), whichever
        was called most recently wins, same precedence that already
        existed between load/clear for the single-image case. Missing
        tiles just render as a blank placeholder, not an error - each
        layer's cache is expected to be partial (only whatever area/zoom
        range was actually fetched for it). _tile_mode_active is
        recomputed from whether ANY layer now has a path, not just this
        one - clearing one layer while another still has tiles must not
        fall back to the custom background image."""
        if layer not in self._layer_tile_dirs:
            raise ValueError(f"unknown map layer {layer!r}")
        self._layer_tile_dirs[layer] = path
        self._layer_tile_pixmap_caches[layer] = {}
        self._layer_tile_fallback_caches[layer] = {}
        self._layer_content_bounds[layer] = None if path is None else _scan_layer_content_bounds(path)
        self._layer_max_zoom[layer] = None if path is None else _scan_layer_max_zoom(path)
        if path is not None:
            self._background_pixmap = None
            self._background_bounds = None
        self._tile_mode_active = any(d is not None for d in self._layer_tile_dirs.values())
        self._invalidate_static()

    def set_tile_cache_dir(self, path: str | None) -> None:
        """Shortcut for set_layer_tile_cache_dir("satellite", path) - kept
        under its original name since every existing caller (MapPanel,
        MainWindow's default-background auto-detect) already uses it for
        the satellite layer specifically."""
        self.set_layer_tile_cache_dir("satellite", path)

    def set_map_layer(self, layer: str) -> None:
        """Switches which of the three pre-fetched tile sets _paint_tiles
        reads from - called by MapPanel's Satellite/Standard/Terrain
        toggle buttons. Does not itself engage or disengage tile mode
        (see _tile_mode_active) - only which already-active layer is
        shown."""
        if layer not in self._layer_tile_dirs:
            raise ValueError(f"unknown map layer {layer!r}")
        self._active_layer = layer
        self._invalidate_static()

    def set_label_tile_cache_dir(self, path: str | None) -> None:
        """Enables (or disables, if None) drawing the place-names/borders
        overlay (fgcore/data/label_tile_cache/, fetched by
        scripts/fetch_map_tiles.py --layer labels) on top of the imagery
        tile cache. Independent of set_tile_cache_dir - has no effect if
        no imagery tile cache is active, and missing label tiles just
        leave that area unlabeled rather than erroring."""
        self._label_tile_cache_dir = path
        self._label_tile_pixmap_cache = {}
        self._invalidate_static()

    def active_tile_dirs(self) -> tuple[str | None, str | None]:
        """The tile folders the map shows now, for the 3D View's imagery:
        the active layer's folder ({z}/{x}/{y}.jpg) and the place-names
        overlay's folder ({z}/{x}/{y}.png). The overlay is only drawn on
        the satellite layer, so it is None on the others. (None, None)
        when the map uses a single background image instead of tiles."""
        if not self._tile_mode_active:
            return None, None
        labels = self._label_tile_cache_dir if self._active_layer == "satellite" else None
        return self._layer_tile_dirs.get(self._active_layer), labels

    def redraw_static(self) -> None:
        """Public form of _invalidate_static: the static layer (tiles, markers) is rebuilt on the next paint.
        MainWindow calls it when terrain changes."""
        self._invalidate_static()

    def _invalidate_static(self) -> None:
        self._static_dirty = True
        self.update()

    def set_aircraft_position(self, lat: float, lon: float, heading_deg: float) -> None:
        self._aircraft_pos = (lat, lon)
        self._aircraft_heading = heading_deg
        self._has_aircraft = True
        self._trail.append(lat, lon)
        self.update()

    def clear_trail(self) -> None:
        self._trail.clear()
        self.update()

    def record_emitter_position(self, marker_id: int, lat: float, lon: float) -> None:
        """Appends to marker_id's own trail, creating it on first use -
        called every airborne-emitter tick (MainWindow._on_airborne_
        emitter_tick, ~1Hz) alongside the existing position update, same
        "update position + append trail in one call" shape as
        set_aircraft_position above."""
        trail = self._emitter_trails.setdefault(marker_id, _DecimatedTrail())
        trail.append(lat, lon)
        self.update()

    def clear_emitter_trail(self, marker_id: int) -> None:
        """Drops marker_id's trail entirely - called when that emitter's
        marker is removed, so a stale trail doesn't linger for an emitter
        that no longer exists (same reasoning as clearing its target line
        would if it were the active Fly To target)."""
        self._emitter_trails.pop(marker_id, None)
        self.update()

    def clear_all_emitter_trails(self) -> None:
        self._emitter_trails.clear()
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
        # Each styled object's graphics by id, for the trail, preview and
        # route painters, which only know the owner's id.
        self._graphics_by_id = {m.id: m.graphics for m in markers if m.id is not None and m.graphics is not None}
        if self._selected_marker_id is not None and all(m.id != self._selected_marker_id for m in markers):
            self._selected_marker_id = None
        self._invalidate_static()

    def set_selected_marker(self, marker_id: int | None) -> None:
        """Draws the selection ring around this marker (None clears it).
        The ring is painted on the dynamic layer, so it follows a moving
        airborne emitter without rebuilding the cached static layer."""
        self._selected_marker_id = marker_id
        self.update()

    def selected_marker_id(self) -> int | None:
        return self._selected_marker_id

    def _paint_selection(self, painter: QPainter) -> None:
        """Draws a cyan ring around the selected marker, if it is still
        in the marker list."""
        if self._selected_marker_id is None:
            return
        marker = next((m for m in self._markers if m.id == self._selected_marker_id), None)
        if marker is None:
            return
        center = self._to_pixel(marker.lat, marker.lon)
        painter.save()
        pen = QPen(QColor("#52dcf5"))
        pen.setWidthF(2.0)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(center, 14.0, 14.0)
        painter.restore()

    def flash_at(self, lat: float, lon: float) -> None:
        """Shows where lat/lon is with rings that grow out from it and fade,
        for _FLASH_SEC (the Object Browser's double-click / Zoom To), so an
        object is easy to spot among many."""
        self._flash = (lat, lon, time.monotonic())
        self._flash_timer.start()
        self.update()

    def _on_flash_tick(self) -> None:
        """Repaints the flash each 30 ms; stops and clears it once it has run
        for _FLASH_SEC."""
        if self._flash is None or time.monotonic() - self._flash[2] > _FLASH_SEC:
            self._flash = None
            self._flash_timer.stop()
        self.update()

    def _paint_flash(self, painter: QPainter) -> None:
        """Three yellow rings, a third of a cycle apart, each growing from
        10 px to 60 px across the point once every _FLASH_CYCLE_SEC and
        fading as it grows; the whole flash fades out over _FLASH_SEC."""
        if self._flash is None:
            return
        lat, lon, started = self._flash
        age = time.monotonic() - started
        if age > _FLASH_SEC:
            return
        center = self._to_pixel(lat, lon)
        painter.save()
        painter.setBrush(Qt.NoBrush)
        for ring in range(3):
            phase = (age / _FLASH_CYCLE_SEC + ring / 3.0) % 1.0
            alpha = int(255 * (1.0 - phase) * (1.0 - age / _FLASH_SEC))
            pen = QPen(QColor(255, 214, 10, alpha))
            pen.setWidthF(3.0)
            painter.setPen(pen)
            radius = 10.0 + 50.0 * phase
            painter.drawEllipse(center, radius, radius)
        painter.restore()

    def set_reference_markers(self, markers: list[MapMarker]) -> None:
        """Always-present, non-removable markers (e.g. bulk-loaded major
        airports) - see the field comment on self._reference_markers for
        why these are kept separate from set_markers(). Expected to be
        called once with a static list, not on every marker refresh."""
        self._reference_markers = markers
        self._invalidate_static()

    def set_scenario_route(
        self, start: tuple[float, float] | None, waypoints: list[tuple[float, float, str]], editable: bool,
    ) -> None:
        """Shows the scenario route: start is the airborne start point (None
        = no route drawn), waypoints are (lat, lon, label) in route order.
        editable lets the waypoints be dragged (scenario not running).
        An empty waypoints list hides the route."""
        self._scenario_route_start = start if waypoints else None
        self._scenario_route = list(waypoints)
        self._scenario_route_editable = editable
        if not editable:
            self._scenario_route_drag_index = None
        self.update()

    def set_planned_routes(self, routes: list[tuple[int, str, list, list]]) -> None:
        """Shows the airborne emitters' planned routes: one (marker id,
        name, flown path [(lat, lon)], waypoint dots [(lat, lon, label)])
        per emitter. The dots can be dragged (planned_route_point_moved)
        whenever the map isn't locked; a pattern passes no dots."""
        self._planned_routes = [(mid, name, list(path), list(dots)) for mid, name, path, dots in routes]
        self._planned_drag = None
        self.update()

    def _planned_waypoint_at(self, pos: QPointF) -> tuple[int, int] | None:
        """(route index, waypoint index) of the planned waypoint dot nearest
        pos within _MARKER_HIT_RADIUS_PX, or None. A hidden emitter's
        route isn't drawn, so its dots can't be grabbed either."""
        for route_index, (marker_id, _name, _path, dots) in enumerate(self._planned_routes):
            if not self._owner_shown(marker_id):
                continue
            index = self._waypoint_index_at(pos, dots)
            if index is not None:
                return route_index, index
        return None

    def _scenario_route_waypoint_at(self, pos: QPointF) -> int | None:
        """Index of the scenario route waypoint drawn within
        _MARKER_HIT_RADIUS_PX of pos (the nearest one), or None."""
        if not effective_show(self._sut_graphics):
            return None  # a hidden SUT's route isn't drawn
        return self._waypoint_index_at(pos, self._scenario_route)

    def _waypoint_index_at(self, pos: QPointF, points: list) -> int | None:
        """Index of the (lat, lon, label) point drawn nearest pos within
        _MARKER_HIT_RADIUS_PX, or None."""
        best, best_distance = None, _MARKER_HIT_RADIUS_PX
        for index, (lat, lon, _label) in enumerate(points):
            px = self._to_pixel(lat, lon)
            distance = math.hypot(pos.x() - px.x(), pos.y() - px.y())
            if distance <= best_distance:
                best, best_distance = index, distance
        return best

    def set_sut_pattern_preview(self, points: list[tuple[float, float]]) -> None:
        self._sut_pattern_preview = points
        self._invalidate_static()

    def clear_sut_pattern_preview(self) -> None:
        self.set_sut_pattern_preview([])

    def set_sut_pattern_start(self, lat: float, lon: float) -> None:
        self._sut_pattern_start = (lat, lon)
        self._invalidate_static()

    def clear_sut_pattern_start(self) -> None:
        self._sut_pattern_start = None
        self._invalidate_static()

    def set_emitter_pattern_preview(self, marker_id: int, points: list[tuple[float, float]]) -> None:
        self._emitter_pattern_previews[marker_id] = points
        self._invalidate_static()

    def clear_emitter_pattern_preview(self, marker_id: int) -> None:
        if self._emitter_pattern_previews.pop(marker_id, None) is not None:
            self._invalidate_static()

    def clear_all_emitter_pattern_previews(self) -> None:
        if self._emitter_pattern_previews:
            self._emitter_pattern_previews = {}
            self._invalidate_static()

    def pattern_previews(self) -> tuple[list[tuple[float, float]], dict[int, list[tuple[float, float]]]]:
        """Copies of the drawn route previews: the SUT's (lat, lon) points
        and each airborne emitter's, by marker id. The 3D View draws the
        same routes."""
        return list(self._sut_pattern_preview), {mid: list(points) for mid, points
                                                 in self._emitter_pattern_previews.items()}

    def set_coverage_wedges(self, wedges: list[CoverageWedge]) -> None:
        """Replaces the wedges (MainWindow sends them on every 50 ms emitter
        tick, so a scanning radar's sweep line turns smoothly). Drawn on top of the
        cached static layer, so no static rebuild is needed."""
        self._coverage_wedges = wedges
        self.update()

    def set_show_coverage(self, enabled: bool) -> None:
        """View > Show Sensor Coverage."""
        self._show_coverage = enabled
        self.update()

    def _paint_coverage_wedges(self, painter: QPainter) -> None:
        """Each wedge as a translucent pie slice. QPainter angles start at
        3 o'clock and run anticlockwise in 1/16 degree, so a compass
        azimuth a is Qt angle 90 - a: the slice from compass c - h to
        c + h starts at Qt angle 90 - (c + h) and spans 2h. The radius
        uses the view centre's metres per pixel, the same approximation as
        the range rings. A wedge with no radius or no width is skipped, and
        so is one whose centre azimuth is not finite (a NaN or infinite
        heading or facing would make round() raise and stop the rest of
        the map's painting every frame); one covering the full 360 degrees
        is drawn as a circle. A "faint" wedge is the same with a lighter
        fill; a "line" wedge is one line from the centre at its azimuth
        (its width is ignored)."""
        metres_per_pixel = web_mercator.meters_per_pixel(self._center_lat, self._zoom)
        for wedge in self._coverage_wedges:
            radius_px = wedge.radius_km * 1000.0 / metres_per_pixel
            is_line = wedge.style == "line"
            if (
                not (radius_px > 0.0 and (is_line or wedge.half_width_deg > 0.0))
                or not math.isfinite(radius_px)
                or not math.isfinite(wedge.center_az_deg)
                or not (is_line or math.isfinite(wedge.half_width_deg))
            ):
                continue
            pos = self._to_pixel(wedge.lat, wedge.lon)
            rgb = _RADAR_WEDGE_RGB if wedge.is_radar else _SENSOR_WEDGE_RGB
            if is_line:
                azimuth = math.radians(wedge.center_az_deg)
                end = QPointF(pos.x() + radius_px * math.sin(azimuth), pos.y() - radius_px * math.cos(azimuth))
                painter.setPen(QPen(QColor(*rgb, _SWEEP_LINE_ALPHA), 2))
                painter.drawLine(pos, end)
                continue
            painter.setPen(QPen(QColor(*rgb, _WEDGE_EDGE_ALPHA), 1))
            fill_alpha = _WEDGE_FAINT_FILL_ALPHA if wedge.style == "faint" else _WEDGE_FILL_ALPHA
            painter.setBrush(QBrush(QColor(*rgb, fill_alpha)))
            rect = QRectF(pos.x() - radius_px, pos.y() - radius_px, 2 * radius_px, 2 * radius_px)
            if wedge.half_width_deg >= 180.0:
                painter.drawEllipse(rect)
                continue
            start_deg = 90.0 - (wedge.center_az_deg + wedge.half_width_deg)
            painter.drawPie(rect, round(start_deg * 16), round(2 * wedge.half_width_deg * 16))

    def set_comm_links(self, lines: list[CommLinkLine]) -> None:
        """Replaces the comm link lines (MainWindow sends them every
        line-of-sight tick, and an empty list when links are cleared).
        Drawn on top of the cached static layer, so no static rebuild is
        needed."""
        self._comm_links = list(lines)
        self.update()

    def set_show_comm_links(self, enabled: bool) -> None:
        """View > Show Comm Links."""
        self._show_comm_links = enabled
        self.update()

    def set_ridge_markers(self, points: list[tuple[float, float]]) -> None:
        """Replaces the blocking-ridge markers (E3): the terrain points that block an emitter's view of
        the SUT this tick. MainWindow sends them every line-of-sight tick."""
        self._ridge_markers = list(points)
        self.update()

    def set_show_ridges(self, enabled: bool) -> None:
        """View > Show Blocking Ridges."""
        self._show_ridges = enabled
        self.update()

    def _paint_ridge_markers(self, painter: QPainter) -> None:
        """A 5-pixel x in the terrain-reason colour at each blocking ridge."""
        painter.setPen(QPen(QColor(*_RIDGE_RGB), 2))
        for lat, lon in self._ridge_markers:
            p = self._to_pixel(lat, lon)
            painter.drawLine(QPointF(p.x() - 5, p.y() - 5), QPointF(p.x() + 5, p.y() + 5))
            painter.drawLine(QPointF(p.x() - 5, p.y() + 5), QPointF(p.x() + 5, p.y() - 5))

    def _paint_comm_links(self, painter: QPainter) -> None:
        """Each link hop as a 2-pixel line between its two ends' map
        positions, in its status colour (an unknown status draws red),
        dashed when terrain blocks it. A jamming line is 1 pixel, purple
        and dotted."""
        for line in self._comm_links:
            if line.status == JAM_LINE_STATUS:
                pen = QPen(QColor(*_JAM_LINE_RGB, _SWEEP_LINE_ALPHA), 1)
                pen.setStyle(Qt.DotLine)
                painter.setPen(pen)
                painter.drawLine(self._to_pixel(line.lat1, line.lon1), self._to_pixel(line.lat2, line.lon2))
                continue
            rgb = _COMM_LINK_RGB.get(line.status, _COMM_LINK_RGB[STATUS_DOWN])
            pen = QPen(QColor(*rgb, _SWEEP_LINE_ALPHA), 2)
            if line.blocked:
                pen.setStyle(Qt.DashLine)
            painter.setPen(pen)
            painter.drawLine(self._to_pixel(line.lat1, line.lon1), self._to_pixel(line.lat2, line.lon2))

    def set_show_aircraft_trail(self, enabled: bool) -> None:
        self._show_aircraft_trail = enabled
        self.update()

    def set_show_emitter_trails(self, enabled: bool) -> None:
        self._show_emitter_trails = enabled
        self.update()

    def set_show_markers(self, enabled: bool) -> None:
        """"Points on Map" toggle - see _paint_markers' own comment for
        why this only ever hides non-emitter markers (Waypoint/
        Destination/Airport), never an emitter. Named for what it's
        meant to control; it used to blanket-hide every marker kind
        including emitters, which both contradicted the name and had no
        separate way to bring emitters back - unlike "Emitter Trails",
        which already was emitter-specific, this one wasn't, and a user
        unchecking it to declutter waypoints could lose track of an
        emitter they'd placed (never deleted, just invisible) with no
        obvious way to tell the two apart on screen."""
        self._show_markers = enabled
        self._invalidate_static()

    def set_identity_registry(self, registry: EmitterIdentityRegistry) -> None:
        """Called once by MainWindow right after constructing both this
        view and its shared EmitterIdentityRegistry - see that class's own
        module docstring for why one shared instance, not a color this
        view would otherwise compute independently from emitters_panel.py.
        Markers/trails/pattern previews are part of the static layer's
        cache (see _rebuild_static_layer) - invalidated here so a registry
        swap (there's normally only ever one, but tests construct fresh
        ones) is reflected immediately instead of waiting for the next
        unrelated repaint trigger."""
        self._identity_registry = registry
        self._invalidate_static()

    def set_show_legend(self, enabled: bool) -> None:
        self._show_legend = enabled
        self.update()

    def set_show_pattern_previews(self, enabled: bool) -> None:
        """Independent toggle for the dashed planned-pattern outlines
        (SUT's and every airborne emitter's) - part of the static layer
        cache (see _rebuild_static_layer), so this needs a full
        invalidate, not just update()."""
        self._show_pattern_previews = enabled
        self._invalidate_static()

    def set_show_replay(self, enabled: bool) -> None:
        """Hides every replay-related layer (route, position, replayed
        emitters) at once without touching replay playback itself. Drawn
        in the per-frame overlay, not the static cache, so a plain
        update() (not _invalidate_static) is enough."""
        self._show_replay = enabled
        self.update()

    def set_fonts(self, fonts: dict | None) -> None:
        """The scenario's fonts (ScenarioInfo.fonts; None = the defaults):
        Small for the grid and contour labels, Medium for labels, routes
        and the legend, Large for the no-map message, and each object's
        label in its own Label font."""
        if fonts != self._fonts:
            self._fonts = fonts
            self._invalidate_static()
            self.update()

    def _font(self, size: str | None) -> QFont:
        """The scenario's 2D font of a size ("small"/"medium"/"large", None =
        Medium) as a QFont. A caller may still make it bold on top."""
        spec = font_value(self._fonts, "2d", size)
        font = QFont(spec["family"])
        font.setPointSize(spec["size"])
        font.setBold(spec["bold"])
        font.setItalic(spec["italic"])
        return font

    def set_sut_graphics(self, graphics: ObjectGraphics | None) -> None:
        """The SUT's 2D Graphics settings (None = today's look): its icon
        colour, label and show, and its trail, pattern preview and
        scenario route colour and width."""
        self._sut_graphics = graphics
        self._invalidate_static()
        self.update()

    def _owner_graphics(self, marker_id: int | None) -> ObjectGraphics | None:
        """The graphics of the emitter with this id (None = today's look)."""
        return self._graphics_by_id.get(marker_id)

    def _owner_shown(self, marker_id: int | None) -> bool:
        """False when that emitter's graphics hide it on the 2D Map."""
        return effective_show(self._owner_graphics(marker_id))

    @staticmethod
    def _line_width(graphics: ObjectGraphics | None, default: int = 2) -> int:
        return graphics.line_width if graphics is not None and graphics.line_width else default

    def _emitter_color(self, marker_id: int | None) -> QColor:
        """The color an airborne emitter's marker glyph/trail/pattern
        preview should paint in - the colour chosen on its 2D Graphics page
        when set, else its own stable per-instance color if assigned,
        otherwise the shared kind-level default (see
        emitter_identity.py's own module docstring for why every airborne
        emitter having the same color is a real usability problem once
        several are on screen at once)."""
        graphics = self._owner_graphics(marker_id)
        if graphics is not None and graphics.colour:
            return QColor(graphics.colour)
        identity = self._identity_registry.get(marker_id) if self._identity_registry is not None and marker_id is not None else None
        if identity is not None:
            return QColor(*identity.color_rgb)
        return _MARKER_COLORS[MarkerKind.EMITTER_AIRBORNE]

    def _pattern_preview_color(self, marker_id: int | None) -> QColor:
        """Color for an emitter's dashed planned-pattern outline. Using the
        exact same RGB as that emitter's own solid marker/trail color
        (_emitter_color) would make the dashed preview visually disappear
        into its own trail wherever the two overlap - especially likely
        since a pattern preview and its own flown trail cover almost the
        same ground by definition.

        Still keyed off the emitter's own stable identity color (so "which
        dashed line belongs to which emitter" stays answerable at a glance
        across several patterns at once), just lightened well past the
        trail's own shade so the two are never visually the same line -
        same hue family, clearly different color."""
        return self._emitter_color(marker_id).lighter(165)

    def _fit_zoom_for_bounds(self, b: dict) -> float:
        """The zoom level that fits b's Mercator pixel span into this
        widget's current size (with margin) - projected at an arbitrary
        reference zoom first since Mercator's pixel-per-degree isn't
        constant, then converted to an absolute zoom via the scale factor
        needed (2**zoom scaling means a size ratio converts to a zoom
        delta via log2). Any reference_zoom value gives the same answer.

        Shared by reset_view (the default view on load/background-change)
        and _min_zoom_for_content (the live zoom-out floor) - both mean
        "the zoom at which this bounds rectangle fills the view," just
        used for different purposes, so the one calculation serves both
        rather than drifting out of sync if tuned separately."""
        margin = 0.9
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        reference_zoom = 10.0
        x0, y0 = web_mercator.lonlat_to_world_px(b["min_lon"], b["max_lat"], reference_zoom)
        x1, y1 = web_mercator.lonlat_to_world_px(b["max_lon"], b["min_lat"], reference_zoom)
        span_w = max(x1 - x0, 1e-6)
        span_h = max(y1 - y0, 1e-6)
        zoom_for_width = reference_zoom + math.log2((w * margin) / span_w)
        zoom_for_height = reference_zoom + math.log2((h * margin) / span_h)
        return max(_MIN_ZOOM, min(_MAX_ZOOM, min(zoom_for_width, zoom_for_height)))

    def _min_zoom_for_content(self) -> float:
        """The zoom-out floor: never zoom out past the point where
        whatever's actually on screen already fills the view - zooming
        out further only adds blank margin around a shrinking island of
        actual map, never shows more real content.

        A custom background image's own extent is the clearest case (it
        covers a known, fixed rectangle). In tile mode, the ACTIVE
        layer's own real content bounds (see _scan_layer_content_bounds,
        cached in _layer_content_bounds whenever set_layer_tile_cache_dir
        runs) serve the same role - this gives a layer fetched only for
        one region (today, all three layers, India-only) a real floor
        where its tiles actually stop existing, instead of a blank
        margin growing forever as you keep zooming out.

        Session 61 originally wanted this to also preserve "no floor,
        zoom out to the whole planet" for a layer fetched at world scope
        (its coarsest level's own bounds would span the globe, so
        _fit_zoom_for_bounds on them comes out to essentially _MIN_ZOOM
        on its own, with no special-casing needed) - moot as of session
        97, which deleted the satellite layer's own stray whole-world
        zoom 0-7 tiles (a leftover from an earlier, wider fetch than the
        India-scoped one actually wanted; this app is India-only now and
        doesn't offer a "world" fetch option any more either, see
        scripts/fetch_map_tiles.py). The mechanism itself is unchanged
        and would still do the right thing if a world-scope cache ever
        existed again.

        Session 103 added one more outer bound on top of the above: never
        return looser than the zoom that fits the whole of INDIA_BOUNDS -
        the same framing reset_view's own default view already uses, so
        "zoom out as far as this allows" always means "whole-country
        view," never a blank-margin crawl toward the whole planet, on any
        of the three tile layers or a custom background. A layer/
        background whose own real content is smaller than a country
        still gets the tighter of the two (max(...) below), so the
        original "stop at real content" behavior is unchanged for that
        case - this only raises the floor, never lowers it.

        Computed fresh on every call (cheap - a handful of floating-point
        ops against already-cached bounds, no I/O) rather than cached
        itself, so it automatically tracks window resizes and
        background/layer changes with no separate invalidation to
        maintain."""
        country_view_floor = self._fit_zoom_for_bounds(INDIA_BOUNDS)
        if self._background_bounds is not None:
            return max(country_view_floor, self._fit_zoom_for_bounds(self._background_bounds))
        if self._tile_mode_active:
            bounds = self._layer_content_bounds.get(self._active_layer)
            if bounds is not None:
                return max(country_view_floor, self._fit_zoom_for_bounds(bounds))
        return country_view_floor

    def _max_zoom_for_content(self) -> float:
        """The zoom-in ceiling: never zoom in past the point where the
        active layer's own real tiles stop existing - past it, every
        tile is a guaranteed cache miss (see _paint_tiles' own "No cached
        tiles" message), never more real detail.

        A custom background image has no such ceiling - Qt happily
        rescales a static image to any zoom, so this only applies in
        tile mode (see _scan_layer_max_zoom, cached in _layer_max_zoom
        whenever set_layer_tile_cache_dir runs)."""
        if self._background_bounds is None and self._tile_mode_active:
            max_zoom = self._layer_max_zoom.get(self._active_layer)
            if max_zoom is not None:
                return float(max_zoom)
        return _MAX_ZOOM

    def reset_view(self) -> None:
        b = self._background_bounds or _NEUTRAL_BOUNDS
        self._center_lat = (b["min_lat"] + b["max_lat"]) / 2
        self._center_lon = (b["min_lon"] + b["max_lon"]) / 2
        self._zoom = self._fit_zoom_for_bounds(b)
        self._fitted_once = True
        self._invalidate_static()

    def center_on_aircraft(self) -> None:
        if self._aircraft_pos is None:
            return
        self._center_lat, self._center_lon = self._aircraft_pos
        self._invalidate_static()

    def center_latlon(self) -> tuple[float, float]:
        """Current map center (lat, lon)."""
        return self._center_lat, self._center_lon

    def center_on(self, lat: float, lon: float) -> None:
        """Pans the map so lat/lon is at the centre, keeping the zoom.
        Used by the Object Browser's Zoom To and when a scenario opens at
        its start position."""
        self._center_lat = lat
        self._center_lon = lon
        self._invalidate_static()

    def zoom_to_bounds(self, west: float, south: float, east: float, north: float) -> None:
        """Centres the map on a lat/lon box and zooms so the box fills about 90% of the view
        (_fit_zoom_for_bounds), kept within the zoom limits of the content shown. Used by the
        Terrain Editor's "Zoom to" on an edit or an import."""
        self._center_lat = (south + north) / 2
        self._center_lon = (west + east) / 2
        fit = self._fit_zoom_for_bounds({"min_lat": south, "max_lat": north, "min_lon": west, "max_lon": east})
        self._zoom = max(self._min_zoom_for_content(), min(self._max_zoom_for_content(), fit))
        self._invalidate_static()

    def set_locked(self, locked: bool) -> None:
        self._locked = locked

    def is_locked(self) -> bool:
        return self._locked

    def set_route_waypoint_targets_provider(self, provider) -> None:
        self._route_waypoint_targets_provider = provider

    def set_replay_route(self, points: list[tuple[float, float]]) -> None:
        """The full recorded path for the currently-loaded replay session -
        set once when a session is picked, not appended to like a live
        trail. Decimated once here rather than in _paint_replay_route:
        redoing the stride/islice decimation on every paintEvent (an
        O(len(points)) scan, not O(_REPLAY_ROUTE_MAX_SEGMENTS), since
        islice still has to step past every skipped element) would mean
        unbounded-by-session-length CPU churn on every one of the ~10
        repaints a second while a replay plays, for a route that never
        actually changes after being loaded. Only the position marker
        moves each tick - the route itself is decimated exactly once here
        and just replayed by _paint_replay_route from then on."""
        raw_len = len(points)
        if raw_len < 2:
            self._replay_route_points = []
        else:
            stride = max(1, raw_len // _REPLAY_ROUTE_MAX_SEGMENTS)
            decimated = list(islice(points, 0, None, stride))
            if decimated[-1] != points[-1]:
                decimated.append(points[-1])
            self._replay_route_points = decimated
        self.update()

    def set_replay_position(self, lat: float, lon: float, heading_deg: float) -> None:
        self._replay_pos = (lat, lon)
        self._replay_heading = heading_deg
        self.update()

    def set_replay_emitters(self, entries: dict[int, tuple[float, float, float, str, str]]) -> None:
        """entries: marker_id -> (lat, lon, heading_deg, kind_value, name)
        for every emitter present during the recorded session, at the
        current playback position - replaces the whole set every call
        (MainWindow._display_replay_position), not appended to."""
        self._replay_emitters = entries
        self.update()

    def clear_replay(self) -> None:
        self._replay_route_points = []
        self._replay_pos = None
        self._replay_emitters = {}
        self.update()

    def zoom_by(self, factor: float) -> None:
        """Zooms toward the widget's current center - shared by the +/-
        buttons; wheelEvent implements the same scale change but anchored
        at the cursor instead (see wheelEvent). factor is a size-ratio
        (e.g. 1.3 = 30% bigger), same public meaning as before the Web
        Mercator switch - converted internally to a zoom-level delta via
        log2, since Mercator's world size scales as 2**zoom."""
        if self._locked:
            return
        self._zoom = max(self._min_zoom_for_content(), min(self._max_zoom_for_content(), self._zoom + math.log2(factor)))
        self._invalidate_static()

    # -- projection ---------------------------------------------------------

    def _center_world_px(self) -> tuple[float, float]:
        return web_mercator.lonlat_to_world_px(self._center_lon, self._center_lat, self._zoom)

    def _to_pixel(self, lat: float, lon: float) -> QPointF:
        center_x, center_y = self._center_world_px()
        x, y = web_mercator.lonlat_to_world_px(lon, lat, self._zoom)
        return QPointF(self.width() / 2 + (x - center_x), self.height() / 2 + (y - center_y))

    def _to_latlon(self, point: QPointF) -> tuple[float, float]:
        center_x, center_y = self._center_world_px()
        world_x = center_x + (point.x() - self.width() / 2)
        world_y = center_y + (point.y() - self.height() / 2)
        lon, lat = web_mercator.world_px_to_lonlat(world_x, world_y, self._zoom)
        return lat, lon

    def _recenter_so_anchor_stays_at(self, screen_point: QPointF, anchor_lat: float, anchor_lon: float) -> None:
        """Adjusts _center_lat/_center_lon so that anchor_lat/anchor_lon
        keeps projecting to screen_point after a zoom or pan change - the
        shared algebra behind wheel-zoom-toward-cursor and drag-panning."""
        anchor_x, anchor_y = web_mercator.lonlat_to_world_px(anchor_lon, anchor_lat, self._zoom)
        center_x = anchor_x - (screen_point.x() - self.width() / 2)
        center_y = anchor_y - (screen_point.y() - self.height() / 2)
        self._center_lon, self._center_lat = web_mercator.world_px_to_lonlat(center_x, center_y, self._zoom)

    # -- Qt events ------------------------------------------------------------

    def showEvent(self, event) -> None:
        if not self._fitted_once:
            # Calling reset_view() synchronously here would compute the
            # auto-fit zoom from whatever size the widget reports *during
            # this event*, which on first show is often an intermediate
            # pre-layout size rather than the window's actual final size.
            # Since reset_view() latches _fitted_once=True so it never
            # re-fits later (preserving the user's own zoom across ordinary
            # resizes), a wrong first-size zoom would stick permanently -
            # it could round to a zoom level with no fetched tiles even
            # though the correct zoom for the final window size has tiles
            # cached, showing a spurious "No cached tiles" message.
            # Deferred one event-loop turn via QTimer.singleShot(0, ...) so
            # layout has settled to the real size by the time reset_view()
            # actually runs.
            QTimer.singleShot(0, self._fit_on_first_show)
        super().showEvent(event)

    def _fit_on_first_show(self) -> None:
        if not self._fitted_once:
            self.reset_view()
            self._invalidate_static()
            self.update()

    def resizeEvent(self, event) -> None:
        if not self._fitted_once:
            QTimer.singleShot(0, self._fit_on_first_show)
        else:
            # Bug fix (user ask: "fix the map zoom out cap ... we dont
            # need zoom out to go beyond"): _min_zoom_for_content's floor
            # depends on this widget's own current size (a bigger window
            # needs a higher - less zoomed-out - zoom to fill with the
            # same geographic bounds). zoom_by/wheelEvent already
            # re-clamp self._zoom against it, but only when the user
            # actually touches zoom - a resize (e.g. maximizing the
            # window after it was first shown smaller) left self._zoom at
            # whatever the OLD, smaller size's more-permissive floor
            # allowed, now stale and too far out for the new size, with
            # nothing to notice until the next zoom action. Re-clamping
            # here (cheap - no I/O, same floor/ceiling calls the zoom
            # actions already make) keeps the cap honest continuously
            # instead of only reactively. Clamps zoom only - never
            # recenters - so an ordinary resize never moves what's
            # already on screen, it only pulls zoom back in if the new
            # size's floor now disallows it.
            self._zoom = max(self._min_zoom_for_content(), min(self._max_zoom_for_content(), self._zoom))
            self._invalidate_static()
        super().resizeEvent(event)

    def wheelEvent(self, event) -> None:
        if self._locked:
            return
        anchor_lat, anchor_lon = self._to_latlon(event.position())
        factor = 1.15 if event.angleDelta().y() > 0 else (1 / 1.15)
        self._zoom = max(self._min_zoom_for_content(), min(self._max_zoom_for_content(), self._zoom + math.log2(factor)))
        self._recenter_so_anchor_stays_at(event.position(), anchor_lat, anchor_lon)
        self._invalidate_static()

    def mousePressEvent(self, event) -> None:
        if self.terrain_overlay.mouse_press(event):
            return
        if event.button() == Qt.RightButton and self.terrain_overlay.is_live() and not self._locked:
            # A drawing tool holds the left button, so the right one pans.
            self._drag_anchor_pos = event.position()
            self._drag_anchor_latlon = self._to_latlon(event.position())
            return
        if event.button() == Qt.LeftButton and self._armed_standoff_orbit is not None:
            marker = self._marker_at(event.position())
            if marker is None or marker.id is None or not marker.kind.is_emitter:
                self.hover_position_changed.emit(*self._to_latlon(event.position()))
                return  # stays armed - nudge the user to click an actual emitter marker
            self.standoff_orbit_target_requested.emit(marker.id, self._armed_standoff_orbit)
            self.set_armed_standoff_orbit(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and self._straight_line_run_fly_with_sut is not None:
            lat, lon = self._to_latlon(event.position())
            if self._straight_line_run_first_point is None:
                self._straight_line_run_first_point = (lat, lon)
                return  # stays armed - waiting for the second click
            lat_a, lon_a = self._straight_line_run_first_point
            self.straight_line_run_requested.emit(lat_a, lon_a, lat, lon, self._straight_line_run_fly_with_sut)
            self.set_armed_straight_line_run(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and self._route_builder_fly_with_sut is not None:
            pos = event.position()
            if self._route_builder_points:
                last_px = self._to_pixel(*self._route_builder_points[-1])
                if math.hypot(pos.x() - last_px.x(), pos.y() - last_px.y()) < _MARKER_HIT_RADIUS_PX:
                    # A double-click (or two clicks on the same spot)
                    # Qt sends through mousePressEvent again - silently
                    # duplicating the last point would corrupt the
                    # resulting flight path (a zero-radius instant-
                    # heading-snap at that corner, or a wrong start
                    # heading if it's the very first point). Reuses the
                    # same hit-radius this file already uses for marker
                    # click detection (_marker_at), in pixel space so the
                    # threshold means the same thing at any zoom level.
                    return
            lat, lon = self._to_latlon(pos)
            self._route_builder_points.append((lat, lon))
            self._invalidate_static()
            return
        if event.button() == Qt.LeftButton and self._armed_pattern is not None:
            lat, lon = self._to_latlon(event.position())
            kind, fly_with_sut = self._armed_pattern
            self.pattern_context_requested.emit(lat, lon, kind, fly_with_sut)
            self.set_armed_pattern(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and self._armed_emitter_kind is not None:
            lat, lon = self._to_latlon(event.position())
            if self._armed_insert:
                self.insert_click_requested.emit(lat, lon, self._armed_emitter_kind)
            else:
                self._request_marker_kind_placement(lat, lon, self._armed_emitter_kind)
            self.set_armed_emitter_kind(None)
            self.armed_kind_consumed.emit()
            return
        if event.button() == Qt.LeftButton and self._scenario_route_editable and not self._locked:
            # Every armed mode above has already had its turn, so a press
            # on a scenario route waypoint starts dragging it.
            index = self._scenario_route_waypoint_at(event.position())
            if index is not None:
                self._scenario_route_drag_index = index
                return
        if event.button() == Qt.LeftButton and not self._locked:
            # A press on a planned-route waypoint starts dragging it.
            hit = self._planned_waypoint_at(event.position())
            if hit is not None:
                self._planned_drag = hit
                return
        if event.button() == Qt.LeftButton:
            marker = self._marker_at(event.position())
            if marker is not None and marker.id is not None:
                self.set_selected_marker(marker.id)
                self.marker_selected.emit(marker.id)
            if not self._locked:
                self._drag_anchor_pos = event.position()
                self._drag_anchor_latlon = self._to_latlon(event.position())

    def mouseMoveEvent(self, event) -> None:
        if self.terrain_overlay.mouse_move(event):
            return
        lat, lon = self._to_latlon(event.position())
        self.hover_position_changed.emit(lat, lon)

        if self._scenario_route_drag_index is not None and event.buttons() & Qt.LeftButton:
            # Move the dragged waypoint with the mouse; the new place is
            # reported once, on release.
            _old_lat, _old_lon, label = self._scenario_route[self._scenario_route_drag_index]
            self._scenario_route[self._scenario_route_drag_index] = (lat, lon, label)
            self.update()
            return
        if self._planned_drag is not None and event.buttons() & Qt.LeftButton:
            route_index, index = self._planned_drag
            dots = self._planned_routes[route_index][3]
            dots[index] = (lat, lon, dots[index][2])
            self.update()
            return
        if self._drag_anchor_pos is not None and (event.buttons() & (Qt.LeftButton | Qt.RightButton)):
            anchor_lat, anchor_lon = self._drag_anchor_latlon
            self._recenter_so_anchor_stays_at(event.position(), anchor_lat, anchor_lon)
            # Scale is unchanged during a pan, so paintEvent can cheaply
            # translate the existing static-layer cache instead of
            # rebuilding it (thousands of markers) on every mouse-move -
            # _invalidate_static() forces a real rebuild once dragging stops.
            self.update()

    def mouseReleaseEvent(self, event) -> None:
        if self.terrain_overlay.mouse_release(event):
            return
        if event.button() == Qt.LeftButton and self._scenario_route_drag_index is not None:
            index = self._scenario_route_drag_index
            self._scenario_route_drag_index = None
            lat, lon, _label = self._scenario_route[index]
            self.scenario_route_point_moved.emit(index, lat, lon)
            return
        if event.button() == Qt.LeftButton and self._planned_drag is not None:
            route_index, index = self._planned_drag
            self._planned_drag = None
            marker_id, _name, _path, dots = self._planned_routes[route_index]
            lat, lon, _label = dots[index]
            self.planned_route_point_moved.emit(marker_id, index, lat, lon)
            return
        if event.button() in (Qt.LeftButton, Qt.RightButton):
            if self._drag_anchor_pos is not None:
                self._invalidate_static()
            self._drag_anchor_pos = None
            self._drag_anchor_latlon = None

    def mouseDoubleClickEvent(self, event) -> None:
        if self.terrain_overlay.mouse_double_click(event):
            return
        super().mouseDoubleClickEvent(event)

    def leaveEvent(self, event) -> None:
        self.terrain_overlay.cursor_left()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:
        if self.terrain_overlay.key_press(event):
            return
        if event.key() == Qt.Key_Escape:
            if self._any_armed():
                # Escape cancels an armed click-to-place without also
                # exiting fullscreen (escape_pressed's other consumer) -
                # the two are different "cancel" scopes and firing both
                # would be surprising mid-placement.
                self.disarm_all()
            else:
                self.escape_pressed.emit()
        else:
            super().keyPressEvent(event)

    def disarm_all(self) -> None:
        """Cancels every armed click-to-place: an emitter kind or Insert
        Object's Click on 2D Map, a pattern, a standoff orbit, a straight
        line run and the route builder (with its points so far). Then emits
        armed_kind_consumed so the Scenario Options tree drops its armed
        item too. Used by Esc and when a scenario is closed, so a click
        armed in one scenario never places an object in the next."""
        self.set_armed_emitter_kind(None)
        self.set_armed_pattern(None)
        self.set_armed_standoff_orbit(None)
        self.set_armed_straight_line_run(None)
        self.set_armed_route_builder(None)
        self.terrain_overlay.cancel()
        self.armed_kind_consumed.emit()

    def _any_armed(self) -> bool:
        """True while any click-to-place is armed or a Terrain Editor drawing tool is active."""
        return self._other_armed() or self.terrain_overlay.drawing_tool()

    def _other_armed(self) -> bool:
        """True while an emitter kind, pattern, standoff orbit, straight-line run or the route builder is armed
        (everything except the terrain tools, which step aside for these)."""
        return (
            self._armed_emitter_kind is not None
            or self._armed_pattern is not None
            or self._armed_standoff_orbit is not None
            or self._straight_line_run_fly_with_sut is not None
            or self._route_builder_fly_with_sut is not None
        )

    def set_armed_emitter_kind(self, kind: MarkerKind | None) -> None:
        """Arms/disarms click-to-place for one emitter kind or
        MarkerKind.WAYPOINT - see _armed_emitter_kind's docstring. Called
        by MapPanel from ScenarioOptionsTree.armed_kind_changed."""
        self._armed_insert = False
        self._armed_emitter_kind = kind
        if kind is not None:
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self._route_builder_fly_with_sut = None
            self._clear_route_builder_points()
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def set_armed_insert_kind(self, kind: MarkerKind | None) -> None:
        """Arms one map click for Insert Object's Click on 2D Map. Same
        crosshair, Esc-to-cancel and single-click behaviour as
        set_armed_emitter_kind, but the click is reported through
        insert_click_requested."""
        self.set_armed_emitter_kind(kind)
        self._armed_insert = kind is not None

    def set_armed_pattern(self, kind: str | None, fly_with_sut: bool = False) -> None:
        """Arms/disarms click-to-place for one pattern kind - the tree's
        equivalent of set_armed_emitter_kind, routed to the exact same
        pattern_context_requested signal contextMenuEvent's "Fly Pattern
        Here" submenu already emits, so MainWindow._on_pattern_context_
        requested needs no changes to handle this new entry point."""
        self._armed_pattern = (kind, fly_with_sut) if kind is not None else None
        if kind is not None:
            self._armed_emitter_kind = None
            self._armed_insert = False
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self._route_builder_fly_with_sut = None
            self._clear_route_builder_points()
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def set_armed_standoff_orbit(self, fly_with_sut: bool | None) -> None:
        """Arms "click an existing emitter marker to orbit it" mode -
        None disarms. Mutually exclusive with every other armed state,
        same rule set_armed_pattern already follows."""
        self._armed_standoff_orbit = fly_with_sut
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_insert = False
            self._armed_pattern = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self._route_builder_fly_with_sut = None
            self._clear_route_builder_points()
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def set_armed_straight_line_run(self, fly_with_sut: bool | None) -> None:
        """Arms "click point A, then click point B" mode - None disarms
        and discards any already-captured first point."""
        self._straight_line_run_fly_with_sut = fly_with_sut
        self._straight_line_run_first_point = None
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_insert = False
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self._route_builder_fly_with_sut = None
            self._clear_route_builder_points()
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def _clear_route_builder_points(self) -> None:
        """Empties self._route_builder_points, invalidating the cached
        static layer ONLY if there was something to actually clear away.
        The route-builder's dashed preview is baked into _rebuild_static_
        layer's cached pixmap (see _paint_route_builder_preview) - a bare
        `self._route_builder_points = []` leaves that stale preview
        visible on screen until something unrelated (a pan, a zoom, a
        new marker) happens to force a real repaint. Every place that
        clears this list (every set_armed_* method's mutual-exclusion
        clearing, and this mode's own disarm) must go through this
        method instead of assigning directly, or the same bug recurs."""
        if self._route_builder_points:
            self._route_builder_points = []
            self._invalidate_static()
        else:
            self._route_builder_points = []

    def set_armed_route_builder(self, fly_with_sut: bool | None) -> None:
        """Arms "click to add a point, right-click to finish" multi-point
        route mode - None disarms and discards any points captured so
        far. Mutually exclusive with every other armed state, same rule
        every other set_armed_* method already follows. Unlike every
        other armed mode, a left-click while this is armed does NOT
        disarm or emit anything by itself - see mousePressEvent and
        contextMenuEvent, which is where this mode actually finishes or
        cancels."""
        self._route_builder_fly_with_sut = fly_with_sut
        self._clear_route_builder_points()
        if fly_with_sut is not None:
            self._armed_emitter_kind = None
            self._armed_insert = False
            self._armed_pattern = None
            self._armed_standoff_orbit = None
            self._straight_line_run_fly_with_sut = None
            self._straight_line_run_first_point = None
            self.setCursor(Qt.CrossCursor)
        elif not self._any_armed():
            self.setCursor(Qt.ArrowCursor)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasFormat(EMITTER_DRAG_MIME_TYPE):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasFormat(EMITTER_DRAG_MIME_TYPE):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        mime = event.mimeData()
        if not mime.hasFormat(EMITTER_DRAG_MIME_TYPE):
            return
        kind_name = bytes(mime.data(EMITTER_DRAG_MIME_TYPE)).decode("ascii")
        try:
            kind = MarkerKind[kind_name]
        except KeyError:
            return
        lat, lon = self._to_latlon(event.position())
        if not self._request_marker_kind_placement(lat, lon, kind):
            return
        event.acceptProposedAction()

    def _request_marker_kind_placement(self, lat: float, lon: float, kind: MarkerKind) -> bool:
        """Shared by the drag-drop (dropEvent) and click-to-arm
        (mousePressEvent) placement paths. Sends kind down the same signal
        the matching right-click menu item already uses, so a tree leaf
        and the right-click menu always place things the same way:
        - MarkerKind.WAYPOINT -> waypoint_context_requested, the right-
          click "Add Waypoint Here" path (MapPanel's name prompt, then
          MainWindow._on_point_added: the altitude/speed dialog, Route
          Manager append + activate, Navigation target/queue).
        - an emitter kind (MarkerKind.is_emitter) ->
          emitter_context_requested, the right-click "Add Emitter" path.
        Before this split every kind went to emitter_context_requested,
        so a Waypoint leaf produced an emitter-styled marker that never
        joined the route. Any other kind (e.g. AIRPORT/DESTINATION, which
        nothing offers as a placeable leaf) is ignored. Returns whether a
        signal was sent."""
        if kind is MarkerKind.WAYPOINT:
            self.waypoint_context_requested.emit(lat, lon)
            return True
        if kind.is_emitter:
            self.emitter_context_requested.emit(lat, lon, kind)
            return True
        return False

    def _marker_at(self, pos: QPointF) -> MapMarker | None:
        """Closest marker to pos within _MARKER_HIT_RADIUS_PX, if any -
        used by contextMenuEvent to offer "Remove" when right-clicking
        directly on a marker instead of empty map space, and by
        mousePressEvent to select a marker on left-click."""
        closest: MapMarker | None = None
        closest_dist = _MARKER_HIT_RADIUS_PX
        for marker in self._markers:
            marker_pos = self._to_pixel(marker.lat, marker.lon)
            dist = math.hypot(marker_pos.x() - pos.x(), marker_pos.y() - pos.y())
            if dist <= closest_dist:
                closest = marker
                closest_dist = dist
        return closest

    def contextMenuEvent(self, event) -> None:
        if self.terrain_overlay.is_live():
            return  # a drawing tool is active: the right button pans instead of opening this menu
        lat, lon = self._to_latlon(event.pos())
        marker = self._marker_at(event.pos())

        if self._route_builder_fly_with_sut is not None:
            builder_menu = QMenu(self)
            finish_action = None
            if len(self._route_builder_points) >= 2:
                finish_action = builder_menu.addAction(f"Finish Route ({len(self._route_builder_points)} points)")
            cancel_action = builder_menu.addAction("Cancel Route")
            chosen = builder_menu.exec(event.globalPos())
            # Deleted after use for the same reason as the main menu below.
            builder_menu.deleteLater()
            if finish_action is not None and chosen is finish_action:
                self.multi_point_route_requested.emit(list(self._route_builder_points), self._route_builder_fly_with_sut)
                self.set_armed_route_builder(None)
                self.armed_kind_consumed.emit()
            elif chosen is cancel_action:
                self.set_armed_route_builder(None)
                self.armed_kind_consumed.emit()
            return

        self.exec_context_menu(event.globalPos(), lat, lon, marker)

    def exec_context_menu(self, global_pos, lat: float | None, lon: float | None, marker: MapMarker | None,
                          extra=()) -> None:
        """Shows the map's right-click menu at global_pos (screen pixels)
        for the ground point lat/lon and the marker under the click (or
        None), runs the chosen item, and deletes the menu. The 3D View's
        right-click uses this too, so both views offer the same items.
        extra: [(label, callable)] shown first; with lat None only those."""
        menu, handle = self.build_context_menu(lat, lon, marker, extra)
        chosen = menu.exec(global_pos)
        # The menu is a child of this view, so without this every
        # right-click would leave one more hidden QMenu behind. deleteLater
        # waits for the event loop, so the chosen action is still alive
        # while handle runs.
        menu.deleteLater()
        handle(chosen)

    def build_context_menu(self, lat: float | None, lon: float | None, marker: MapMarker | None, extra=()):
        """(menu, handle) for exec_context_menu: the menu with every item
        that fits the click, and handle(chosen action) that runs one. Kept
        apart from showing it so checks can look at the items offscreen."""
        menu = QMenu(self)
        # The caller's own items (the 3D View's Properties..., Look at...)
        # come first; with no ground point (a click on the sky) they are
        # the whole menu.
        extra_actions = {menu.addAction(label): callback for label, callback in extra}
        if lat is None:
            return menu, lambda chosen: extra_actions[chosen]() if chosen in extra_actions else None
        if extra_actions:
            menu.addSeparator()

        # "Move SUT Here..." is offered first and always: it teleports the
        # SUT to the clicked point after the handler asks for altitude,
        # heading and speed.
        move_sut_action = menu.addAction("Move SUT Here...")
        menu.addSeparator()

        remove_action = None
        stop_emitter_pattern_action = None
        if marker is not None and marker.id is not None:
            remove_action = menu.addAction(f'Remove "{marker.name}"')
            if marker.id in self._emitter_pattern_previews:
                stop_emitter_pattern_action = menu.addAction(f'Stop "{marker.name}"\'s Pattern')
            menu.addSeparator()

        standoff_new_emitter_action = None
        standoff_fly_sut_action = None
        if marker is not None and marker.id is not None and marker.kind.is_emitter:
            standoff_menu = menu.addMenu("Standoff Orbit Around This")
            standoff_new_emitter_action = standoff_menu.addAction("New Airborne Emitter")
            standoff_fly_sut_action = standoff_menu.addAction("Main Aircraft (SUT)")

        stop_sut_pattern_action = None
        if self._sut_pattern_preview:
            stop_sut_pattern_action = menu.addAction("Stop SUT Pattern")
            menu.addSeparator()

        add_waypoint_action = menu.addAction("Add Waypoint Here")
        emitter_menu = menu.addMenu("Add Emitter")
        emitter_actions = {}
        for label, kind in EMITTER_MENU_KINDS:
            emitter_actions[emitter_menu.addAction(label)] = kind

        # "Fly Pattern Here" - two submenus (new airborne emitter / main
        # aircraft) rather than a flat 6-item list, so it reads the same
        # "who does this" question the Patterns panel's two buttons per card
        # already ask, just from the map instead.
        pattern_menu = menu.addMenu("Fly Pattern Here")
        new_emitter_menu = pattern_menu.addMenu("New Airborne Emitter")
        fly_sut_menu = pattern_menu.addMenu("Main Aircraft (SUT)")
        pattern_actions = {}
        for label, kind in _PATTERN_MENU_KINDS:
            pattern_actions[new_emitter_menu.addAction(label)] = (kind, False)
            pattern_actions[fly_sut_menu.addAction(label)] = (kind, True)

        straight_line_menu = menu.addMenu("Straight-Line Run From Here")
        straight_line_new_emitter_action = straight_line_menu.addAction("New Airborne Emitter")
        straight_line_fly_sut_action = straight_line_menu.addAction("Main Aircraft (SUT)")

        route_builder_menu = menu.addMenu("Start Multi-Point Route Here")
        route_builder_new_emitter_action = route_builder_menu.addAction("New Airborne Emitter")
        route_builder_fly_sut_action = route_builder_menu.addAction("Main Aircraft (SUT)")

        # "Add Route Waypoint To" - offered for every airborne emitter
        # regardless of dialog state, see
        # EmittersPanel.airborne_emitter_names/add_route_waypoint, the
        # latter opens the target's dialog itself if needed. Queried fresh
        # every right-click rather than cached, so a newly-added or
        # removed emitter is always reflected correctly.
        waypoint_targets = self._route_waypoint_targets_provider() if self._route_waypoint_targets_provider else {}
        waypoint_target_actions = {}
        if waypoint_targets:
            waypoint_target_menu = menu.addMenu("Add Route Waypoint To")
            for target_marker_id, target_name in waypoint_targets.items():
                action = waypoint_target_menu.addAction(target_name)
                waypoint_target_actions[action] = target_marker_id

        def handle(chosen) -> None:
            """Runs the chosen item (None: the menu was dismissed)."""
            if chosen is None:
                return
            if chosen in extra_actions:
                extra_actions[chosen]()
                return
            if chosen is move_sut_action:
                self.move_sut_requested.emit(lat, lon)
            elif chosen is remove_action:
                self.marker_remove_requested.emit(marker.id)
            elif chosen is stop_emitter_pattern_action:
                self.emitter_pattern_stop_requested.emit(marker.id)
            elif chosen is stop_sut_pattern_action:
                self.sut_pattern_stop_requested.emit()
            elif chosen is add_waypoint_action:
                self.waypoint_context_requested.emit(lat, lon)
            elif chosen in emitter_actions:
                self.emitter_context_requested.emit(lat, lon, emitter_actions[chosen])
            elif chosen in pattern_actions:
                kind, fly_with_sut = pattern_actions[chosen]
                self.pattern_context_requested.emit(lat, lon, kind, fly_with_sut)
            elif chosen in waypoint_target_actions:
                self.emitter_waypoint_context_requested.emit(waypoint_target_actions[chosen], lat, lon)
            elif chosen is straight_line_new_emitter_action or chosen is straight_line_fly_sut_action:
                fly_with_sut = chosen is straight_line_fly_sut_action
                self.set_armed_straight_line_run(fly_with_sut)
                self._straight_line_run_first_point = (lat, lon)
                self.armed_kind_consumed.emit()
            elif chosen is route_builder_new_emitter_action or chosen is route_builder_fly_sut_action:
                fly_with_sut = chosen is route_builder_fly_sut_action
                self.set_armed_route_builder(fly_with_sut)
                self._route_builder_points = [(lat, lon)]
                self._invalidate_static()
                self.armed_kind_consumed.emit()
            elif standoff_new_emitter_action is not None and (chosen is standoff_new_emitter_action or chosen is standoff_fly_sut_action):
                self.standoff_orbit_target_requested.emit(marker.id, chosen is standoff_fly_sut_action)

        return menu, handle

    # -- painting -------------------------------------------------------------

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)

        needs_rebuild = (
            self._static_dirty
            or self._static_pixmap is None
            or self._static_pixmap.size() != self.size()
            or self._static_render_zoom != self._zoom
        )
        if needs_rebuild:
            self._rebuild_static_layer()
            painter.drawPixmap(0, 0, self._static_pixmap)
        else:
            # Pure pan since the cache was rendered (zoom unchanged): shift
            # the cached image by the pixel delta instead of re-rendering
            # every marker/tile. Corrected by a full rebuild once dragging
            # stops.
            render_lat, render_lon = self._static_render_center
            render_x, render_y = web_mercator.lonlat_to_world_px(render_lon, render_lat, self._zoom)
            center_x, center_y = self._center_world_px()
            painter.drawPixmap(QPointF(render_x - center_x, render_y - center_y), self._static_pixmap)

        if self._show_coverage:
            self._paint_coverage_wedges(painter)
        if self._show_comm_links and self._comm_links:
            self._paint_comm_links(painter)
        if self._show_ridges and self._ridge_markers:
            self._paint_ridge_markers(painter)
        if self._show_emitter_trails:
            self._paint_emitter_trails(painter)
        if self._show_aircraft_trail:
            self._paint_trail(painter)
            self._paint_aircraft(painter)
        if self._show_replay:
            self._paint_replay_route(painter)
            self._paint_replay_emitters(painter)
            self._paint_replay_position(painter)
        self._paint_target_line(painter)
        self._paint_scenario_route(painter)
        self._paint_planned_routes(painter)
        self._paint_selection(painter)
        self._paint_flash(painter)
        self.terrain_overlay.paint(painter)
        self._paint_scale_bar(painter)
        self._paint_compass(painter)
        if self._show_legend:
            self._paint_legend(painter)

    def _rebuild_static_layer(self) -> None:
        pixmap = QPixmap(self.size())
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        self._paint_background(painter)
        if self._tile_mode_active:
            self._paint_tiles(painter)
        else:
            self._paint_background_image(painter)
        self._paint_graticule(painter)
        if self._show_pattern_previews:
            self._paint_pattern_previews(painter)
            self._paint_route_builder_preview(painter)
        self._paint_markers(painter)
        painter.end()

        self._static_pixmap = pixmap
        self._static_render_center = (self._center_lat, self._center_lon)
        self._static_render_zoom = self._zoom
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
        font = self._font("small")
        painter.setFont(font)

        # iterate a lat/lon grid every 5 degrees, sized to whatever map is
        # loaded - with a custom single-image background, sized to its own
        # bounds as before; in world-tile mode (no fixed bounds), sized to
        # the current viewport instead, so the grid doesn't just vanish
        # once panned away from _NEUTRAL_BOUNDS's fixed India region.
        if self._background_bounds is not None:
            b = self._background_bounds
        else:
            top_lat, left_lon = self._to_latlon(QPointF(0, 0))
            bottom_lat, right_lon = self._to_latlon(QPointF(self.width(), self.height()))
            b = {
                "min_lat": min(top_lat, bottom_lat), "max_lat": max(top_lat, bottom_lat),
                "min_lon": min(left_lon, right_lon), "max_lon": max(left_lon, right_lon),
            }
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

    def _paint_no_map_message(self, painter: QPainter, message: str | None = None) -> None:
        painter.setPen(QPen(QColor(255, 255, 255, 140)))
        font = self._font("large")
        painter.setFont(font)
        painter.drawText(
            self.rect(), Qt.AlignCenter,
            message or "No map loaded.\nUse \"Load Map...\" to add a custom map image.",
        )

    def _paint_tiles(self, painter: QPainter) -> None:
        """Draws whichever basemap layer is active (see set_map_layer)
        from its own on-disk tile cache (fgcore/data/tile_cache*/, fetched
        offline by scripts/fetch_map_tiles.py) covering the current
        viewport. A tile missing at the exact zoom falls back to a
        coarser ancestor tile, cropped and upscaled (see
        _tile_with_source_rect) - this is what every tiled-map viewer
        does while a finer tile is still loading, and here it's what
        keeps areas with shallower coverage (e.g. all of India outside
        Karnataka on the standard/terrain layers, fetched only to zoom 10
        vs. Karnataka's zoom 12) from going blank once zoomed in past
        their own depth. Only truly unfetched areas (nothing at any zoom
        from 0 up) show the "no map" hint message below. If a label tile
        cache is also set (--layer
        labels) AND the satellite layer is active, draws the matching
        place-names/borders tile directly on top of each imagery tile -
        purely cosmetic, so a missing label tile just leaves that one
        tile unlabeled rather than affecting found_any/the "no map"
        message. Standard/Terrain are skipped: Standard's own Esri tiles
        already carry place-name labels baked in, and doubling them up
        would just clutter the map."""
        zoom = int(round(max(0.0, min(19.0, self._zoom))))
        top_left_lat, top_left_lon = self._to_latlon(QPointF(0, 0))
        bottom_right_lat, bottom_right_lon = self._to_latlon(QPointF(self.width(), self.height()))
        tile_x0, tile_y0 = web_mercator.lonlat_to_tile(top_left_lon, top_left_lat, zoom)
        tile_x1, tile_y1 = web_mercator.lonlat_to_tile(bottom_right_lon, bottom_right_lat, zoom)
        x0, x1 = sorted((tile_x0, tile_x1))
        y0, y1 = sorted((tile_y0, tile_y1))

        found_any = False
        for tx in range(x0, x1 + 1):
            for ty in range(y0, y1 + 1):
                hit = self._tile_with_source_rect(zoom, tx, ty)
                if hit is None:
                    continue
                pixmap, source_rect = hit
                found_any = True
                min_lon, min_lat, max_lon, max_lat = web_mercator.tile_bounds(tx, ty, zoom)
                top_left = self._to_pixel(max_lat, min_lon)
                bottom_right = self._to_pixel(min_lat, max_lon)
                target = QRectF(top_left, bottom_right)
                painter.drawPixmap(target, pixmap, source_rect)

                if self._active_layer == "satellite" and self._label_tile_cache_dir is not None:
                    label_pixmap = self._load_label_tile_pixmap(zoom, tx, ty)
                    if label_pixmap is not None:
                        painter.drawPixmap(target, label_pixmap, QRectF(label_pixmap.rect()))

        if not found_any:
            fetch_flag = {"satellite": "imagery", "standard": "standard", "terrain": "terrain"}[self._active_layer]
            self._paint_no_map_message(
                painter,
                f"No cached {self._active_layer} tiles for this area/zoom.\n"
                f"Run scripts\\fetch_map_tiles.py --layer {fetch_flag} to download this region.",
            )

    def _tile_with_source_rect(self, zoom: int, tile_x: int, tile_y: int) -> tuple[QPixmap, QRectF] | None:
        """Finds a pixmap to draw for (zoom, tile_x, tile_y) on the active
        layer, falling back to a coarser zoom level's tile when the exact
        one wasn't fetched - e.g. Karnataka has standard/terrain tiles
        down to zoom 12, but the rest of India on those two layers only
        goes to zoom 10 (see scripts/fetch_map_tiles.py), so without this,
        zooming in past 10 outside Karnataka painted nothing at all
        ("goes blank") instead of the coarser imagery every other map
        viewer (Google Maps, Leaflet, etc.) shows while waiting for finer
        tiles. Walks zoom, zoom-1, zoom-2, ... down to 0 looking for the
        ancestor tile that covers this one, then returns the sub-rect of
        that ancestor's pixmap to crop+upscale into this tile's slot -
        standard XYZ ancestry: the tile 'delta' levels up is
        (tile_x >> delta, tile_y >> delta), and this tile occupies the
        (tile_x % 2**delta, tile_y % 2**delta) cell of its NxN grid of
        descendants. Memoized per (zoom, tile_x, tile_y) in
        _layer_tile_fallback_caches - the ancestor walk is only worth
        doing once per tile per layer, not on every static-layer rebuild.
        """
        cache = self._layer_tile_fallback_caches[self._active_layer]
        key = (zoom, tile_x, tile_y)
        if key in cache:
            return cache[key]
        cache_dir = self._layer_tile_dirs[self._active_layer]
        result: tuple[QPixmap, QRectF] | None = None
        if cache_dir is not None:
            pixmap_cache = self._layer_tile_pixmap_caches[self._active_layer]
            delta = 0
            while zoom - delta >= 0:
                ancestor_zoom = zoom - delta
                ancestor_x = tile_x >> delta
                ancestor_y = tile_y >> delta
                pixmap = self._load_cached_pixmap(pixmap_cache, cache_dir, "jpg", ancestor_zoom, ancestor_x, ancestor_y)
                if pixmap is not None:
                    n = 1 << delta
                    pw, ph = pixmap.width(), pixmap.height()
                    frac_x = tile_x - (ancestor_x << delta)
                    frac_y = tile_y - (ancestor_y << delta)
                    source_rect = QRectF(frac_x * pw / n, frac_y * ph / n, pw / n, ph / n)
                    result = (pixmap, source_rect)
                    break
                delta += 1
        cache[key] = result
        return result

    def _load_label_tile_pixmap(self, zoom: int, tile_x: int, tile_y: int) -> QPixmap | None:
        return self._load_cached_pixmap(
            self._label_tile_pixmap_cache, self._label_tile_cache_dir, "png", zoom, tile_x, tile_y
        )

    @staticmethod
    def _load_cached_pixmap(
        cache: dict[tuple[int, int, int], QPixmap | None],
        cache_dir: str | None,
        ext: str,
        zoom: int,
        tile_x: int,
        tile_y: int,
    ) -> QPixmap | None:
        """Shared by _load_tile_pixmap/_load_label_tile_pixmap - imagery and
        label overlay use the identical {z}/{x}/{y}.ext layout, differing
        only in cache dict/dir/extension."""
        key = (zoom, tile_x, tile_y)
        if key in cache:
            return cache[key]
        path = Path(cache_dir) / str(zoom) / str(tile_x) / f"{tile_y}.{ext}"
        pixmap = QPixmap(str(path)) if path.is_file() else None
        if pixmap is not None and pixmap.isNull():
            pixmap = None
        # Caches misses too (None), not just hits - avoids re-statting the
        # same missing tile from disk every static-layer rebuild. Cleared
        # by set_tile_cache_dir()/set_label_tile_cache_dir(), so a
        # fetch_map_tiles.py run completed while FlightCore is already
        # open needs a cache-dir toggle (or restart) to pick up newly-
        # downloaded tiles - a known, minor gap, not worth extra
        # invalidation complexity for.
        cache[key] = pixmap
        return pixmap

    def _sut_colour(self, default: QColor) -> QColor:
        """The SUT's chosen colour, or default when it has none."""
        graphics = self._sut_graphics
        return QColor(graphics.colour) if graphics is not None and graphics.colour else default

    def _paint_trail(self, painter: QPainter) -> None:
        graphics = self._sut_graphics
        if not effective_show(graphics):
            return
        colour = self._sut_colour(QColor(255, 190, 60))
        self._paint_point_trail(painter, self._trail.display_points(), colour.red(), colour.green(), colour.blue(),
                                self._line_width(graphics))

    def _paint_emitter_trails(self, painter: QPainter) -> None:
        """One independent trail per airborne emitter - same fading-line
        technique as the aircraft's own _paint_trail, just looped over
        every emitter's own _DecimatedTrail. Each trail paints in its own
        emitter's stable assigned color (_emitter_color) so two emitters'
        trails stay distinguishable from each other, not just from the
        aircraft's."""
        for marker_id, trail in self._emitter_trails.items():
            if not self._owner_shown(marker_id):
                continue
            color = self._emitter_color(marker_id)
            self._paint_point_trail(painter, trail.display_points(), color.red(), color.green(), color.blue(),
                                    self._line_width(self._owner_graphics(marker_id)))

    def _paint_point_trail(self, painter: QPainter, points: list[tuple[float, float]], red: int, green: int, blue: int,
                           width: int = 2) -> None:
        """Shared fading-line renderer behind _paint_trail/
        _paint_emitter_trails - points is already the final, decimated
        point list (see _DecimatedTrail), so this only draws: fades from
        faint to full alpha along its length so the direction of travel
        (older = fainter) is visible at a glance."""
        n = len(points)
        if n < 2:
            return
        pen = QPen()
        pen.setWidth(width)
        painter.setBrush(Qt.NoBrush)
        for i in range(1, n):
            alpha = int(60 + 195 * (i / n))
            pen.setColor(QColor(red, green, blue, alpha))
            painter.setPen(pen)
            p1 = self._to_pixel(*points[i - 1])
            p2 = self._to_pixel(*points[i])
            painter.drawLine(p1, p2)

    def _paint_aircraft_icon(
        self, painter: QPainter, pos: QPointF, heading_deg: float, fill_color: QColor, outline_color: QColor, label: str,
        label_font: str | None = None,
    ) -> None:
        """Shared "rotated airplane glyph + halo + upright label" renderer
        behind _paint_aircraft (the live main aircraft) and
        _paint_replay_position (replay's own main-aircraft marker), which
        differ only in color/label - the same "extract a shared
        parameterized painter" pattern _paint_point_trail uses for the
        trail-drawing side of this file. A future tweak to the icon shape/
        halo size/label offset only needs to change here, not in two
        places that could drift out of sync."""
        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(fill_color.red(), fill_color.green(), fill_color.blue(), 40)))
        painter.drawEllipse(pos, 16, 16)

        painter.translate(pos)
        painter.rotate(heading_deg)
        painter.setPen(QPen(outline_color, 1))
        painter.setBrush(QBrush(fill_color))
        painter.drawPolygon(_AIRCRAFT_ICON)
        painter.restore()

        # Drawn after restore() (unrotated, in absolute coordinates) so the
        # label stays upright regardless of heading - same as marker labels.
        font = self._font(label_font)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QPen(fill_color))
        painter.drawText(pos + QPointF(11, -11), label)

    def _paint_aircraft(self, painter: QPainter) -> None:
        """The SUT's icon: hidden, recoloured and relabelled by its 2D
        Graphics (white and "SUT" by default)."""
        graphics = self._sut_graphics
        if not self._has_aircraft or not effective_show(graphics):
            return
        pos = self._to_pixel(*self._aircraft_pos)
        self._paint_aircraft_icon(
            painter, pos, self._aircraft_heading,
            self._sut_colour(QColor(255, 255, 255)), QColor(20, 30, 40),
            label_for(graphics, _MAIN_AIRCRAFT_LABEL, None), graphics.label_font if graphics is not None else None,
        )

    def _paint_replay_route(self, painter: QPainter) -> None:
        """The whole loaded session's path, drawn once at a uniform
        (non-fading) alpha - unlike _paint_point_trail's fade-by-age, a
        replay route isn't "growing live", it's a fixed, already-complete
        recording, so there's no "older" end to fade. Decimation happens
        once in set_replay_route, not here - see that method's own
        docstring. Every segment shares one pen (no per-segment color
        fade, unlike the live trail), so this projects straight to a
        QPolygonF and draws it in one drawPolyline call instead of a
        drawLine-per-segment loop - half the _to_pixel calls, and no
        per-frame Python loop for something a single Qt call already
        does."""
        if len(self._replay_route_points) < 2:
            return
        pen = QPen(QColor(_REPLAY_COLOR.red(), _REPLAY_COLOR.green(), _REPLAY_COLOR.blue(), 150))
        pen.setWidth(2)
        pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        polyline = QPolygonF([self._to_pixel(*p) for p in self._replay_route_points])
        painter.drawPolyline(polyline)

    def _paint_replay_position(self, painter: QPainter) -> None:
        if self._replay_pos is None:
            return
        pos = self._to_pixel(*self._replay_pos)
        self._paint_aircraft_icon(
            painter, pos, self._replay_heading,
            _REPLAY_COLOR, QColor(20, 10, 30), _REPLAY_LABEL,
        )

    def _paint_replay_emitters(self, painter: QPainter) -> None:
        """The non-SUT emitters that were present during the recorded
        session, not just the main aircraft's own path - reuses the exact
        glyph/color each MarkerKind already gets on the live map
        (_draw_marker_glyph / _MARKER_COLORS, both also used by
        _paint_markers) so a replayed static/airborne/marine/ship emitter
        looks identical to a live one of that kind, rather than inventing
        a separate replay-only style.

        Skips anything outside cull_rect, same as _paint_markers does for
        live markers, so a panned/zoomed-off-screen replayed emitter isn't
        painted needlessly."""
        if not self._replay_emitters:
            return
        font = self._font("medium")
        painter.setFont(font)
        cull_rect = self.rect().adjusted(
            -_CULL_MARGIN_PX, -_CULL_MARGIN_PX, _CULL_MARGIN_PX, _CULL_MARGIN_PX
        )
        for lat, lon, _heading_deg, kind_value, name in self._replay_emitters.values():
            try:
                kind = MarkerKind(kind_value)
            except ValueError:
                # A logged kind string that no longer matches any current
                # MarkerKind member (an old/foreign flightgear_logs.sqlite3,
                # or a MarkerKind renamed since that row was written) -
                # skip just this one marker rather than raising out of
                # paintEvent, which would otherwise repeat on every repaint
                # (10Hz+ while a replay with that session is loaded).
                continue
            pos = self._to_pixel(lat, lon)
            if not cull_rect.contains(pos.toPoint()):
                continue
            color = _MARKER_COLORS[kind]
            painter.setPen(QPen(QColor(10, 10, 10, 180), 1))
            painter.setBrush(QBrush(color))
            self._draw_marker_glyph(painter, kind, pos)
            painter.setPen(QPen(QColor(230, 230, 230)))
            painter.drawText(pos + QPointF(9, 4), name)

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
        font = self._font("medium")
        font.setBold(True)
        painter.setFont(font)
        mid = QPointF((start.x() + end.x()) / 2, (start.y() + end.y()) / 2)
        painter.drawText(mid + QPointF(6, -6), self._target_label)

    def _paint_pattern_previews(self, painter: QPainter) -> None:
        """Draws each active pattern's TRUE shape (a dense polyline from
        fgcore.mapping.emitters.sample_flight_path, not the sparse
        waypoint markers a pattern also places), so its actual size and
        shape are visible before/while it's actually flown. Part of the
        static layer (only changes when a pattern starts/stops, not every
        frame) - painted under everything else drawn after it in
        _rebuild_static_layer (graticule already done, markers still to
        come) so a marker glyph is never hidden underneath a preview line."""
        sut_graphics = self._sut_graphics
        if self._sut_pattern_preview and effective_show(sut_graphics):
            self._paint_pattern_outline(painter, self._sut_pattern_preview, self._sut_colour(QColor(255, 210, 90)),
                                        self._line_width(sut_graphics))
        if self._sut_pattern_start is not None:
            self._paint_sut_pattern_start(painter)
        # Each emitter's planned-pattern preview paints in a color tied to
        # that emitter's own stable assigned identity
        # (_pattern_preview_color) rather than one shared color for every
        # emitter's preview, so "which dashed line belongs to which
        # emitter" is answerable at a glance with several patterns running
        # at once. See _pattern_preview_color's own docstring for why it's
        # lightened relative to the emitter's own solid trail/marker color
        # (_emitter_color) instead of reusing it exactly.
        for marker_id, points in self._emitter_pattern_previews.items():
            if self._owner_shown(marker_id):
                self._paint_pattern_outline(painter, points, self._pattern_preview_color(marker_id),
                                            self._line_width(self._owner_graphics(marker_id)))

    def _paint_route_builder_preview(self, painter: QPainter) -> None:
        """Dashed polyline + small numbered dots for the multi-point
        route currently being built (self._route_builder_points) - the
        live feedback this feature depends on, since the user clicks
        several points before confirming anything. A no-op only with 0
        points; with exactly 1 point it still draws that single
        numbered dot (no line yet, since there's nothing to connect
        to), showing the user where their first click landed."""
        if len(self._route_builder_points) < 1:
            return
        pen = QPen(QColor(255, 210, 90), 2, Qt.DashLine)
        painter.setPen(pen)
        points_px = [self._to_pixel(lat, lon) for lat, lon in self._route_builder_points]
        for a, b in zip(points_px, points_px[1:]):
            painter.drawLine(a, b)
        painter.setBrush(QBrush(QColor(255, 210, 90)))
        for i, pos in enumerate(points_px, start=1):
            painter.drawEllipse(pos, 4, 4)
            painter.drawText(pos + QPointF(6, -6), str(i))

    def _paint_scenario_route(self, painter: QPainter) -> None:
        """The scenario route: a dashed cyan line from the start point (a
        small square) through each numbered waypoint (a dot with its
        label, e.g. "2 - 4500 ft"). Hidden while there are no waypoints."""
        graphics = self._sut_graphics
        if self._scenario_route_start is None or not self._scenario_route or not effective_show(graphics):
            return
        color = self._sut_colour(QColor(70, 200, 255))
        width = self._line_width(graphics)
        points_px = [self._to_pixel(*self._scenario_route_start)] + [
            self._to_pixel(lat, lon) for lat, lon, _label in self._scenario_route
        ]
        painter.setPen(QPen(color, width, Qt.DashLine))
        painter.setBrush(Qt.NoBrush)
        for a, b in zip(points_px, points_px[1:]):
            painter.drawLine(a, b)
        painter.setPen(QPen(color, 2))
        painter.setBrush(QBrush(color))
        start = points_px[0]
        painter.drawRect(QRectF(start.x() - 5, start.y() - 5, 10, 10))
        font = self._font("medium")
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(start + QPointF(8, -8), "Start")
        for (_lat, _lon, label), pos in zip(self._scenario_route, points_px[1:]):
            painter.drawEllipse(pos, 5, 5)
            painter.drawText(pos + QPointF(8, -8), label)

    def _paint_planned_routes(self, painter: QPainter) -> None:
        """Each planned route: its flown path as a dashed line (amber, or
        the emitter's chosen colour and line width), the emitter's name at
        the path start, and numbered waypoint dots. A hidden emitter's
        route is not drawn."""
        font = self._font("medium")
        font.setBold(True)
        painter.setFont(font)
        for marker_id, name, path, dots in self._planned_routes:
            graphics = self._owner_graphics(marker_id)
            if len(path) < 2 or not effective_show(graphics):
                continue
            color = QColor(graphics.colour) if graphics is not None and graphics.colour else QColor(255, 170, 40)
            pixels = [self._to_pixel(lat, lon) for lat, lon in path]
            painter.setPen(QPen(color, self._line_width(graphics), Qt.DashLine))
            painter.setBrush(Qt.NoBrush)
            for a, b in zip(pixels, pixels[1:]):
                painter.drawLine(a, b)
            painter.setPen(QPen(color, 2))
            painter.drawText(pixels[0] + QPointF(8, 14), f"{name} route")
            painter.setBrush(QBrush(color))
            for lat, lon, label in dots:
                pos = self._to_pixel(lat, lon)
                painter.drawEllipse(pos, 4, 4)
                painter.drawText(pos + QPointF(7, -7), label)

    def _paint_sut_pattern_start(self, painter: QPainter) -> None:
        """A small flag glyph at the SUT pattern's own fixed start
        point - distinct from the amber pattern-outline color above and
        from every existing marker color (see _MARKER_COLORS and
        EmitterIdentityRegistry's own palette), so "where did this loop
        begin" reads clearly at a glance even while the aircraft itself
        is elsewhere on the loop."""
        start_color = QColor(255, 20, 147)
        center = self._to_pixel(*self._sut_pattern_start)
        pole_top = QPointF(center.x(), center.y() - 16)
        painter.setPen(QPen(start_color, 2))
        painter.drawLine(center, pole_top)
        flag = QPolygonF([
            pole_top,
            QPointF(pole_top.x() + 12, pole_top.y() + 4),
            QPointF(pole_top.x(), pole_top.y() + 8),
        ])
        painter.setBrush(QBrush(start_color))
        painter.drawPolygon(flag)

    def _paint_pattern_outline(self, painter: QPainter, points: list[tuple[float, float]], color: QColor,
                               width: int = 2) -> None:
        if len(points) < 2:
            return
        path = QPainterPath()
        first = self._to_pixel(*points[0])
        path.moveTo(first)
        for lat, lon in points[1:]:
            path.lineTo(self._to_pixel(lat, lon))
        pen = QPen(color, width, Qt.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

    def _paint_markers(self, painter: QPainter) -> None:
        font = self._font("medium")
        painter.setFont(font)

        cull_rect = self.rect().adjusted(
            -_CULL_MARGIN_PX, -_CULL_MARGIN_PX, _CULL_MARGIN_PX, _CULL_MARGIN_PX
        )
        # Reference markers first, user markers last - so a user-placed
        # marker sitting at the same spot as a reference one (e.g. an
        # emitter placed at a major airport) always paints on top instead
        # of being visually hidden underneath it.
        for marker in chain(self._reference_markers, self._markers):
            # "Points on Map" (self._show_markers) only ever hides
            # non-emitter markers - a waypoint/destination/airport is
            # purely a map annotation with no life of its own, but an
            # emitter has live FlightGear state, a trail, pattern
            # previews - hiding it here would make it look removed
            # (see set_show_markers' own docstring) while everything
            # about it kept running underneath, invisible and easy to
            # lose track of. Always drawn regardless of this toggle.
            if not marker.kind.is_emitter and not self._show_markers:
                continue
            # The object's 2D Graphics (None = today's look); a hidden
            # emitter draws nothing at all here.
            graphics = marker.graphics if marker.kind.is_emitter else None
            if not effective_show(graphics):
                continue
            pos = self._to_pixel(marker.lat, marker.lon)
            if not cull_rect.contains(pos.toPoint()):
                continue
            # Any emitter (any kind) with an assigned identity paints in
            # its own stable per-kind color, matching an airborne one's
            # own trail/pattern preview - a waypoint/destination/airport
            # (no identity ever assigned for those) uses the one shared
            # color per kind instead.
            identity = self._identity_registry.get(marker.id) if self._identity_registry is not None else None
            color = QColor(*identity.color_rgb) if identity is not None else _MARKER_COLORS[marker.kind]
            if graphics is not None and graphics.colour:
                color = QColor(graphics.colour)
            if graphics is not None and graphics.contours_km:
                self._paint_contours(painter, pos, color, graphics)

            if marker.kind.is_emitter and marker.range_km:
                # Approximation: uses the view's center latitude for local
                # scale rather than each marker's own latitude (Web
                # Mercator's scale varies by latitude) - same class of
                # approximation the previous plate-carrée projection also
                # made (one global scale for the whole visible map), kept
                # for simplicity since a marker far in latitude from the
                # view center is an edge case, not the common one.
                radius_px = (marker.range_km * 1000.0) / web_mercator.meters_per_pixel(self._center_lat, self._zoom)
                pen = QPen(color, 1, Qt.DashLine)
                painter.setPen(pen)
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(pos, radius_px, radius_px)

            painter.setPen(QPen(QColor(10, 10, 10, 180), 1))
            painter.setBrush(QBrush(color))
            # The glyph is drawn round the origin, scaled by the chosen size.
            scale = SYMBOL_SIZES[graphics.symbol_size] if graphics is not None and graphics.symbol_size else 1.0
            painter.save()
            painter.translate(pos)
            painter.scale(scale, scale)
            if graphics is not None and graphics.symbol:
                _draw_symbol(painter, graphics.symbol)
            else:
                self._draw_marker_glyph(painter, marker.kind, QPointF(0.0, 0.0))
            painter.restore()

            if marker.kind is MarkerKind.AIRPORT and self._zoom < _AIRPORT_LABEL_MIN_ZOOM:
                continue
            painter.setPen(QPen(QColor(230, 230, 230)))
            # Emitters: "<short id> <name>" (e.g. "A1 Bandit") by default,
            # so identity doesn't rely on color alone, or what the 2D
            # Graphics label setting says; a waypoint/destination/airport
            # shows its name.
            label = label_for(graphics, marker.name, identity.label if identity is not None else None) \
                if marker.kind.is_emitter else marker.name
            if label:
                painter.setFont(self._font(graphics.label_font if graphics is not None else None))
                painter.drawText(pos + QPointF(9 * scale, 4), label)

    def _paint_contours(self, painter: QPainter, pos: QPointF, color: QColor, graphics: ObjectGraphics) -> None:
        """The object's range contours: a ring per distance (dashed unless
        the style is solid), with "25 km" written above the ring and short
        ticks across it at north, east, south and west, unless those are
        switched off. Uses the view-centre scale, like the range ring."""
        meters_per_px = web_mercator.meters_per_pixel(self._center_lat, self._zoom)
        style = Qt.SolidLine if graphics.contour_style == "solid" else Qt.DashLine
        painter.setBrush(Qt.NoBrush)
        for km in graphics.contours_km:
            radius = km * 1000.0 / meters_per_px
            painter.setPen(QPen(color, 1, style))
            painter.drawEllipse(pos, radius, radius)
            if graphics.contour_ticks is not False:
                painter.setPen(QPen(color, 1))
                for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
                    painter.drawLine(QPointF(pos.x() + dx * (radius - 4), pos.y() + dy * (radius - 4)),
                                     QPointF(pos.x() + dx * (radius + 4), pos.y() + dy * (radius + 4)))
            if graphics.contour_labels is not False:
                painter.setPen(QPen(color))
                painter.setFont(self._font(smaller(graphics.label_font)))
                painter.drawText(QPointF(pos.x() + 3, pos.y() - radius - 3), fmt_round(km, 'distance', 'km'))

    def _on_units_changed(self, _units=None) -> None:
        self.update()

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
        """Draws the scale bar in the bottom-left corner: a length picked by scale_bar_length for the
        current zoom and centre latitude (Web Mercator's scale varies with latitude, so
        meters_per_pixel is evaluated at the view's own centre), with its label above it."""
        meters_per_px = web_mercator.meters_per_pixel(self._center_lat, self._zoom)
        bar_m, label = scale_bar_length(meters_per_px)
        bar_px = bar_m / meters_per_px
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
        painter.drawText(QPointF(x0, y - 8), label)

    def _paint_compass(self, painter: QPainter) -> None:
        # Fixed screen-space overlay, top-left corner (opposite the scale
        # bar's bottom-left and the legend's top-right, so nothing
        # overlaps). The map is always north-up - only aircraft/emitter
        # glyphs themselves rotate to show heading (see
        # _paint_aircraft_icon) - so this never needs to track anything
        # live, unlike a track-up map's compass would.
        margin = 16
        size = 28
        origin = QPointF(margin + size, margin + size)

        pen = QPen(QColor(220, 220, 220))
        pen.setWidth(2)
        painter.setPen(pen)

        north = QPointF(origin.x(), origin.y() - size)
        painter.drawLine(origin, north)
        painter.drawLine(QPointF(north.x() - 4, north.y() + 6), north)
        painter.drawLine(QPointF(north.x() + 4, north.y() + 6), north)
        painter.drawText(QPointF(north.x() - 4, north.y() - 6), "N")

        east = QPointF(origin.x() + size, origin.y())
        painter.drawLine(origin, east)
        painter.drawLine(QPointF(east.x() - 6, east.y() - 4), east)
        painter.drawLine(QPointF(east.x() - 6, east.y() + 4), east)
        painter.drawText(QPointF(east.x() + 4, east.y() + 4), "E")

    # Fixed display order for the per-kind legend sections below -
    # matches the Add Emitter dialog's own kind order.
    _LEGEND_EMITTER_KINDS = (
        MarkerKind.EMITTER_AIRBORNE, MarkerKind.EMITTER_STATIC,
        MarkerKind.EMITTER_MARINE, MarkerKind.EMITTER_SHIP,
    )

    def _paint_legend(self, painter: QPainter) -> None:
        """Dynamic map legend listing every emitter's identity (grouped
        into one section per kind), the main aircraft, and the path
        styles - fixed screen-space overlay, top-right, drawn last so
        it's never hidden underneath the map/markers. Skipped entirely
        (no emitters, no aircraft, nothing to explain) rather than
        showing an empty box - see this method's own early-return below."""
        emitters_by_kind = {
            kind: [m for m in self._markers if m.kind is kind] for kind in self._LEGEND_EMITTER_KINDS
        }
        if not any(emitters_by_kind.values()) and not self._has_aircraft:
            return

        font = self._font("medium")
        header_font = QFont(font)
        header_font.setBold(True)

        rows: list[tuple[str, QColor, bool]] = []  # (text, color, is_header)
        for kind, markers in emitters_by_kind.items():
            if not markers:
                continue
            rows.append((kind.plural_name.upper(), QColor(200, 210, 225), True))
            for marker in markers:
                identity = self._identity_registry.get(marker.id) if self._identity_registry is not None else None
                color = QColor(*identity.color_rgb) if identity is not None else _MARKER_COLORS[kind]
                label = identity.label if identity is not None else "?"
                rows.append((f"{label} — {marker.name}", color, False))
        if self._has_aircraft:
            rows.append(("SUT", QColor(200, 210, 225), True))
            rows.append(("SUT — Main Aircraft", QColor(255, 255, 255), False))
        rows.append(("PATHS", QColor(200, 210, 225), True))
        rows.append(("Planned Pattern (dashed)", QColor(180, 190, 205), False))
        rows.append(("Actual Trail (solid)", QColor(180, 190, 205), False))

        line_h = 15
        padding = 10
        swatch_w = 10
        # Each row's width must be measured with the same font it's
        # actually drawn in (header_font for a header row, font otherwise):
        # bold glyphs render wider than regular ones of the same string, so
        # measuring a header label ("AIRBORNE EMITTERS", "PATHS") with the
        # plain font would size the box too narrow for its own bold text
        # whenever a header is the widest row - the common case with few/
        # short emitter names - causing it to overflow the right edge of
        # its dark background.
        painter.setFont(header_font)
        header_metrics = painter.fontMetrics()
        painter.setFont(font)
        plain_metrics = painter.fontMetrics()
        text_width = max(
            (header_metrics if is_header else plain_metrics).horizontalAdvance(text)
            for text, _color, is_header in rows
        )
        width = padding * 2 + swatch_w + 6 + text_width
        height = padding * 2 + line_h * len(rows)
        x0 = self.width() - width - 12
        y0 = 12

        painter.save()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(10, 16, 24, 210)))
        painter.drawRoundedRect(QRectF(x0, y0, width, height), 6, 6)

        y = y0 + padding + 10
        for text, color, is_header in rows:
            painter.setFont(header_font if is_header else font)
            if is_header:
                painter.setPen(QPen(color))
                painter.drawText(QPointF(x0 + padding, y), text)
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(color))
                painter.drawEllipse(QPointF(x0 + padding + swatch_w / 2, y - 4), swatch_w / 2, swatch_w / 2)
                painter.setPen(QPen(QColor(225, 230, 238)))
                painter.drawText(QPointF(x0 + padding + swatch_w + 6, y), text)
            y += line_h
        painter.restore()


def _draw_symbol(painter: QPainter, symbol: str) -> None:
    """One of object_graphics.SYMBOLS, about 14 px across, centred on the
    painter's origin, in the painter's current pen and brush."""
    if symbol == "circle":
        painter.drawEllipse(QPointF(0.0, 0.0), 7, 7)
    elif symbol == "square":
        painter.drawRect(QRectF(-6, -6, 12, 12))
    elif symbol == "diamond":
        painter.drawPolygon(QPolygonF([QPointF(0, -8), QPointF(8, 0), QPointF(0, 8), QPointF(-8, 0)]))
    elif symbol == "triangle":
        painter.drawPolygon(QPolygonF([QPointF(0, -8), QPointF(7, 6), QPointF(-7, 6)]))
    elif symbol == "star":
        painter.drawPolygon(_star_polygon(0.0, 0.0, 9, 3.6))
    elif symbol == "cross":
        painter.drawPolygon(QPolygonF([
            QPointF(-2.5, -8), QPointF(2.5, -8), QPointF(2.5, -2.5), QPointF(8, -2.5), QPointF(8, 2.5),
            QPointF(2.5, 2.5), QPointF(2.5, 8), QPointF(-2.5, 8), QPointF(-2.5, 2.5), QPointF(-8, 2.5),
            QPointF(-8, -2.5), QPointF(-2.5, -2.5),
        ]))


def _star_polygon(cx: float, cy: float, outer_r: float, inner_r: float, points: int = 5) -> QPolygonF:
    pts = []
    for i in range(points * 2):
        r = outer_r if i % 2 == 0 else inner_r
        angle = math.pi / 2 - i * math.pi / points
        pts.append(QPointF(cx + r * math.cos(angle), cy - r * math.sin(angle)))
    return QPolygonF(pts)
