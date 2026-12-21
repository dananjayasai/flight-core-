"""Terrain edits (E2 spec 4.3): the edit model, its validation, and the bake that turns a list of edits into
height tiles on the fixed 1/3 arc-second grid (fgcore.los.layered_terrain). No Qt.

An edit is a plain dict, treated as immutable (a change makes a new dict): "id", "name", "enabled", "kind",
then its kind's own fields. Positions are [lat, lon] lists; "points" is a list of them.

Kinds, with d the horizontal distance in metres from the edit's top (0 on the top):
- hill, pit:      at "lat"/"lon"; change = H x clamp(1 - d tan(slope) / H, 0, 1), added (hill) or taken
                  away (pit); d = max(0, r - top_width/2), r the distance from the centre.
- ridge, berm:    along "points" (2 or more); the same formula with r the distance to the line.
- pad:            a rectangle at "lat"/"lon", length along "heading_deg", width across; level_m inside;
                  outside, the ground is cut or filled to stay within d tan(slope) of the level, for up to
                  PAD_SIDE_LIMIT_M (1 km).
- area:           a polygon ("points", 3 or more); operation "set" (to level_m), "raise" or "lower" (by
                  amount_m), full inside and falling evenly to 0 over blend_m outside.
- brush:          "strokes", each {"path", "radius_m", "operation", "strength", "level_m"}: raise/lower by
                  strength metres, or pull towards the stroke's level (flatten) or the local average
                  (smooth) by the fraction strength; full on the path, 0 at radius_m (cosine fall-off).
                  Distance to the path makes the effect independent of mouse speed.
- point:          at "lat"/"lon", a new height_m: full at the point, cosine fall-off to 0 at radius_m.

The bake (bake_edits): edits whose tiles touch form a group; each group is baked on its own, starting
from the layers below (bilinear), applying its edits in list order, each on the result of the ones before.
Only the posts an edit covers are written; every other post is a void, so ground outside every edit keeps
its exact present height. A group's files are named by a SHA-1 of its edits and the terrain under them, so
files are never overwritten, an undo finds its old tiles on disk, and a mask's cache key changes exactly
when the ground does. Each group writes a manifest last, so a half-written group is simply baked again."""

import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fgcore.los.height_raster import HeightRaster, write_height_raster
from fgcore.los.layered_terrain import POSTS_PER_DEG, STEP_DEG, TILE_POSTS, tile_axes

EDIT_KINDS = ("hill", "pit", "ridge", "berm", "pad", "area", "brush", "point")
SHAPE_KINDS = ("hill", "ridge", "berm", "pit", "pad")
AREA_OPERATIONS = ("set", "raise", "lower")
BRUSH_OPERATIONS = ("raise", "lower", "smooth", "flatten")
MAX_EXTENT_M = 50_000.0
PAD_SIDE_LIMIT_M = 1000.0
MAX_POINTS = 500
MAX_STROKES = 2000
MAX_STROKE_POINTS = 2000
# Metres per degree of latitude on the 6,371 km sphere fgcore.mapping.geo uses.
M_PER_DEG = math.pi / 180.0 * 6_371_000.0
FORMAT_VERSION = 1


@dataclass(frozen=True)
class Field:
    """One number an edit kind carries: its key, the panel's label, the allowed range (lo exclusive when
    lo_open), the starting value for a new edit, the unit shown and the decimals shown."""
    key: str
    label: str
    lo: float
    hi: float
    default: float
    unit: str = "m"
    lo_open: bool = False
    decimals: int = 1


_SLOPE = Field("slope_deg", "Side slope", 0.0, 89.0, 30.0, "°", lo_open=True)
_TOP = Field("top_width_m", "Top width", 15.0, 20000.0, 30.0)
# The numbers of each kind, in the panel's order; validation and the Settings form both read this.
FIELDS: dict[str, tuple[Field, ...]] = {
    "hill": (Field("height_m", "Height", 0.0, 3000.0, 50.0, lo_open=True), _TOP,
             Field("slope_deg", "Side slope", 0.0, 89.0, 25.0, "°", lo_open=True)),
    "pit": (Field("depth_m", "Depth", 0.0, 3000.0, 10.0, lo_open=True),
            Field("bottom_width_m", "Bottom width", 15.0, 20000.0, 30.0),
            Field("slope_deg", "Side slope", 0.0, 89.0, 35.0, "°", lo_open=True)),
    "ridge": (Field("height_m", "Height", 0.0, 3000.0, 100.0, lo_open=True), _TOP, _SLOPE),
    "berm": (Field("height_m", "Height", 0.0, 3000.0, 5.0, lo_open=True),
             Field("top_width_m", "Top width", 15.0, 20000.0, 15.0),
             Field("slope_deg", "Side slope", 0.0, 89.0, 35.0, "°", lo_open=True)),
    "pad": (Field("length_m", "Length", 15.0, 20000.0, 100.0), Field("width_m", "Width", 15.0, 20000.0, 60.0),
            Field("heading_deg", "Heading", 0.0, 360.0, 0.0, "°"),
            Field("level_m", "Level above sea level", -500.0, 9000.0, 0.0),
            Field("slope_deg", "Side slope", 0.0, 89.0, 35.0, "°", lo_open=True)),
    "area": (Field("level_m", "Level above sea level", -500.0, 9000.0, 0.0),
             Field("amount_m", "Amount", 0.0, 3000.0, 10.0, lo_open=True),
             Field("blend_m", "Blend", 0.0, 5000.0, 20.0)),
    "point": (Field("height_m", "New height", -500.0, 9000.0, 0.0),
              Field("radius_m", "Radius", 15.0, 5000.0, 30.0)),
    "brush": (Field("radius_m", "Radius", 15.0, 5000.0, 100.0), Field("strength", "Strength", 0.0, 500.0, 5.0,
                                                                       "m", lo_open=True, decimals=2)),
}
KIND_NAMES = {"hill": "Hill", "pit": "Pit", "ridge": "Ridge", "berm": "Berm", "pad": "Flat pad",
              "area": "Area", "brush": "Brush", "point": "Point"}


# --- validation --------------------------------------------------------------------------------

def _is_number(value) -> bool:
    """A real finite number (bools, NaN and infinity are not)."""
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


def _check_field(edit: dict, field: Field, prefix: str) -> list[str]:
    """The error for one numeric field, as "<prefix>: 'key' must be > lo and <= hi", or []."""
    value = edit.get(field.key)
    low = f"> {field.lo:g}" if field.lo_open else f">= {field.lo:g}"
    message = f"{prefix}: '{field.key}' must be {low} and <= {field.hi:g}"
    if not _is_number(value):
        return [message]
    if value > field.hi or value < field.lo or (field.lo_open and value == field.lo):
        return [message]
    return []


def _check_latlon(value, where: str) -> list[str]:
    """Error for a [lat, lon] pair that is not two numbers with |lat| <= 80 and |lon| <= 179.5."""
    if (isinstance(value, (list, tuple)) and len(value) == 2 and all(_is_number(v) for v in value)
            and abs(value[0]) <= 80.0 and abs(value[1]) <= 179.5):
        return []
    return [f"{where} must be [lat, lon] with |lat| <= 80 and |lon| <= 179.5"]


def _check_points(edit: dict, key: str, low: int, high: int, prefix: str) -> list[str]:
    """Errors for a list of [lat, lon] points under key with low..high entries."""
    points = edit.get(key)
    if not isinstance(points, list) or not low <= len(points) <= high:
        return [f"{prefix}: '{key}' must be a list of {low} to {high} [lat, lon] points"]
    errors = []
    for i, p in enumerate(points):
        errors += _check_latlon(p, f"{prefix}: {key}[{i}]")
    return errors


def validate_edit(edit, prefix: str = "edit") -> list[str]:
    """Every error in one edit dict (empty = safe to use), in the scenario loader's style. Checks the
    common keys, the kind's fields and geometry, then the extent (at most MAX_EXTENT_M across)."""
    if not isinstance(edit, dict):
        return [f"{prefix} is not an object"]
    errors = []
    if not isinstance(edit.get("id"), str) or not 0 < len(edit["id"]) <= 64:
        errors.append(f"{prefix}: 'id' must be a non-empty string of at most 64 characters")
    if not isinstance(edit.get("name"), str) or len(edit["name"]) > 100:
        errors.append(f"{prefix}: 'name' must be a string of at most 100 characters")
    if not isinstance(edit.get("enabled"), bool):
        errors.append(f"{prefix}: 'enabled' must be true or false")
    kind = edit.get("kind")
    if kind not in EDIT_KINDS:
        return errors + [f"{prefix}: unknown kind {kind!r}"]
    if kind in ("hill", "pit", "pad", "point"):
        errors += _check_latlon([edit.get("lat"), edit.get("lon")], f"{prefix}: lat/lon")
    if kind in ("ridge", "berm"):
        errors += _check_points(edit, "points", 2, MAX_POINTS, prefix)
    if kind == "area":
        errors += _check_points(edit, "points", 3, MAX_POINTS, prefix)
        if edit.get("operation") not in AREA_OPERATIONS:
            errors.append(f"{prefix}: 'operation' must be one of {', '.join(AREA_OPERATIONS)}")
        fields = [f for f in FIELDS["area"] if f.key == "blend_m"
                  or (f.key == "level_m") == (edit.get("operation") == "set")]
    elif kind == "brush":
        fields = []
        errors += _validate_strokes(edit, prefix)
    else:
        fields = FIELDS[kind]
    for field in fields:
        errors += _check_field(edit, field, prefix)
    if not errors:
        w, s, e, n = edit_bounds(edit)
        across = max((n - s) * M_PER_DEG, (e - w) * M_PER_DEG * math.cos(math.radians((n + s) / 2)))
        if across > MAX_EXTENT_M:
            errors.append(f"{prefix}: changes ground {across / 1000:.1f} km across; the most is "
                          f"{MAX_EXTENT_M / 1000:.0f} km (import larger areas instead)")
    return errors


def _validate_strokes(edit: dict, prefix: str) -> list[str]:
    """Errors in a brush edit's strokes: 1..MAX_STROKES strokes, each with a path of 1..MAX_STROKE_POINTS
    points, a radius, an operation and a strength (metres for raise/lower, a fraction 0..1 otherwise), and
    a level_m for flatten."""
    strokes = edit.get("strokes")
    if not isinstance(strokes, list) or not 1 <= len(strokes) <= MAX_STROKES:
        return [f"{prefix}: 'strokes' must be a list of 1 to {MAX_STROKES} strokes"]
    errors = []
    for i, stroke in enumerate(strokes):
        where = f"{prefix}.strokes[{i}]"
        if not isinstance(stroke, dict):
            errors.append(f"{where} is not an object")
            continue
        errors += _check_points(stroke, "path", 1, MAX_STROKE_POINTS, where)
        errors += _check_field(stroke, FIELDS["brush"][0], where)
        operation = stroke.get("operation")
        if operation not in BRUSH_OPERATIONS:
            errors.append(f"{where}: 'operation' must be one of {', '.join(BRUSH_OPERATIONS)}")
            continue
        top = 500.0 if operation in ("raise", "lower") else 1.0
        errors += _check_field(stroke, Field("strength", "Strength", 0.0, top, 0.0, lo_open=True), where)
        if operation == "flatten":
            errors += _check_field(stroke, FIELDS["area"][0], where)
    return errors


# --- geometry ----------------------------------------------------------------------------------

def _all_points(edit: dict) -> list[list[float]]:
    """Every [lat, lon] that positions the edit."""
    if "points" in edit:
        return edit["points"]
    if edit["kind"] == "brush":
        return [p for s in edit["strokes"] for p in s["path"]]
    return [[edit["lat"], edit["lon"]]]


def reach_m(edit: dict) -> float:
    """How far (metres) the edit's change reaches beyond its points: the base half-width of a shape, a
    pad's half-diagonal plus its 1 km sides, an area's blend, a point's or brush's radius."""
    kind = edit["kind"]
    if kind in ("hill", "ridge", "berm"):
        return edit["top_width_m"] / 2 + edit["height_m"] / math.tan(math.radians(edit["slope_deg"]))
    if kind == "pit":
        return edit["bottom_width_m"] / 2 + edit["depth_m"] / math.tan(math.radians(edit["slope_deg"]))
    if kind == "pad":
        return math.hypot(edit["length_m"], edit["width_m"]) / 2 + PAD_SIDE_LIMIT_M
    if kind == "area":
        return edit["blend_m"]
    if kind == "point":
        return edit["radius_m"]
    return max(s["radius_m"] for s in edit["strokes"])


def base_width_m(edit: dict) -> float:
    """The width at the foot of a hill, ridge or berm (or the top of a pit), shown in the panel."""
    return 2 * reach_m(edit)


def edit_bounds(edit: dict) -> tuple[float, float, float, float]:
    """(west, south, east, north) in degrees of all the ground the edit can change."""
    pts = np.asarray(_all_points(edit), dtype=np.float64)
    margin = reach_m(edit)
    lat_mid = float(pts[:, 0].mean())
    d_lat = margin / M_PER_DEG
    d_lon = margin / (M_PER_DEG * max(math.cos(math.radians(lat_mid)), 1e-6))
    return (float(pts[:, 1].min()) - d_lon, float(pts[:, 0].min()) - d_lat,
            float(pts[:, 1].max()) + d_lon, float(pts[:, 0].max()) + d_lat)


def move_edit(edit: dict, d_lat: float, d_lon: float) -> dict:
    """A copy of edit shifted by d_lat/d_lon degrees (every point, and every stroke's path)."""
    moved = json.loads(json.dumps(edit))
    if "lat" in moved:
        moved["lat"] += d_lat
        moved["lon"] += d_lon
    if "points" in moved:
        moved["points"] = [[a + d_lat, b + d_lon] for a, b in moved["points"]]
    for stroke in moved.get("strokes", []):
        stroke["path"] = [[a + d_lat, b + d_lon] for a, b in stroke["path"]]
    return moved


def edit_handle(edit: dict) -> list[float]:
    """The [lat, lon] of the handle that drags the edit: its position, or the mean of its points."""
    pts = np.asarray(_all_points(edit), dtype=np.float64)
    return [float(pts[:, 0].mean()), float(pts[:, 1].mean())]


def edit_outline(edit: dict) -> list[dict]:
    """The lines that draw the edit in both views: [{"closed": bool, "points": [[lat, lon], ...]}]. A hill,
    pit or point is its foot circle (48 points); a ridge or berm its centre line; a pad its rectangle; an
    area its polygon; a brush each stroke's path."""
    kind = edit["kind"]
    if kind in ("hill", "pit", "point"):
        lat0, lon0 = edit["lat"], edit["lon"]
        r = reach_m(edit)
        kx = 1.0 / (M_PER_DEG * math.cos(math.radians(lat0)))
        pts = [[lat0 + r * math.cos(a) / M_PER_DEG, lon0 + r * math.sin(a) * kx]
               for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)]
        return [{"closed": True, "points": pts}]
    if kind == "pad":
        lat0, lon0 = edit["lat"], edit["lon"]
        h = math.radians(edit["heading_deg"])
        kx = 1.0 / (M_PER_DEG * math.cos(math.radians(lat0)))
        pts = []
        for su, sv in ((1, 1), (1, -1), (-1, -1), (-1, 1)):
            u, v = su * edit["length_m"] / 2, sv * edit["width_m"] / 2
            east, north = u * math.sin(h) + v * math.cos(h), u * math.cos(h) - v * math.sin(h)
            pts.append([lat0 + north / M_PER_DEG, lon0 + east * kx])
        return [{"closed": True, "points": pts}]
    if kind == "area":
        return [{"closed": True, "points": [list(p) for p in edit["points"]]}]
    if kind == "brush":
        return [{"closed": False, "points": [list(p) for p in s["path"]]} for s in edit["strokes"]]
    return [{"closed": False, "points": [list(p) for p in edit["points"]]}]


def new_edit_id() -> str:
    """A fresh 12-character edit id."""
    return os.urandom(6).hex()


# --- the effect of one operation on a block of posts --------------------------------------------

def _local_xy(lats_1d, lons_1d, lat0, lon0):
    """Column x (east) and row y (north) metres of a post grid, from (lat0, lon0), on a flat local plane."""
    x = (np.asarray(lons_1d) - lon0) * M_PER_DEG * math.cos(math.radians(lat0))
    y = (np.asarray(lats_1d) - lat0) * M_PER_DEG
    return x[None, :], y[:, None]


def _segment_distance(x, y, ax, ay, bx, by):
    """Distance from every (x, y) to the segment a-b, in metres."""
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else np.clip(((x - ax) * dx + (y - ay) * dy) / length2, 0.0, 1.0)
    return np.hypot(x - (ax + t * dx), y - (ay + t * dy))


def _path_distance(x, y, pts_xy, closed=False):
    """Distance from every (x, y) to a polyline (closed: back to its first point)."""
    pts = list(pts_xy) + ([pts_xy[0]] if closed else [])
    if len(pts) == 1:
        return np.hypot(x - pts[0][0], y - pts[0][1])
    out = None
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        d = _segment_distance(x, y, ax, ay, bx, by)
        out = d if out is None else np.minimum(out, d)
    return out


def _inside_polygon(x, y, pts_xy):
    """True for every (x, y) inside the polygon (even-odd rule)."""
    inside = np.zeros(np.broadcast(x, y).shape, dtype=bool)
    n = len(pts_xy)
    for i in range(n):
        (xi, yi), (xj, yj) = pts_xy[i], pts_xy[(i + 1) % n]
        if yi == yj:
            continue
        crosses = (yi > y) != (yj > y)
        x_at = (xj - xi) * (y - yi) / (yj - yi) + xi
        inside ^= crosses & (x < x_at)
    return inside


def _falloff(d, radius):
    """Cosine fall-off: 1 at d = 0, 0 at and beyond radius."""
    return np.where(d < radius, 0.5 * (1.0 + np.cos(np.pi * np.minimum(d, radius) / radius)), 0.0)


def _box_mean(values: np.ndarray, k: int) -> np.ndarray:
    """The mean over each post's (2k+1) x (2k+1) neighbourhood (edges use what is inside the array)."""
    out = values
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (k + 1, k)
        c = np.cumsum(np.pad(out, pad, mode="edge"), axis=axis)
        hi = np.take(c, np.arange(2 * k + 1, c.shape[axis]), axis=axis)
        lo = np.take(c, np.arange(0, c.shape[axis] - 2 * k - 1), axis=axis)
        out = (hi - lo) / (2 * k + 1)
    return out


@dataclass
class _Op:
    """One operation of an edit: the edit itself, or one brush stroke. bounds: what it can change;
    margin: posts of surrounding ground it reads (smoothing)."""
    edit: dict
    stroke: dict | None
    bounds: tuple[float, float, float, float]
    margin: int = 0


def _ops(edit: dict) -> list[_Op]:
    """An edit's operations in order: one per brush stroke, else the edit itself."""
    if edit["kind"] != "brush":
        return [_Op(edit, None, edit_bounds(edit))]
    ops = []
    for stroke in edit["strokes"]:
        single = {"kind": "brush", "strokes": [stroke]}
        margin = max(1, min(64, round(stroke["radius_m"] / 4 / (STEP_DEG * M_PER_DEG)))) \
            if stroke["operation"] == "smooth" else 0
        ops.append(_Op(edit, stroke, edit_bounds(single), margin))
    return ops


def apply_op(op: _Op, cur: np.ndarray, lats_1d, lons_1d) -> tuple[np.ndarray, np.ndarray]:
    """(new heights, covered) for one operation on the posts lats_1d x lons_1d whose current heights are
    cur. covered marks the posts the operation writes."""
    edit, kind = op.edit, op.edit["kind"]
    pts = _all_points({"kind": "brush", "strokes": [op.stroke]} if op.stroke else edit)
    lat0, lon0 = pts[0]
    x, y = _local_xy(lats_1d, lons_1d, lat0, lon0)
    kx = M_PER_DEG * math.cos(math.radians(lat0))
    pts_xy = [((p[1] - lon0) * kx, (p[0] - lat0) * M_PER_DEG) for p in pts]
    if kind in ("hill", "pit", "ridge", "berm"):
        height = edit["depth_m"] if kind == "pit" else edit["height_m"]
        top = edit["bottom_width_m"] if kind == "pit" else edit["top_width_m"]
        r = np.hypot(x, y) if kind in ("hill", "pit") else _path_distance(x, y, pts_xy)
        d = np.maximum(r - top / 2, 0.0)
        change = height * np.clip(1.0 - d * math.tan(math.radians(edit["slope_deg"])) / height, 0.0, 1.0)
        change = np.broadcast_to(change, cur.shape)
        return (cur - change if kind == "pit" else cur + change), change > 0
    if kind == "pad":
        h = math.radians(edit["heading_deg"])
        u = x * math.sin(h) + y * math.cos(h)
        v = x * math.cos(h) - y * math.sin(h)
        d = np.hypot(np.maximum(np.abs(u) - edit["length_m"] / 2, 0), np.maximum(np.abs(v) - edit["width_m"] / 2, 0))
        d = np.broadcast_to(d, cur.shape)
        spread = d * math.tan(math.radians(edit["slope_deg"]))
        level = edit["level_m"]
        new = np.clip(cur, level - spread, level + spread)
        covered = (d <= PAD_SIDE_LIMIT_M) & ((d == 0) | (new != cur))
        return np.where(covered, new, cur), covered
    if kind == "area":
        inside = _inside_polygon(x, y, pts_xy)
        blend = edit["blend_m"]
        if blend > 0:
            # The blend only matters outside the polygon and within blend of it, so the path distance is
            # computed just for the posts in the polygon's bounding box grown by blend that are not inside
            # (the same per-post arithmetic as over the whole block); every other post has weight 0 (outside
            # that box) or 1 (inside).
            xs, ys = [p[0] for p in pts_xy], [p[1] for p in pts_xy]
            xb, yb = np.broadcast_arrays(x, y)
            near = ~inside & (xb >= min(xs) - blend) & (xb <= max(xs) + blend) \
                & (yb >= min(ys) - blend) & (yb <= max(ys) + blend)
            w = inside.astype(np.float64)
            w[near] = np.clip(1.0 - _path_distance(xb[near], yb[near], pts_xy, closed=True) / blend, 0.0, 1.0)
        else:
            w = inside.astype(np.float64)
        w = np.broadcast_to(w, cur.shape)
        operation = edit["operation"]
        if operation == "set":
            new = cur + w * (edit["level_m"] - cur)
        else:
            new = cur + w * (edit["amount_m"] if operation == "raise" else -edit["amount_m"])
        return new, w > 0
    if kind == "point":
        w = np.broadcast_to(_falloff(np.hypot(x, y), edit["radius_m"]), cur.shape)
        return cur + w * (edit["height_m"] - cur), w > 0
    stroke = op.stroke
    f = np.broadcast_to(_falloff(_path_distance(x, y, pts_xy), stroke["radius_m"]), cur.shape)
    operation, s = stroke["operation"], stroke["strength"]
    if operation == "raise":
        new = cur + s * f
    elif operation == "lower":
        new = cur - s * f
    elif operation == "flatten":
        new = cur + s * f * (stroke["level_m"] - cur)
    else:
        new = cur + s * f * (_box_mean(cur, op.margin) - cur)
    return new, f > 0


# --- the bake ----------------------------------------------------------------------------------

def _tiles_of(bounds, margin_posts: int = 0) -> list[tuple[int, int]]:
    """Every tile key whose posts fall inside bounds widened by margin_posts posts."""
    w, s, e, n = bounds
    lo_lat = math.floor(s * POSTS_PER_DEG) - margin_posts
    hi_lat = math.ceil(n * POSTS_PER_DEG) + margin_posts
    lo_lon = math.floor(w * POSTS_PER_DEG) - margin_posts
    hi_lon = math.ceil(e * POSTS_PER_DEG) + margin_posts
    return [(ti, tj) for ti in range(lo_lat // TILE_POSTS, hi_lat // TILE_POSTS + 1)
            for tj in range(lo_lon // TILE_POSTS, hi_lon // TILE_POSTS + 1)]


def group_edits(edits: list[dict]) -> list[list[dict]]:
    """The enabled edits split into groups whose tiles touch (union-find over shared tiles), each group in
    list order, groups ordered by their first edit."""
    enabled = [e for e in edits if e.get("enabled", True)]
    parent = list(range(len(enabled)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner: dict = {}
    for i, edit in enumerate(enabled):
        for op in _ops(edit):
            for key in _tiles_of(op.bounds, op.margin):
                if key in owner:
                    parent[find(i)] = find(owner[key])
                else:
                    owner[key] = i
    groups: dict[int, list[dict]] = {}
    for i, edit in enumerate(enabled):
        groups.setdefault(find(i), []).append(edit)
    return sorted(groups.values(), key=lambda g: enabled.index(g[0]))


def group_hash(group: list[dict], below_fingerprint: str) -> str:
    """The 20-hex-digit name of a group's files: SHA-1 of the format version, the terrain below and the
    group's edits (sorted-key JSON)."""
    text = json.dumps([FORMAT_VERSION, below_fingerprint, group], sort_keys=True, separators=(",", ":"))
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]


def _bake_group(group: list[dict], below_grid) -> dict:
    """Bakes one group in memory: tile key -> (heights, covered) for every tile an operation touched.
    below_grid(lats_1d, lons_1d) gives the starting heights. Each operation computes every tile it touches
    from the state before it (smoothing reads neighbouring tiles through a padded window), then all its
    tiles are committed, so the result has no seam at a tile edge. The starting heights are read lazily:
    tile(key, r0, r1, c0, c1) asks below_grid only for the posts of that block not yet loaded, so a small
    edit never reads whole tiles; posts that were never loaded are never covered, hence never written."""
    surface: dict = {}

    def tile(key, r0=0, r1=TILE_POSTS, c0=0, c1=TILE_POSTS):
        if key not in surface:
            surface[key] = [np.zeros((TILE_POSTS, TILE_POSTS)), np.zeros((TILE_POSTS, TILE_POSTS), bool),
                            np.zeros((TILE_POSTS, TILE_POSTS), bool)]  # heights, covered, loaded
        heights, _covered, loaded = surface[key]
        if not loaded[r0:r1, c0:c1].all():
            lats, lons = tile_axes(key)
            fresh = below_grid(lats[r0:r1], lons[c0:c1]).astype(np.float64)
            block = loaded[r0:r1, c0:c1]
            heights[r0:r1, c0:c1] = np.where(block, heights[r0:r1, c0:c1], fresh)
            loaded[r0:r1, c0:c1] = True
        return surface[key]

    for edit in group:
        for op in _ops(edit):
            w, s, e, n = op.bounds
            updates = []
            for key in _tiles_of(op.bounds):
                lats, lons = tile_axes(key)
                # Only the rows and columns inside the operation's bounds are computed.
                rows = np.flatnonzero((lats >= s) & (lats <= n))
                cols = np.flatnonzero((lons >= w) & (lons <= e))
                if not rows.size or not cols.size:
                    continue
                r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
                heights = tile(key, r0, r1, c0, c1)[0]
                m = op.margin
                if m:
                    window = _padded_window(tile, key, r0 - m, r1 + m, c0 - m, c1 + m)
                    win_lats = (key[0] * TILE_POSTS + TILE_POSTS - 1 - np.arange(r0 - m, r1 + m)) / POSTS_PER_DEG
                    win_lons = (key[1] * TILE_POSTS + np.arange(c0 - m, c1 + m)) / POSTS_PER_DEG
                    new, cov = apply_op(op, window, win_lats, win_lons)
                    new, cov = new[m:-m, m:-m], cov[m:-m, m:-m]
                else:
                    new, cov = apply_op(op, heights[r0:r1, c0:c1], lats[r0:r1], lons[c0:c1])
                updates.append((key, r0, r1, c0, c1, new, cov))
            for key, r0, r1, c0, c1, new, cov in updates:
                heights, covered = surface[key][:2]
                heights[r0:r1, c0:c1] = np.where(cov, new, heights[r0:r1, c0:c1])
                covered[r0:r1, c0:c1] |= cov
    return {k: (v[0], v[1]) for k, v in surface.items() if v[1].any()}


def _padded_window(tile, key, r0, r1, c0, c1) -> np.ndarray:
    """Current heights of rows r0..r1-1 and columns c0..c1-1 in key's post numbering, which may run into
    the neighbouring tiles (tile(...) loads just the posts read from each one)."""
    out = np.empty((r1 - r0, c1 - c0))
    ti, tj = key
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            # Rows count north to south, so the tile to the north (ti + 1) holds rows -540..-1.
            lo_r, lo_c = -dr * TILE_POSTS, dc * TILE_POSTS
            rr0, rr1 = max(r0, lo_r), min(r1, lo_r + TILE_POSTS)
            cc0, cc1 = max(c0, lo_c), min(c1, lo_c + TILE_POSTS)
            if rr0 >= rr1 or cc0 >= cc1:
                continue
            heights = tile((ti + dr, tj + dc), rr0 - lo_r, rr1 - lo_r, cc0 - lo_c, cc1 - lo_c)[0]
            out[rr0 - r0:rr1 - r0, cc0 - c0:cc1 - c0] = heights[rr0 - lo_r:rr1 - lo_r, cc0 - lo_c:cc1 - lo_c]
    return out


def bake_edits(edits: list[dict], below_grid, below_fingerprint: str, folder) -> dict:
    """Bakes every enabled edit into folder and returns tile key -> .flt path of every tile in use.
    A group whose manifest and files are already on disk is reused as it is; any other is baked and
    written (tiles first, manifest last). Raises OSError when a file can't be written (the caller keeps
    the previous terrain)."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    tiles: dict = {}
    for group in group_edits(edits):
        name = group_hash(group, below_fingerprint)
        manifest = folder / f"{name}.json"
        found = _read_manifest(manifest, folder, name)
        if found is None:
            found = {}
            for key, (heights, covered) in _bake_group(group, below_grid).items():
                path = folder / f"{name}_{key[0]}_{key[1]}.flt"
                lats, lons = tile_axes(key)
                write_height_raster(path, np.where(covered, heights, np.nan), lons[0], lats[0], STEP_DEG)
                found[key] = path
            tmp = manifest.with_name(manifest.name + f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps({"tiles": [list(k) for k in found]}), encoding="utf-8")
            os.replace(tmp, manifest)
        tiles.update(found)
    return tiles


def _read_manifest(manifest: Path, folder: Path, name: str) -> dict | None:
    """The tiles a finished group wrote, or None when the manifest is missing or unreadable or a tile file
    is missing or the wrong size (the group is then baked again)."""
    try:
        keys = [tuple(k) for k in json.loads(manifest.read_text(encoding="utf-8"))["tiles"]]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    found = {}
    for ti, tj in keys:
        path = folder / f"{name}_{ti}_{tj}.flt"
        try:
            if path.stat().st_size != TILE_POSTS * TILE_POSTS * 4 or not path.with_suffix(".hdr").is_file():
                return None
        except OSError:
            return None
        found[(ti, tj)] = path
    return found


def open_tiles(tiles: dict) -> dict:
    """tile key -> HeightRaster for bake_edits' result."""
    return {key: HeightRaster(path) for key, path in tiles.items()}


def prune_baked(folder, keep: set) -> int:
    """Deletes every file in folder that belongs to no group in keep (a set of group names). Files still
    mapped are skipped (Windows refuses); they go at a later prune. Returns the number deleted."""
    deleted = 0
    for path in Path(folder).glob("*"):
        if path.name.split("_")[0].split(".")[0] in keep:
            continue
        try:
            path.unlink()
            deleted += 1
        except OSError:
            pass
    return deleted
