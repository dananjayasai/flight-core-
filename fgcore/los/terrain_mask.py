"""Horizon tables (E3 spec section 3): for one fixed antenna, the highest terrain elevation angle seen
so far along each of 720 bearings (every 0.5 degree), sampled from the antenna out to the radio horizon
of a 20 km-high target, plus the sample index where that maximum was set (the ridge).

How a table is built (build_horizon_table): the sample ranges start at the DTED post spacing at the
site and grow so that, far out, samples along a bearing are as far apart as neighbouring bearings are
across (step = max(post, r x 0.5 deg in radians)). Every (bearing, range) point is placed with the
great-circle direct formula, all terrain heights are read in one vectorised call per chunk of bearings,
each sample's elevation angle uses the 4/3-Earth formula, and numpy's running maximum along each row
gives the table. Rows never decrease, which lets cut_range_m binary-search them.

How it is read: required_elevation_deg (the angle a target needs; blends two bearings), ridge_point
(where the blocking terrain is; nearer bearing) and cut_range_m (where a ray at an elevation meets
terrain; nearer bearing). The viewer (viewer3d/src/masks.cpp) reads the same .fcmask file and uses the
same rules."""

import bisect
import math
from dataclasses import dataclass, field

import numpy as np

from fgcore.los.earth_model import EARTH_RADIUS_M, EFFECTIVE_EARTH_RADIUS_M, elevation_angle_deg
from fgcore.mapping.geo import destination_point_deg

N_AZ = 720
AZ_STEP_DEG = 360.0 / N_AZ
TARGET_CEILING_M = 20000.0
DEFAULT_POST_M = 90.0
MIN_POST_M = 10.0
_STEP_ANGLE_RAD = math.radians(AZ_STEP_DEG)
# Mean radius in km, as fgcore.mapping.geo uses for every great-circle formula.
_EARTH_RADIUS_KM = EARTH_RADIUS_M / 1000.0


@dataclass
class HorizonTable:
    """One antenna's table. height_m is the antenna height above MSL (ground + mast). ranges_m:
    strictly increasing horizontal sample ranges. angles_deg[i, k]: highest terrain elevation angle
    among samples 0..k on bearing i x 0.5 deg (never decreasing along k). ridge[i, k]: the sample index
    where that maximum was first reached. _ranges_list mirrors ranges_m for fast bisect lookups."""
    lat: float
    lon: float
    height_m: float
    ranges_m: np.ndarray
    angles_deg: np.ndarray
    ridge: np.ndarray
    _ranges_list: list = field(default_factory=list, repr=False, compare=False)

    def __post_init__(self):
        if not self._ranges_list:
            self._ranges_list = self.ranges_m.tolist()

    @property
    def n_range(self) -> int:
        return int(self.ranges_m.size)


def mask_range_m(height_m: float) -> float:
    """The radio-horizon limit for a target at TARGET_CEILING_M seen from an antenna height_m above
    MSL (floored at 0): sqrt(2 R_eff h) + sqrt(2 R_eff 20000). No such target is visible farther out,
    so a table this long holds every access the antenna can have."""
    return math.sqrt(2.0 * EFFECTIVE_EARTH_RADIUS_M * max(height_m, 0.0)) + math.sqrt(
        2.0 * EFFECTIVE_EARTH_RADIUS_M * TARGET_CEILING_M)


def sample_ranges_m(post_m: float, max_range_m: float) -> np.ndarray:
    """Sample ranges from post_m outward, each step max(post_m, r x 0.5 deg in radians), with
    max_range_m as the last sample."""
    ranges = []
    r = post_m
    while r < max_range_m:
        ranges.append(r)
        r += max(post_m, r * _STEP_ANGLE_RAD)
    ranges.append(max_range_m)
    return np.asarray(ranges, dtype=np.float64)


def destination_points(lat: float, lon: float, bearings_deg: np.ndarray, ranges_m: np.ndarray):
    """(lats, lons), each [len(bearings), len(ranges)]: the great-circle direct formula of
    fgcore.mapping.geo.destination_point_deg, broadcast over every bearing and range."""
    phi1 = math.radians(lat)
    lam1 = math.radians(lon)
    theta = np.radians(np.asarray(bearings_deg, dtype=np.float64))[:, None]
    delta = (np.asarray(ranges_m, dtype=np.float64) / 1000.0 / _EARTH_RADIUS_KM)[None, :]
    sin_phi2 = math.sin(phi1) * np.cos(delta) + math.cos(phi1) * np.sin(delta) * np.cos(theta)
    phi2 = np.arcsin(np.clip(sin_phi2, -1.0, 1.0))
    lam2 = lam1 + np.arctan2(np.sin(theta) * np.sin(delta) * math.cos(phi1), np.cos(delta) - math.sin(phi1) * sin_phi2)
    lons = (np.degrees(lam2) + 540.0) % 360.0 - 180.0
    return np.degrees(phi2), lons


def build_horizon_table(lat: float, lon: float, height_m: float, terrain, chunk: int = 60, pause=None) -> HorizonTable:
    """Builds the table for an antenna at lat/lon, height_m above MSL. terrain: anything with
    heights_m(lats, lons) and post_spacing_m(lat, lon) (TerrainLibrary, ElevationGrid), or None for sea
    level everywhere. Bearings are done chunk at a time; pause(), when given, is called between chunks
    (the builder passes time.sleep(0) so the GUI thread gets the GIL)."""
    post = terrain.post_spacing_m(lat, lon) if terrain is not None else None
    post = max(MIN_POST_M, post if post else DEFAULT_POST_M)
    ranges = sample_ranges_m(post, mask_range_m(height_m))
    n_range = ranges.size
    drop = ranges**2 / (2.0 * EFFECTIVE_EARTH_RADIUS_M)
    index = np.arange(n_range)
    angles = np.empty((N_AZ, n_range), dtype=np.float32)
    ridge = np.empty((N_AZ, n_range), dtype=np.uint16)
    for start in range(0, N_AZ, chunk):
        stop = min(start + chunk, N_AZ)
        bearings = np.arange(start, stop) * AZ_STEP_DEG
        lats, lons = destination_points(lat, lon, bearings, ranges)
        heights = terrain.heights_m(lats, lons) if terrain is not None else np.zeros(lats.shape)
        elev = np.degrees(np.arctan2(heights - drop[None, :] - height_m, ranges[None, :]))
        running = np.maximum.accumulate(elev, axis=1)
        # A sample sets a new maximum when it is above the running maximum just before it.
        before = np.concatenate([np.full((elev.shape[0], 1), -np.inf), running[:, :-1]], axis=1)
        ridge_idx = np.maximum.accumulate(np.where(elev > before, index[None, :], 0), axis=1)
        angles[start:stop] = running
        ridge[start:stop] = ridge_idx
        if pause is not None:
            pause()
    return HorizonTable(lat, lon, height_m, ranges, angles, ridge)


def _closer_count(table: HorizonTable, range_m: float) -> int:
    """How many samples lie strictly closer than range_m (1 mm tolerance, so a target exactly on a
    sample's range doesn't count that sample)."""
    return bisect.bisect_left(table._ranges_list, range_m - 1e-3)


def _sea_level_beyond_deg(table: HorizonTable, range_m: float) -> float:
    """Highest elevation angle of sea-level ground between the table's last sample and range_m: the
    smooth-earth angle peaks at the antenna's horizon distance sqrt(2 R_eff h), clamped into the gap."""
    horizon_m = math.sqrt(2.0 * EFFECTIVE_EARTH_RADIUS_M * max(table.height_m, 0.0))
    distance_m = min(max(horizon_m, float(table.ranges_m[-1])), range_m)
    return elevation_angle_deg(table.height_m, 0.0, distance_m)


def required_elevation_deg(table: HorizonTable, az_deg: float, range_m: float) -> float:
    """The minimum elevation angle a target at this bearing and horizontal range needs to be seen:
    the running maximum over samples strictly closer than the target, blended linearly between the
    two nearest bearings; -90 when no sample is closer; past the last sample also at least the
    sea-level horizon beyond it."""
    pos = (az_deg % 360.0) / AZ_STEP_DEG
    i0 = int(pos) % N_AZ
    i1 = (i0 + 1) % N_AZ
    t = pos - int(pos)
    count = _closer_count(table, range_m)
    if count == 0:
        required = -90.0
    else:
        a0 = float(table.angles_deg[i0, count - 1])
        a1 = float(table.angles_deg[i1, count - 1])
        required = a0 + t * (a1 - a0)
    if range_m > table.ranges_m[-1]:
        required = max(required, _sea_level_beyond_deg(table, range_m))
    return required


def _nearer_bearing(az_deg: float) -> int:
    """Index of the table bearing nearest az_deg."""
    return int(round((az_deg % 360.0) / AZ_STEP_DEG)) % N_AZ


def height_along(height_m: float, range_m: float, el_deg: float) -> float:
    """Height above MSL of the point at horizontal range_m on a ray leaving height_m at el_deg: the
    inverse of elevation_angle_deg, h + r tan(e) + r^2 / (2 R_eff)."""
    return height_m + range_m * math.tan(math.radians(el_deg)) + range_m**2 / (2.0 * EFFECTIVE_EARTH_RADIUS_M)


def ridge_point(table: HorizonTable, az_deg: float, range_m: float) -> tuple[float, float, float] | None:
    """(lat, lon, height_m) of the terrain sample that sets the required elevation for a target at
    this bearing and range, on the nearer bearing; None when no sample is closer than the target."""
    count = _closer_count(table, range_m)
    if count == 0:
        return None
    i = _nearer_bearing(az_deg)
    k = int(table.ridge[i, count - 1])
    r = float(table.ranges_m[k])
    e = float(table.angles_deg[i, k])
    lat, lon = destination_point_deg(table.lat, table.lon, i * AZ_STEP_DEG, r / 1000.0)
    return lat, lon, height_along(table.height_m, r, e)


def cut_range_m(table: HorizonTable, az_deg: float, el_deg: float) -> float:
    """Horizontal range where a ray from the antenna at this bearing (nearer table bearing) and
    elevation first meets terrain: the first sample whose running maximum is at least el_deg (a
    binary search, since rows never decrease); infinity when it clears every sample."""
    row = table.angles_deg[_nearer_bearing(az_deg)]
    k = int(np.searchsorted(row, el_deg, side="left"))
    return math.inf if k >= row.size else float(table.ranges_m[k])
