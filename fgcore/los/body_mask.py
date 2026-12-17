"""Body masks (E3 spec section 4): which directions an attachment cannot see or radiate in because its
own platform is in the way, as a 1-degree grid in the platform's body frame.

Body frame: x forward (nose), y right (starboard), z up. Azimuth is measured clockwise from the nose
seen from above (0-360), elevation above the body x-y plane (-90..90). The grid is [181, 360] bool:
row = round(el) + 90, column = round(az) % 360, True = blocked.

A mask comes from a preset (per owner kind), an STK .bmsk file, a CSV list of boxes, the platform's 3D
model (generate_from_triangles, Task 5), or hand painting. body_direction turns a world direction
(compass bearing, elevation above the local horizontal) into the body frame from the platform's
heading, pitch (nose up +) and roll (right wing down +)."""

import base64
import math
import re
from dataclasses import dataclass, field

import numpy as np

N_EL = 181
N_AZ = 360
_AZ = np.arange(N_AZ, dtype=np.float64)[None, :]
_EL = np.arange(-90, 91, dtype=np.float64)[:, None]


@dataclass
class BodyMask:
    """source: where it came from ("preset:<id>", "file:<name>", "model", "custom"). mount_m: the
    antenna's mount point (x, y, z) in metres in the body frame, used by model generation.
    blocked: the [181, 360] grid."""
    source: str
    mount_m: tuple[float, float, float] = (0.0, 0.0, 0.0)
    blocked: np.ndarray = field(default_factory=lambda: np.zeros((N_EL, N_AZ), dtype=bool))


def _wrap180(deg):
    """deg folded into [-180, 180) (works on arrays)."""
    return (deg + 180.0) % 360.0 - 180.0


def body_blocked(mask: BodyMask | None, az_deg: float, el_deg: float) -> bool:
    """Whether the grid point nearest this body direction is blocked (False for no mask)."""
    if mask is None:
        return False
    row = min(max(int(round(el_deg)) + 90, 0), N_EL - 1)
    col = int(round(az_deg)) % N_AZ
    return bool(mask.blocked[row, col])


def body_direction(heading_deg: float, pitch_deg: float, roll_deg: float, az_deg: float, el_deg: float):
    """(azimuth, elevation) in the body frame of a world direction (compass az_deg, el_deg above the
    local horizontal). The body axes are built in East-North-Up: forward f from heading and pitch, the
    level right wing r0 and the perpendicular up u0, then roll turns r0/u0 about f (right wing down
    positive). The direction's components along forward/right/up give the body angles."""
    h, p, r = math.radians(heading_deg), math.radians(pitch_deg), math.radians(roll_deg)
    a, e = math.radians(az_deg), math.radians(el_deg)
    v = (math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e))
    f = (math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p))
    r0 = (math.cos(h), -math.sin(h), 0.0)
    u0 = (-math.sin(h) * math.sin(p), -math.cos(h) * math.sin(p), math.cos(p))
    right = tuple(r0[i] * math.cos(r) - u0[i] * math.sin(r) for i in range(3))
    up = tuple(u0[i] * math.cos(r) + r0[i] * math.sin(r) for i in range(3))
    x = sum(v[i] * f[i] for i in range(3))
    y = sum(v[i] * right[i] for i in range(3))
    z = sum(v[i] * up[i] for i in range(3))
    return math.degrees(math.atan2(y, x)) % 360.0, math.degrees(math.asin(max(-1.0, min(1.0, z))))


# -- presets -------------------------------------------------------------------

PRESETS = {
    "none": "None",
    "top": "Top mount (fuselage blocks below -5°)",
    "belly": "Belly mount (fuselage blocks above +5°)",
    "nose": "Nose mount (fuselage blocks the rear 60°)",
    "tail": "Tail mount (fuselage blocks the front 60°)",
    "ship_mast": "Mast (aft superstructure blocks low rear angles)",
}
_AIRCRAFT_PRESETS = ["none", "top", "belly", "nose", "tail"]
_PRESETS_BY_KIND = {"sut": _AIRCRAFT_PRESETS, "aircraft": _AIRCRAFT_PRESETS, "ship": ["none", "ship_mast"],
                    "facility": ["none"], "marine": ["none"]}


def presets_for_kind(kind: str) -> list[str]:
    """The preset ids offered for an owner kind ("sut", "aircraft", "ship", "facility", "marine")."""
    return list(_PRESETS_BY_KIND.get(kind, ["none"]))


def preset_mask(preset_id: str) -> BodyMask | None:
    """A fresh mask for a preset id, or None for "none". Each preset is one boolean expression over the
    grid's azimuth (columns) and elevation (rows)."""
    shapes = {
        "top": lambda: np.broadcast_to(_EL < -5.0, (N_EL, N_AZ)),
        "belly": lambda: np.broadcast_to(_EL > 5.0, (N_EL, N_AZ)),
        "nose": lambda: np.broadcast_to(np.abs(_wrap180(_AZ - 180.0)) < 30.0, (N_EL, N_AZ)),
        "tail": lambda: np.broadcast_to(np.abs(_wrap180(_AZ)) < 30.0, (N_EL, N_AZ)),
        "ship_mast": lambda: (np.abs(_wrap180(_AZ - 180.0)) < 20.0) & (_EL < 10.0),
    }
    if preset_id == "none":
        return None
    return BodyMask(f"preset:{preset_id}", (0.0, 0.0, 0.0), np.array(shapes[preset_id](), dtype=bool))


def paint(mask: BodyMask, az_deg: float, el_deg: float, radius_deg: float, blocked: bool) -> None:
    """Sets (blocked=True) or clears every grid point within radius_deg of (az, el), measured on the
    az/el plane with azimuth wrapped; marks the mask "custom"."""
    near = (_wrap180(_AZ - az_deg) ** 2 + (_EL - el_deg) ** 2) <= radius_deg**2
    mask.blocked[near] = blocked
    mask.source = "custom"


# -- storage -------------------------------------------------------------------

def body_mask_to_dict(mask: BodyMask) -> dict:
    """{"source", "mount_m": [x, y, z], "bits": base64 of numpy.packbits(blocked, row-major)}."""
    bits = np.packbits(mask.blocked.ravel())
    return {"source": mask.source, "mount_m": [float(v) for v in mask.mount_m],
            "bits": base64.b64encode(bits.tobytes()).decode("ascii")}


def body_mask_from_dict(data: dict) -> BodyMask:
    """The inverse of body_mask_to_dict (call body_mask_dict_errors first)."""
    raw = np.frombuffer(base64.b64decode(data["bits"]), dtype=np.uint8)
    blocked = np.unpackbits(raw)[: N_EL * N_AZ].astype(bool).reshape(N_EL, N_AZ)
    x, y, z = (float(v) for v in data["mount_m"])
    return BodyMask(str(data["source"]), (x, y, z), blocked)


def body_mask_dict_errors(data: object, prefix: str) -> list[str]:
    """Every problem with a "body_mask" dict, each starting with prefix; [] when it is valid."""
    if not isinstance(data, dict):
        return [f"{prefix}: body_mask is not an object"]
    errors = []
    if not isinstance(data.get("source"), str):
        errors.append(f"{prefix}: body_mask.source must be text")
    mount = data.get("mount_m")
    if not (isinstance(mount, list) and len(mount) == 3
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in mount)):
        errors.append(f"{prefix}: body_mask.mount_m must be 3 numbers")
    bits = data.get("bits")
    try:
        raw = base64.b64decode(bits, validate=True) if isinstance(bits, str) else None
    except (ValueError, TypeError):
        raw = None
    if raw is None or len(raw) != (N_EL * N_AZ + 7) // 8:
        errors.append(f"{prefix}: body_mask.bits must be {N_EL} x {N_AZ} bits in base64")
    return errors


# -- import --------------------------------------------------------------------

class BodyMaskImportError(ValueError):
    """A body-mask file that can't be used; the message names the line and the problem."""


def parse_csv_mask(text: str, source: str) -> BodyMask:
    """Boxes, one per line: az_min_deg,az_max_deg,el_min_deg,el_max_deg in the body frame, azimuth
    running clockwise from az_min to az_max (350,10 wraps through the nose), every grid point inside
    a box blocked. Blank lines and anything after # are ignored."""
    mask = BodyMask(source)
    for number, line in enumerate(text.splitlines(), start=1):
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        parts = [p.strip() for p in body.split(",")]
        if len(parts) != 4:
            raise BodyMaskImportError(f"line {number}: needs 4 numbers (az_min, az_max, el_min, el_max)")
        try:
            az_min, az_max, el_min, el_max = (float(p) for p in parts)
        except ValueError:
            raise BodyMaskImportError(f"line {number}: {body!r} is not 4 numbers") from None
        for value in (az_min, az_max):
            if not 0.0 <= value <= 360.0:
                raise BodyMaskImportError(f"line {number}: azimuth {value:g} is out of 0..360")
        for value in (el_min, el_max):
            if not -90.0 <= value <= 90.0:
                raise BodyMaskImportError(f"line {number}: elevation {value:g} is out of -90..90")
        if el_min > el_max:
            raise BodyMaskImportError(f"line {number}: el_min {el_min:g} is above el_max {el_max:g}")
        span = (az_max - az_min) % 360.0
        in_az = ((_AZ - az_min) % 360.0) <= span
        mask.blocked |= in_az & (_EL >= el_min) & (_EL <= el_max)
    return mask


def _grid_vectors() -> np.ndarray:
    """Unit vectors [181, 360, 3] of every grid point in our body frame (x fwd, y right, z up)."""
    az = np.radians(np.broadcast_to(_AZ, (N_EL, N_AZ)))
    el = np.radians(np.broadcast_to(_EL, (N_EL, N_AZ)))
    return np.stack([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)], axis=-1)


def _inside_polygon(px: np.ndarray, py: np.ndarray, poly: np.ndarray) -> np.ndarray:
    """Even-odd ray-casting point-in-polygon for arrays of points against one polygon [n, 2]."""
    inside = np.zeros(px.shape, dtype=bool)
    x0, y0 = poly[-1]
    for x1, y1 in poly:
        crosses = ((y1 > py) != (y0 > py)) & (px < (x0 - x1) * (py - y1) / np.where(y0 != y1, y0 - y1, 1e-12) + x1)
        inside ^= crosses
        x0, y0 = x1, y1
    return inside


def parse_bmsk(text: str, source: str) -> BodyMask:
    """STK body mask: "Begin Exclusion"/"Begin Inclusion" blocks, each with LocalZ and LocalX (in STK's
    body frame: x forward, y right, z DOWN), NumAzElPairs and an AzElPairs polygon in that block's
    local az/el (local azimuth from LocalX toward LocalY = LocalZ x LocalX, elevation positive toward
    LocalZ). Every grid point is turned into each block's local frame and tested against the polygon
    (unwrapped across 360, tested at az and az +/- 360); blocks apply in file order, Exclusion setting
    points and Inclusion clearing them."""
    mask = BodyMask(source)
    ours = _grid_vectors()
    stk = ours * np.array([1.0, 1.0, -1.0])  # our z up -> STK z down
    lines = text.splitlines()
    i = 0

    def need(cond, message):
        if not cond:
            raise BodyMaskImportError(f"line {min(i + 1, len(lines))}: {message}")

    while i < len(lines):
        words = lines[i].split()
        if len(words) == 2 and words[0] == "Begin" and words[1] in ("Exclusion", "Inclusion"):
            kind = words[1]
            local_z = local_x = None
            pairs = []
            i += 1
            while True:
                need(i < len(lines), f"end of file inside a {kind} block (no End)")
                w = lines[i].split()
                if not w:
                    i += 1
                    continue
                if w[0] == "LocalZ" and len(w) == 4:
                    local_z = np.array([float(v) for v in w[1:]])
                elif w[0] == "LocalX" and len(w) == 4:
                    local_x = np.array([float(v) for v in w[1:]])
                elif w[0] == "NumAzElPairs":
                    pass
                elif w[:2] == ["Begin", "AzElPairs"]:
                    i += 1
                    while True:
                        need(i < len(lines), "end of file inside AzElPairs (no End)")
                        w = lines[i].split()
                        if w == ["End"]:
                            break
                        need(len(w) == 2 and all(re.fullmatch(r"[-+0-9.eE]+", v) for v in w),
                             f"expected 'azimuth elevation', got {lines[i].strip()!r}")
                        pairs.append((float(w[0]), float(w[1])))
                        i += 1
                elif w == ["End"]:
                    break
                i += 1
            need(local_z is not None and local_x is not None, f"{kind} block without LocalZ and LocalX")
            need(len(pairs) >= 3, f"{kind} block with fewer than 3 AzElPairs")
            z = local_z / np.linalg.norm(local_z)
            x = local_x - np.dot(local_x, z) * z
            need(np.linalg.norm(x) > 1e-9, "LocalX is parallel to LocalZ")
            x /= np.linalg.norm(x)
            y = np.cross(z, x)
            laz = np.degrees(np.arctan2(stk @ y, stk @ x)) % 360.0
            lel = np.degrees(np.arcsin(np.clip(stk @ z, -1.0, 1.0)))
            poly = np.array(pairs)
            poly[:, 0] = np.degrees(np.unwrap(np.radians(poly[:, 0])))
            inside = np.zeros(laz.shape, dtype=bool)
            for shift in (-360.0, 0.0, 360.0):
                inside |= _inside_polygon(laz + shift, lel, poly)
            if kind == "Exclusion":
                mask.blocked |= inside
            else:
                mask.blocked &= ~inside
        i += 1
    return mask


def _rot(axis: int, deg: float) -> np.ndarray:
    """Right-handed rotation about x (0), y (1) or z (2) by deg degrees."""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    m = np.eye(3)
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    m[i, i], m[i, j], m[j, i], m[j, j] = c, -s, s, c
    return m


def model_triangles_body(model: dict) -> np.ndarray:
    """The model's triangles [N, 3, 3] in the body frame (x forward, y right, z up). It reads the .ac
    (fgcore.platform_models.ac3d.read_ac_triangles, FlightGear frame), applies the wrapper <offsets> as
    the viewer does (rotation rotZ(heading) . rotX(roll) . rotY(pitch), then the x/y/z translation,
    viewer3d/src/geometry.h modelOffsets), then turns x aft into x forward."""
    from fgcore.platform_models.ac3d import read_ac_triangles

    tris = read_ac_triangles(model["path"])
    o = model.get("offsets") or {}
    rot = _rot(2, o.get("heading_deg", 0.0)) @ _rot(0, o.get("roll_deg", 0.0)) @ _rot(1, o.get("pitch_deg", 0.0))
    moved = tris @ rot.T + np.array([o.get("x_m", 0.0), o.get("y_m", 0.0), o.get("z_m", 0.0)])
    return moved * np.array([-1.0, 1.0, 1.0])


def generate_from_triangles(triangles: np.ndarray, mount_m, ignore_within_m: float = 0.5, progress=None) -> BodyMask:
    """A body mask by casting rays from mount_m through every grid point that a triangle can cover.
    Triangles with any vertex within ignore_within_m of the mount are skipped (the antenna's own
    housing). For the rest, the corners' azimuth/elevation give a bounding box on the grid (all
    azimuths when the box spans more than 180 degrees of azimuth or a ray straight up or down hits
    the triangle, then elevation runs to that pole). Every (triangle, grid point) pair in those boxes
    is built as flat arrays and tested with a vectorised Moller-Trumbore ray/triangle intersection, in
    groups of 500 triangles (split further to bound memory), so cost follows covered area and the
    Python loop runs per group, not per triangle. progress(done, total) after every group."""
    mount = np.asarray(mount_m, dtype=np.float64)
    tris = np.asarray(triangles, dtype=np.float64).reshape(-1, 3, 3) - mount
    total = len(tris)
    vectors = _grid_vectors()
    blocked = np.zeros((N_EL, N_AZ), dtype=bool)
    dist = np.linalg.norm(tris, axis=2)  # [N, 3] corner distances
    keep = dist.min(axis=1) >= ignore_within_m
    tris, dist = tris[keep], dist[keep]
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    # Corner azimuth/elevation (degrees) and the grid box of every triangle, all as arrays.
    az = np.degrees(np.arctan2(tris[:, :, 1], tris[:, :, 0])) % 360.0
    el = np.degrees(np.arcsin(np.clip(tris[:, :, 2] / dist, -1.0, 1.0)))
    el_lo, el_hi = el.min(axis=1) - 1.0, el.max(axis=1) + 1.0
    all_az = np.zeros(len(tris), dtype=bool)
    for pole, sign in ((np.array([0.0, 0.0, 1.0]), 1), (np.array([0.0, 0.0, -1.0]), -1)):
        hit = _rays_hit(np.broadcast_to(pole, a.shape), a, b, c)
        all_az |= hit
        if sign > 0:
            el_hi = np.where(hit, 90.0, el_hi)
        else:
            el_lo = np.where(hit, -90.0, el_lo)
    s = np.sort(az, axis=1)
    gaps = np.diff(np.concatenate([s, s[:, :1] + 360.0], axis=1), axis=1)
    big = np.argmax(gaps, axis=1)
    start = s[np.arange(len(s)), (big + 1) % 3]  # the box starts after the largest empty gap
    span = 360.0 - gaps.max(axis=1)
    all_az |= span > 180.0
    col0 = np.floor(start - 1.0).astype(int)
    ncols = np.where(all_az, N_AZ, np.minimum(np.ceil(span + 2.0).astype(int) + 1, N_AZ))
    col0 = np.where(all_az, 0, col0)
    row0 = np.maximum(np.floor(el_lo).astype(int), -90) + 90
    nrows = np.minimum(np.ceil(el_hi).astype(int), 90) + 90 - row0 + 1
    counts = np.maximum(nrows, 0) * ncols
    done = total - len(tris)  # skipped triangles count as done
    budget = 1_000_000  # candidate pairs per numpy batch
    for g in range(0, len(tris), 500):
        sel = np.arange(g, min(g + 500, len(tris)))
        ends = np.cumsum(counts[sel])
        lo = 0
        while lo < len(sel):
            base = ends[lo - 1] if lo else 0
            hi = max(int(np.searchsorted(ends, base + budget, side="right")), lo + 1)
            part = sel[lo:hi]
            lo = hi
            cnt = counts[part]
            if cnt.sum() == 0:
                continue
            owner = np.repeat(part, cnt)
            k = np.arange(len(owner)) - np.repeat(np.cumsum(cnt) - cnt, cnt)
            nc = ncols[owner]
            rows = row0[owner] + k // nc
            cols = (col0[owner] + k % nc) % N_AZ
            ok = _rays_hit(vectors[rows, cols], a[owner], b[owner], c[owner])
            blocked[rows[ok], cols[ok]] = True
        done += len(sel)
        if progress is not None:
            progress(done, total)
    if progress is not None and (total == 0 or done != total):
        progress(total, total)
    return BodyMask("model", tuple(float(v) for v in mount), blocked)


def _rays_hit(dirs: np.ndarray, a, b, c) -> np.ndarray:
    """Moller-Trumbore, row by row: whether the ray from the origin along dirs[i] [M, 3] hits triangle
    (a[i], b[i], c[i]) in front of the origin. a, b, c are [M, 3] (or one [3] triangle for all rays)."""
    e1, e2 = b - a, c - a
    p = np.cross(dirs, e2)
    det = np.einsum("...i,...i->...", p, e1)
    ok = np.abs(det) > 1e-12
    inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
    s = -a
    u = np.einsum("...i,...i->...", p, s) * inv
    q = np.cross(s, e1)
    v = np.einsum("...i,...i->...", dirs, q) * inv
    t = np.einsum("...i,...i->...", q, e2) * inv
    return ok & (u >= 0.0) & (v >= 0.0) & (u + v <= 1.0) & (t > 0.0)
