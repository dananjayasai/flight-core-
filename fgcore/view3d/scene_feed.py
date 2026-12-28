"""The scene and state messages FlightCore sends the viewer (spec
section 5, field names in the E1 plan's Task 2), built from plain
snapshots of FlightCore's data. MainWindow gathers the snapshots
(SceneInputs every 0.5 s, StateInputs every 100 ms; plan rulings 2 and 3)
and these pure functions turn them into dicts, so all of it is checked
without Qt (tests/check_view3d_feed.py).

Also here: access_entries (this tick's detection results as access lines)
and validate_edit, which checks an edit from the viewer before
MainWindow applies it through the Properties code path. Nothing the
viewer sends is trusted."""

import json
import logging
import math
from dataclasses import dataclass, field

from fgcore.attachments.model import Attachment
from fgcore.fonts import scene_fonts
from fgcore.los.attachment_detection import REASON_KIND, AttachmentReadout
from fgcore.mapping.models import MapMarker, MarkerKind
from fgcore.view3d.edit_ops import enu_offset
from fgcore.mapping.object_graphics import ObjectGraphics, effective_show, label_3d_for

logger = logging.getLogger(__name__)

_FT_TO_M = 0.3048

# FlightCore's emitter kinds as the viewer names them.
KIND_NAMES = {
    MarkerKind.EMITTER_STATIC: "facility",
    MarkerKind.EMITTER_AIRBORNE: "aircraft",
    MarkerKind.EMITTER_MARINE: "marine",
    MarkerKind.EMITTER_SHIP: "ship",
}
# Ground and sea objects can be dragged and turned in 3D; the SUT and
# aircraft follow FlightGear and their patterns (spec section 7).
EDITABLE_KINDS = frozenset({"facility", "marine", "ship"})
# The toolbar's toggles before the user changes any.
DEFAULT_LAYERS = {"beams": True, "access": True, "rings": "off", "trails": True, "routes": True, "labels": True,
                  "edit": False, "fence": False, "viewshed": False, "cut_beams": True, "access_reasons": True,
                  "contours": True}
# The ring choices of the "rings" layer.
RING_MODES = ("off", "ring", "dome")


def view3d_layers_errors(layers) -> dict[str, str]:
    """Problems in a scenario's view3d_layers (3D Graphics > Global
    Attributes, group D2): None, or a dict of DEFAULT_LAYERS keys other
    than "edit" (edit mode is never saved with a scenario), each on/off,
    with "rings" one of RING_MODES."""
    if layers is None:
        return {}
    if not isinstance(layers, dict):
        return {"view3d_layers": "Must be a table of switches."}
    errors = {}
    for key, value in layers.items():
        if key not in DEFAULT_LAYERS or key == "edit":
            errors[f"view3d_layers.{key}"] = "Unknown switch."
        elif key == "rings":
            if value not in RING_MODES:
                errors["view3d_layers.rings"] = "Must be off, ring or dome."
        elif not isinstance(value, bool):
            errors[f"view3d_layers.{key}"] = "Must be on or off."
    return errors
# The SUT route is drawn at the SUT's altitude rounded to this (plan ruling 6).
SUT_ROUTE_ALT_STEP_FT = 500.0


class EditRejected(ValueError):
    """An edit from the viewer that FlightCore won't apply (the message
    says why; it is logged)."""


@dataclass
class SutState:
    """The SUT's last telemetry: degrees and metres above MSL."""
    lat: float
    lon: float
    alt_m: float
    heading_deg: float
    pitch_deg: float
    roll_deg: float


@dataclass
class SceneInputs:
    """Everything a scene message is built from.
    markers: the emitter markers (MainWindow._emitter_markers);
    models: marker id -> resolved model dict or None;
    routes: (owner id, [(lat, lon, alt_m), ...]) per drawn route;
    layers: the toolbar toggles (DEFAULT_LAYERS' keys);
    body_masks: marker id (or "sut") -> [{"attachment_id", "bits"}], the
    encoded body masks of that platform's attachments;
    sut_graphics: the SUT's graphics settings (markers carry their own);
    short_ids: marker id -> its short id ("A1"), for label modes that use it;
    fonts: the scenario's fonts (ScenarioInfo.fonts, None = the defaults);
    route_handles: (owner id, [(lat, lon, alt_m), ...]) per route whose points
    can be dragged in the 3D View (validate_route_point's numbering);
    units: {"air", "ground"}, the altitude units ("ft" or "m") the viewer
    shows while a height is dragged (flight altitudes, antenna heights)."""
    markers: list[MapMarker]
    models: dict[int, dict | None]
    sut_name: str
    sut_model: dict | None
    routes: list[tuple[str, list[tuple[float, float, float]]]]
    basemap: str | None
    labels_dir: str | None
    layers: dict
    trail_seconds: float
    default_mast_height_m: float
    body_masks: dict = field(default_factory=dict)
    sut_graphics: ObjectGraphics | None = None
    short_ids: dict = field(default_factory=dict)
    fonts: dict | None = None
    route_handles: list = field(default_factory=list)
    units: dict = field(default_factory=lambda: {"air": "ft", "ground": "m"})


def graphics_fields(graphics: ObjectGraphics | None, name: str, short_id: str | None) -> dict:
    """The optional per-object scene fields from its graphics (group B spec,
    section 7). Only what differs from today's look is sent: "colour" when
    one is chosen, "visible": False when hidden in 3D, "label" when the 3D
    label isn't just the name ("" = no label), and the contours (in metres)
    with their label/tick switches. No graphics gives {}."""
    if graphics is None:
        return {}
    out = {}
    if graphics.colour:
        out["colour"] = graphics.colour
    if not effective_show(graphics, in_3d=True):
        out["visible"] = False
    label = label_3d_for(graphics, name, short_id)
    if label != name:
        out["label"] = label
    if graphics.label_font:
        out["label_font"] = graphics.label_font
    if graphics.contours_km:
        out["contours_m"] = [km * 1000.0 for km in graphics.contours_km]
        out["contour_labels"] = graphics.contour_labels is not False
        out["contour_ticks"] = graphics.contour_ticks is not False
    return out


@dataclass
class StateInputs:
    """Everything a state message is built from.
    airborne: marker id -> MainWindow._airborne_emitter_state entry (lat,
    lon, altitude_ft, heading_deg, pitch_deg, bank_deg);
    beams: beam_shapes() results; access: access_entries() results."""
    t: float
    sut: SutState | None
    airborne: dict[int, dict]
    beams: list[dict]
    access: list[dict]


def route_points(latlons: list[tuple[float, float]], alt_m: float) -> list[tuple[float, float, float]]:
    """A 2D route (the map's pattern preview points) at one altitude."""
    return [(lat, lon, alt_m) for lat, lon in latlons]


def sut_route_alt_m(altitude_ft: float) -> float:
    """The SUT's altitude rounded to the nearest 500 ft, in metres."""
    return round(altitude_ft / SUT_ROUTE_ALT_STEP_FT) * SUT_ROUTE_ALT_STEP_FT * _FT_TO_M


def _finite_numbers(entry: dict, keys: tuple[str, ...]) -> bool:
    """True when every entry[key] is a real finite number (None, bools and
    NaN/infinity fail). The viewer rejects a whole state message over one
    bad value, so build_state uses this to drop just the offending entry."""
    isfinite = math.isfinite
    for key in keys:
        value = entry.get(key)
        # Fast path: an exact float (what nearly every value is) needs only
        # the finiteness test. Anything else (int, None, bool, subclass) takes
        # the full type check below.
        if value.__class__ is float:
            if not isfinite(value):
                return False
        elif isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
            return False
    return True


_POSE_KEYS = ("lat", "lon", "alt_m", "heading_deg", "pitch_deg", "roll_deg")
_BEAM_KEYS = ("az_deg", "half_az_deg", "el_deg", "half_el_deg", "range_m")


def _valid_pose(pose: dict) -> bool:
    """A moving pose with finite numbers and a lat/lon on the Earth."""
    return _finite_numbers(pose, _POSE_KEYS) and -90.0 <= pose["lat"] <= 90.0 and -180.0 <= pose["lon"] <= 180.0


def _valid_beam(beam: dict) -> bool:
    """A beam whose angles and range are finite numbers."""
    return _finite_numbers(beam, _BEAM_KEYS)


def _valid_access(entry: dict) -> bool:
    """An access entry whose pd is None or a finite number and whose ridge
    (when present) has finite lat, lon and alt_m."""
    ridge = entry.get("ridge")
    return ((entry.get("pd") is None or _finite_numbers(entry, ("pd",)))
            and (ridge is None or _finite_numbers(ridge, ("lat", "lon", "alt_m"))))


def _object(marker: MapMarker, model: dict | None, default_mast_height_m: float,
            body_masks: dict | None = None) -> dict:
    """One emitter as a scene object. Aircraft get no position (it comes
    in state messages); ground and sea objects their marker position and
    mast height (the default when the marker has none). body_masks lists the
    encoded body masks of its attachments."""
    kind = KIND_NAMES[marker.kind]
    moving = kind == "aircraft"
    mast = marker.mast_height_agl_m if marker.mast_height_agl_m is not None else default_mast_height_m
    return {
        "id": str(marker.id), "kind": kind, "name": marker.name,
        "lat": None if moving else marker.lat, "lon": None if moving else marker.lon, "alt_m": None,
        "mast_height_m": 0.0 if moving else float(mast),
        "facing_deg": float(marker.facing_deg) if marker.facing_deg is not None else 0.0,
        "range_m": marker.range_km * 1000.0 if marker.range_km else None,
        "model": model, "editable": kind in EDITABLE_KINDS,
        "body_masks": list((body_masks or {}).get(marker.id, [])),
    }


def build_scene(inputs: SceneInputs) -> dict:
    """The scene message: the SUT first, then every emitter marker with an
    id, the routes with at least two points, the imagery folders, the
    layer toggles, the trail length and the label fonts (font files and
    pixel sizes) and outline."""
    objects = [{"id": "sut", "kind": "sut", "name": inputs.sut_name, "lat": None, "lon": None, "alt_m": None,
                "mast_height_m": 0.0, "facing_deg": 0.0, "range_m": None, "model": inputs.sut_model,
                "editable": False, "body_masks": list(inputs.body_masks.get("sut", [])),
                **graphics_fields(inputs.sut_graphics, inputs.sut_name, "SUT")}]
    graphics_by_owner = {"sut": inputs.sut_graphics}
    for marker in inputs.markers:
        if marker.id is not None and marker.kind in KIND_NAMES:
            objects.append({**_object(marker, inputs.models.get(marker.id), inputs.default_mast_height_m,
                                      inputs.body_masks),
                            **graphics_fields(marker.graphics, marker.name, inputs.short_ids.get(marker.id))})
            graphics_by_owner[str(marker.id)] = marker.graphics
    if inputs.layers.get("contours") is False:
        # Global Attributes > Contours off: no object sends its contour rings.
        for obj in objects:
            for key in ("contours_m", "contour_labels", "contour_ticks"):
                obj.pop(key, None)
    routes = []
    for owner, points in inputs.routes:
        graphics = graphics_by_owner.get(owner)
        # A hidden owner's route, or one with "Route line in 3D" off, isn't sent.
        if len(points) < 2 or not effective_show(graphics, in_3d=True) or (
                graphics is not None and graphics.route_3d is False):
            continue
        route = {"owner_id": owner, "points": [{"lat": lat, "lon": lon, "alt_m": alt} for lat, lon, alt in points]}
        if graphics is not None and graphics.colour:
            route["colour"] = graphics.colour
        if graphics is not None and graphics.line_width:
            route["width"] = graphics.line_width
        routes.append(route)
    # Draggable route points (Edit mode): none for an owner hidden in 3D.
    handles = [{"owner": owner, "points": [{"lat": lat, "lon": lon, "alt_m": alt} for lat, lon, alt in points]}
               for owner, points in inputs.route_handles
               if points and effective_show(graphics_by_owner.get(owner), in_3d=True)]
    return {"type": "scene", "objects": objects, "routes": routes, "route_handles": handles,
            "units": dict(inputs.units), "basemap": inputs.basemap,
            "labels_dir": inputs.labels_dir, "layers": dict(inputs.layers),
            "trail_seconds": float(inputs.trail_seconds), **scene_fonts(inputs.fonts)}


def build_state(inputs: StateInputs) -> dict:
    """The state message: the SUT's and each aircraft's pose (altitudes
    converted to metres, an aircraft's roll from its bank_deg), the beams
    and the access entries."""
    moving = []
    if inputs.sut is not None:
        s = inputs.sut
        moving.append({"id": "sut", "lat": s.lat, "lon": s.lon, "alt_m": s.alt_m, "heading_deg": s.heading_deg,
                       "pitch_deg": s.pitch_deg, "roll_deg": s.roll_deg})
    for marker_id, st in inputs.airborne.items():
        moving.append({"id": str(marker_id), "lat": st["lat"], "lon": st["lon"],
                       "alt_m": st["altitude_ft"] * _FT_TO_M, "heading_deg": st["heading_deg"],
                       "pitch_deg": st.get("pitch_deg", 0.0), "roll_deg": st.get("bank_deg", 0.0)})
    # Entries the viewer would reject (NaN, infinity, off-Earth positions)
    # are dropped one by one so the rest of the frame still goes out.
    return {"type": "state", "t": inputs.t, "moving": [p for p in moving if _valid_pose(p)],
            "beams": [b for b in inputs.beams if _valid_beam(b)],
            "access": [a for a in inputs.access if _valid_access(a)]}


def access_entries(readouts: dict[int, AttachmentReadout],
                   attachments_by_owner: dict[int | None, list[Attachment]]) -> list[dict]:
    """One access line per platform attachment with a detection result
    this tick: from its owner to the SUT, green when it detects, with its
    Pd. The SUT's own attachments draw none (their targets are platforms;
    the 2D map shows those)."""
    entries = []
    for owner_id, attachments in attachments_by_owner.items():
        if owner_id is None:
            continue
        for attachment in attachments:
            readout = readouts.get(attachment.id)
            if readout is None:
                continue
            entries.append({"emitter_id": str(owner_id), "attachment_id": attachment.id, "target_id": "sut",
                            "detected": bool(readout.detected), "pd": readout.pd,
                            "reason": REASON_KIND.get(readout.reason, "other"),
                            "ridge": ({"lat": b[0], "lon": b[1], "alt_m": b[2]}
                                      if (b := readout.blocked_at) else None)})
    return entries


_VIEWSHED_MODES = ("sut", "msl", "agl")


def build_masks(entries: list[dict]) -> dict:
    """The masks message (E3 spec 7.1): one entry per ground emitter whose horizon table is ready,
    {"id", "file" (absolute .fcmask path, forward slashes), "viewshed": {"on", "mode", "height_m",
    "range_m"}}. An entry with an unknown mode or a non-finite number is dropped (logged), as state
    entries are, so one bad emitter never stops the message."""
    good = []
    for entry in entries:
        vs = entry.get("viewshed") or {}
        if (vs.get("mode") in _VIEWSHED_MODES and isinstance(vs.get("on"), bool)
                and _finite_numbers(vs, ("height_m", "range_m")) and isinstance(entry.get("file"), str)):
            good.append({"id": str(entry["id"]), "file": entry["file"],
                         "viewshed": {"on": vs["on"], "mode": vs["mode"], "height_m": float(vs["height_m"]),
                                      "range_m": float(vs["range_m"])}})
        else:
            logger.warning("3D View: dropping masks entry %r", entry)
    return {"type": "masks", "emitters": good}


def build_terrain(imports: list, tiles: dict) -> dict:
    """The terrain message (E2): imports is [(id, [file Path, ...]), ...] top first, tiles is
    {(ti, tj): baked .flt Path}. Tiles are sorted by (ti, tj) so equal terrain gives equal text; paths
    are plain strings. The "changed" field is added by View3DController.send_terrain."""
    return {"type": "terrain",
            "imports": [{"id": import_id, "files": [str(p) for p in files]} for import_id, files in imports],
            "tiles": [{"file": str(path), "ti": ti, "tj": tj} for (ti, tj), path in sorted(tiles.items())]}


def terrain_changed_area(previous: dict | None, current: dict) -> tuple | None | bool:
    """What the viewer must redraw going from the terrain message last sent to this one:
    False when nothing changed; None for everything (nothing sent yet, or the imports differ); else the
    union (west, south, east, north) of tile_bounds of every tile added, removed or re-baked (the same
    tile index under a new file name)."""
    from fgcore.los.layered_terrain import tile_bounds  # lazy: numpy only matters once terrain is used
    if previous is None or previous["imports"] != current["imports"]:
        return None
    old = {(t["ti"], t["tj"], t["file"]) for t in previous["tiles"]}
    new = {(t["ti"], t["tj"], t["file"]) for t in current["tiles"]}
    keys = {(ti, tj) for ti, tj, _ in old ^ new}
    if not keys:
        return False
    boxes = [tile_bounds(k) for k in keys]
    return (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes))


def _is_int(value) -> bool:
    """A real integer (a bool is not)."""
    return isinstance(value, int) and not isinstance(value, bool)


def validate_terrain_message(message) -> list[str]:
    """Every reason the viewer would refuse a terrain message (empty = fine), with the viewer's limits
    (viewer3d/src/messages.cpp parseTerrain) and its wording, e.g. "terrain.tiles[0].ti: out of range"."""
    if not isinstance(message, dict) or message.get("type") != "terrain":
        return ["terrain: not a terrain message"]
    errors: list[str] = []
    imports = message.get("imports")
    if not isinstance(imports, list):
        errors.append("terrain.imports: not an array")
        imports = []
    for i, entry in enumerate(imports):
        where = f"terrain.imports[{i}]"
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            errors.append(f"{where}.id: not a string")
            continue
        files = entry.get("files")
        if not isinstance(files, list) or not files:
            errors.append(f"{where}.files: not a non-empty array")
        elif not all(isinstance(f, str) and f for f in files):
            errors.append(f"{where}.files: not a path")
    tiles = message.get("tiles")
    if not isinstance(tiles, list):
        errors.append("terrain.tiles: not an array")
        tiles = []
    for i, tile in enumerate(tiles):
        where = f"terrain.tiles[{i}]"
        if not isinstance(tile, dict):
            errors.append(f"{where}: not an object")
            continue
        if not isinstance(tile.get("file"), str) or not tile["file"]:
            errors.append(f"{where}.file: not a non-empty string")
        for key, lo, hi in (("ti", -1600, 1600), ("tj", -3600, 3600)):  # 0.05 degree tiles, lat -80..80
            if not _is_int(tile.get(key)):
                errors.append(f"{where}.{key}: not an integer")
            elif not lo <= tile[key] <= hi:
                errors.append(f"{where}.{key}: out of range")
    box = message.get("changed")
    if box is not None:
        if (not isinstance(box, list) or len(box) != 4
                or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in box)):
            errors.append("terrain.changed: needs 4 finite numbers")
        elif box[0] < -180 or box[2] > 180 or box[1] < -90 or box[3] > 90:
            errors.append("terrain.changed: out of range")
        elif not (box[0] < box[2] and box[1] < box[3]):
            errors.append("terrain.changed: west/south must be below east/north")
    return errors


# --- the terrain tools (E2 task 10): FlightCore's terrain_ui and the viewer's terrain_gesture/move ---------

# The gesture each panel tool uses in the viewer (the same table the 2D map's overlay has).
TOOL_GESTURES = {"select": "select", "hill": "click", "pit": "click", "pad": "click", "point": "click",
                 "ridge": "line", "berm": "line", "area": "polygon", "brush": "brush"}
# The viewer's limits (viewer3d/src/messages.h): points in a gesture, outlines, points in one outline line.
MAX_GESTURE_POINTS = 2000
MAX_OUTLINES = 500
MAX_LINE_POINTS = 2000
# The most points one terrain_ui message carries across all its outlines. One point is at most about 42 bytes
# of JSON ("[-12.345678901234567,-123.45678901234568],"), so 50,000 points come to about 2 MiB, well under the
# viewer's 4 MiB line limit (link._MAX_LINE_BYTES). A big brush edit (one line per stroke, up to 2000 strokes
# of 2000 points) would otherwise make a line the viewer drops unread.
MAX_TOTAL_POINTS = 50000
# The fewest points each drawn gesture needs, and the words used when a gesture has too few.
_GESTURE_MIN_POINTS = {"click": 1, "line": 2, "polygon": 3, "brush": 1}


def _thin(points: list, limit: int) -> list:
    """points unchanged when it has at most limit entries; otherwise limit entries picked evenly along it,
    always keeping the first and the last (the viewer draws a line of at most limit points)."""
    if len(points) <= limit:
        return points
    step = (len(points) - 1) / (limit - 1)
    return [points[round(i * step)] for i in range(limit)]


def build_terrain_ui(active: bool, tool: str, radius_m: float, outlines: list[dict]) -> dict:
    """The terrain_ui message: whether the Terrain Editor is open, the panel tool as the viewer's gesture
    ("click", "line", "polygon", "brush" or "select") with the brush radius, and the edits' outlines (the
    dicts MainWindow._terrain_outlines makes: id, name, selected, handle and lines). Lat/lon pairs become
    plain lists, a line with fewer than 2 points is left out, a line longer than MAX_LINE_POINTS is
    thinned and only the first MAX_OUTLINES outlines are sent, so the viewer never refuses it. When the lines
    together hold more than MAX_TOTAL_POINTS points, every line is thinned by the same factor (each keeps its
    first and last point, and at least 2), so the message stays far below the viewer's line limit."""
    kept = outlines[:MAX_OUTLINES]
    total = sum(min(len(line["points"]), MAX_LINE_POINTS)
                for outline in kept for line in outline["lines"] if len(line["points"]) >= 2)
    # Known limit: the 2-point floor per line means more than MAX_TOTAL_POINTS / 2 lines (25,000 strokes) can still
    # pass the budget; ViewerLink.send then refuses the line (logged) rather than the viewer dropping it unread.
    scale = min(1.0, MAX_TOTAL_POINTS / total) if total else 1.0
    sent = []
    for outline in kept:
        lines = [{"closed": bool(line["closed"]),
                  "points": [[float(p[0]), float(p[1])] for p in _thin(
                      list(line["points"]), max(2, int(min(len(line["points"]), MAX_LINE_POINTS) * scale)))]}
                 for line in outline["lines"] if len(line["points"]) >= 2]
        sent.append({"id": outline["id"], "name": outline["name"], "selected": bool(outline["selected"]),
                     "handle": [float(outline["handle"][0]), float(outline["handle"][1])], "lines": lines})
    return {"type": "terrain_ui", "active": bool(active),
            "tool": {"gesture": TOOL_GESTURES[tool], "radius_m": float(radius_m)}, "outlines": sent}


def _lat_lon(value, where: str) -> tuple[float, float]:
    """value as a (lat, lon) pair of finite numbers on the Earth; EditRejected naming where otherwise."""
    if (not isinstance(value, (list, tuple)) or len(value) != 2
            or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in value)):
        raise EditRejected(f"{where} is not a finite [lat, lon]: {value!r}")
    lat, lon = float(value[0]), float(value[1])
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise EditRejected(f"{where} is off the Earth: {lat}, {lon}")
    return lat, lon


def validate_terrain_gesture(message: dict) -> tuple[str, list[list[float]]]:
    """(tool, [[lat, lon], ...]) of a terrain_gesture message. Raises EditRejected, with a reason naming the
    field, for an unknown tool, points that are not a list, more than MAX_GESTURE_POINTS points, a point
    that is not a finite lat/lon on the Earth, or too few or too many points for the tool (click exactly
    1, line 2 or more, polygon 3 or more, brush 1 or more)."""
    tool = message.get("tool")
    if tool not in _GESTURE_MIN_POINTS:
        raise EditRejected(f"tool {tool!r} is not click, line, polygon or brush")
    points = message.get("points")
    if not isinstance(points, list):
        raise EditRejected("points is not a list")
    if len(points) > MAX_GESTURE_POINTS:
        raise EditRejected(f"points has {len(points)} entries (at most {MAX_GESTURE_POINTS})")
    clean = [list(_lat_lon(p, f"points[{i}]")) for i, p in enumerate(points)]
    wanted = _GESTURE_MIN_POINTS[tool]
    if tool == "click" and len(clean) != 1:
        raise EditRejected(f"a click needs exactly 1 point, got {len(clean)}")
    if len(clean) < wanted:
        raise EditRejected(f"a {tool} needs at least {wanted} point{'s' if wanted > 1 else ''}, got {len(clean)}")
    return tool, clean


def validate_terrain_move(message: dict) -> tuple[str, tuple[float, float]]:
    """(edit id, (d_lat, d_lon)) of a terrain_move message: the shift from "from" to "to" in degrees.
    Raises EditRejected naming the field for a missing id or a from/to that is not a lat/lon pair."""
    edit_id = message.get("id")
    if not isinstance(edit_id, str) or not edit_id:
        raise EditRejected(f"bad edit id {edit_id!r}")
    from_lat, from_lon = _lat_lon(message.get("from"), "from")
    to_lat, to_lon = _lat_lon(message.get("to"), "to")
    return edit_id, (to_lat - from_lat, to_lon - from_lon)


def _number(message: dict, key: str) -> float:
    """message[key] as a finite float; bools and anything else rejected."""
    value = message.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise EditRejected(f"{key} is not a number: {value!r}")
    return float(value)


# The largest altitude change one Shift+drag may ask for (m): far beyond
# any real edit, small enough that a bad message can't overflow anything.
MAX_ALT_DELTA_M = 30000.0


def validate_edit(message: dict, markers_by_id: dict[int, MapMarker]) -> tuple[int, dict]:
    """(marker id, fields) for an edit message from the viewer.
    A Facility, Ship or Marine craft sends {"lat", "lon"} (a move),
    {"facing_deg"} (wrapped to 0..360) or {"antenna_alt_m"} (a Shift+drag:
    the antenna's new height above sea level, turned into the Position
    page's fields by MainWindow). An aircraft sends "from" and "to" (a drag
    of its whole planned path; fields {"offset_m": (north_m, east_m)}) or
    "alt_delta_m" (a Shift+drag; fields {"alt_delta_m"}). Raises
    EditRejected for an unknown object, a gesture its kind doesn't take,
    a bad or missing value, or a position off the Earth."""
    raw_id = message.get("id")
    if not isinstance(raw_id, str) or not raw_id.isdigit():
        raise EditRejected(f"bad object id {raw_id!r}")
    marker = markers_by_id.get(int(raw_id))
    if marker is None:
        raise EditRejected(f"no object {raw_id}")
    kind = KIND_NAMES.get(marker.kind)
    if kind == "aircraft":
        if "from" in message or "to" in message:
            from_lat, from_lon = _lat_lon(message.get("from"), "from")
            to_lat, to_lon = _lat_lon(message.get("to"), "to")
            return marker.id, {"offset_m": enu_offset(from_lat, from_lon, to_lat, to_lon)}
        if "alt_delta_m" in message:
            delta = _number(message, "alt_delta_m")
            if abs(delta) > MAX_ALT_DELTA_M:
                raise EditRejected(f"alt_delta_m {delta} is more than {MAX_ALT_DELTA_M:.0f} m")
            return marker.id, {"alt_delta_m": delta}
        raise EditRejected(f"{marker.name} can only be dragged or Shift+dragged in 3D")
    if kind not in EDITABLE_KINDS:
        raise EditRejected(f"{marker.name} can't be moved or turned in 3D")
    if "facing_deg" in message:
        return marker.id, {"facing_deg": _number(message, "facing_deg") % 360.0}
    if "antenna_alt_m" in message:
        return marker.id, {"antenna_alt_m": _number(message, "antenna_alt_m")}
    if "lat" in message or "lon" in message:
        lat, lon = _number(message, "lat"), _number(message, "lon")
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            raise EditRejected(f"position {lat}, {lon} is off the Earth")
        # Rounded to the 6 decimals (about 0.1 m) the Properties form keeps, so a later Apply of any other
        # field writes back the same position instead of moving the object and dropping its horizon mask.
        return marker.id, {"lat": round(lat, 6), "lon": round(lon, 6)}
    raise EditRejected("the edit changes nothing")


def validate_route_point(message: dict, point_counts: dict[str, int]) -> tuple[str, int, dict]:
    """(owner, index, fields) for a route_point message: a route handle
    dragged in the 3D View. owner is "sut" (index 0 = the scenario start
    point, i >= 1 = route waypoint i) or an aircraft's id (index i = its
    planned waypoint i); point_counts gives how many handles each owner
    has. fields is {"lat", "lon"} (rounded to 6 decimals, as the route
    tables keep them) or {"alt_m"} (a Shift+drag: the point's new altitude
    above sea level). Raises EditRejected for an owner with no handles, an
    index out of range, or a bad or missing value."""
    owner = message.get("owner")
    if not isinstance(owner, str) or owner not in point_counts:
        raise EditRejected(f"no editable route for {owner!r}")
    index = message.get("index")
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < point_counts[owner]:
        raise EditRejected(f"route point {index!r} is not one of {point_counts[owner]}")
    if "alt_m" in message:
        return owner, index, {"alt_m": _number(message, "alt_m")}
    lat, lon = _lat_lon([message.get("lat"), message.get("lon")], "position")
    return owner, index, {"lat": round(lat, 6), "lon": round(lon, 6)}


def scene_text(scene: dict) -> str:
    """The scene as compact JSON with sorted keys: equal scenes give equal
    text, which is how View3DController decides whether to resend it."""
    return json.dumps(scene, separators=(",", ":"), sort_keys=True)
