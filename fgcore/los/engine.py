"""Line-of-sight engine - Az-El horizon masks for ground/static/marine/
ship emitters (STK's own actual technique - see architecture.md's "How
STK actually does this") plus a straight-line terrain-profile check for
pairs where neither side is a fixed facility a mask could be built for
(airborne-to-airborne, or the SUT vs. an airborne emitter).

Reuses fgcore.mapping.geo's existing great-circle bearing/distance/
destination-point formulas rather than reimplementing them - this module
adds only the vertical (elevation-angle/terrain) side of the problem.
"""

import math
from dataclasses import dataclass

import numpy as np

from fgcore.los import terrain_mask
from fgcore.los.elevation_grid import ElevationGrid
from fgcore.los.layered_terrain import LayeredTerrain
from fgcore.mapping.geo import haversine_distance_km, initial_bearing_deg

# The Earth model (4/3 effective radius, curvature drop, elevation angle) lives in
# fgcore.los.earth_model; the old private names stay as aliases for existing callers.
from fgcore.los.earth_model import (  # noqa: F401 - re-exported: callers import these from engine
    EARTH_RADIUS_M as _EARTH_RADIUS_M, EFFECTIVE_EARTH_RADIUS_M as _EFFECTIVE_EARTH_RADIUS_M,
    EFFECTIVE_EARTH_RADIUS_M, curvature_drop_m, elevation_angle_deg,
)

# Step (km) between terrain samples along a straight-line path check (check_access_straight_line).
RANGE_STEP_KM = 0.5
EDIT_STEP_M = 7.0


def first_edit_block(lat1, lon1, height1_m, lat2, lon2, height2_m, terrain, range_m):
    """(t, lat, lon, height) of the first 7 m sample of edited ground that rises above the straight
    curvature-corrected line from point 1 to point 2, or None. A path that misses every edit tile's written box
    (terrain.crosses_written) returns None at once. Otherwise only parts of the path inside edited tiles
    are sampled (terrain.edit_spans), every span's samples (np.linspace over the span) joined into one
    vectorised read of edited posts only. Spans come in path order, so the first hit in the joined samples is
    the nearest one."""
    if not hasattr(terrain, "edit_spans") or not terrain.crosses_written(lat1, lon1, lat2, lon2):
        return None  # no edit wrote a post anywhere near the path, so no sample can have an edited height
    spans = terrain.edit_spans(lat1, lon1, lat2, lon2)
    if not spans:
        return None
    flat2 = height2_m - curvature_drop_m(range_m)
    ts = np.concatenate([np.linspace(t0, t1, max(2, int(math.ceil((t1 - t0) * range_m / EDIT_STEP_M)) + 1))
                         for t0, t1 in spans])
    la, lo = lat1 + (lat2 - lat1) * ts, lon1 + (lon2 - lon1) * ts
    h = terrain.edit_heights_m(la, lo)
    d = range_m * ts
    above = (h - d**2 / (2.0 * EFFECTIVE_EARTH_RADIUS_M)) > height1_m + (flat2 - height1_m) * ts
    hit = np.flatnonzero(above & (ts > 0) & (ts < 1))
    if hit.size:
        i = hit[0]
        return float(ts[i]), float(la[i]), float(lo[i]), float(h[i])
    return None


def _layered_candidates(lat1, lon1, height1_m, lat2, lon2, flattened_height2, range_m, steps, terrain):
    """(sample indices, heights) for check_access_straight_line over a LayeredTerrain. heights[i - 1] is the
    terrain height at sample i (t = i / steps), all read in one vectorised terrain.heights_m call; it gives
    what has_coverage-then-height_m gives point by point (the top layer's height, the base's 0 m where nothing
    covers). The indices, in ascending order, are the samples whose flattened height comes within 1 um of the
    line by numpy's arithmetic. The caller re-checks each with the scalar formula, so a rounding difference
    between numpy and Python (far below 1 um) can never change which sample blocks first."""
    ts = np.arange(1, steps) / steps
    heights = terrain.heights_m(lat1 + (lat2 - lat1) * ts, lon1 + (lon2 - lon1) * ts)
    flattened = heights - (range_m * ts) ** 2 / (2 * EFFECTIVE_EARTH_RADIUS_M)
    line = height1_m + (flattened_height2 - height1_m) * ts
    return (np.flatnonzero(flattened > line - 1e-6) + 1).tolist(), heights


@dataclass
class AccessReading:
    """Mirrors STK's own Azimuth-Elevation-Range (AER) access report shape
    (see architecture.md) - visible/occluded, the actual geometry, and
    (only when occluded) the point along the path where terrain blocks
    the line."""

    visible: bool
    elevation_deg: float
    azimuth_deg: float
    slant_range_km: float
    blocking_point: tuple[float, float] | None = None  # (lat, lon)
    blocking_height_m: float | None = None  # height above MSL of the blocking terrain, when known
    # Detection-probability layer (fgcore.los.detection) - None means no
    # detection configuration exists on one or both sides (this module
    # itself never sets this; it stays purely geometric - see
    # docs/superpowers/specs/2026-09-28-radar-detection-engine-design.md).
    # A real 0.0-1.0 value, including 0.0 for an occluded reading, means
    # a configuration DOES exist and a real result was computed.
    detection_probability: float | None = None


def _true_slant_range_km(horizontal_range_km: float, height1_m: float, height2_m: float) -> float:
    """True 3D (slant) distance between two points, given their horizontal
    great-circle separation and absolute heights - the Pythagorean
    combination of the horizontal and vertical legs. AccessReading.
    slant_range_km is documented to mirror STK's own Azimuth-Elevation-
    RANGE (AER) convention, where Range means the true 3D distance - the
    horizontal projection alone understates it whenever the two points
    have a real height difference, most severely when nearly directly
    overhead/underneath (small horizontal separation, large height
    difference), which is exactly the geometry this project's own
    detection/RWR range cutoffs need to get right."""
    vertical_km = (height2_m - height1_m) / 1000.0
    return math.hypot(horizontal_range_km, vertical_km)


class AzElMask:
    """An antenna's horizon mask, now a thin wrapper over a terrain_mask.HorizonTable (E3): 720
    bearings every 0.5 degree, out to the radio horizon of a 20 km target, sampled at DTED resolution
    near the site. The public methods are unchanged, so every caller keeps working.
    has_terrain: whether real elevation data covers the antenna's own site (summary text only)."""

    def __init__(self, lat: float, lon: float, height_m: float, elevation_grid=None, table=None):
        self.lat = lat
        self.lon = lon
        self.height_m = height_m
        self.has_terrain = bool(elevation_grid is not None and elevation_grid.has_coverage(lat, lon))
        self.table = table if table is not None else terrain_mask.build_horizon_table(lat, lon, height_m, elevation_grid)

    @classmethod
    def from_table(cls, table, has_terrain: bool) -> "AzElMask":
        """Wraps a table built elsewhere (the background builder or the disk cache)."""
        mask = cls.__new__(cls)
        mask.lat, mask.lon, mask.height_m = table.lat, table.lon, table.height_m
        mask.has_terrain = has_terrain
        mask.table = table
        return mask

    def horizon_profile(self) -> list[tuple[float, float]]:
        """[(azimuth_deg, elevation_deg), ...] every 0.5 degree from 0: the highest terrain elevation
        angle out to the table's last range (the last entry of each row), the classic Az-El mask the
        Properties page draws."""
        last = self.table.angles_deg[:, -1]
        return [(i * terrain_mask.AZ_STEP_DEG, float(last[i])) for i in range(terrain_mask.N_AZ)]

    def required_elevation_deg(self, azimuth_deg: float, range_km: float) -> float:
        """Minimum elevation angle a target at this azimuth and horizontal range (km) needs to be
        visible (terrain_mask.required_elevation_deg)."""
        return terrain_mask.required_elevation_deg(self.table, azimuth_deg, range_km * 1000.0)


def check_access_from_mask(mask: AzElMask, target_lat: float, target_lon: float, target_height_m: float) -> AccessReading:
    """Access from a fixed ground emitter (mask.lat/lon/height_m) to a
    moving target - a cheap lookup against the precomputed mask, no
    terrain sampling at check time at all."""
    range_km = haversine_distance_km(mask.lat, mask.lon, target_lat, target_lon)
    azimuth = initial_bearing_deg(mask.lat, mask.lon, target_lat, target_lon)
    actual_elevation = elevation_angle_deg(mask.height_m, target_height_m, range_km * 1000.0)
    required_elevation = mask.required_elevation_deg(azimuth, range_km)
    visible = actual_elevation >= required_elevation
    # The table's ridge index names the terrain sample that sets the required elevation, so a blocked
    # reading carries a real ridge point and height. Past the table's end, where it can be the smooth-earth
    # horizon that blocks, that is the row's last ridge.
    blocking = None
    blocking_height = None
    if not visible:
        ridge = terrain_mask.ridge_point(mask.table, azimuth, range_km * 1000.0)
        if ridge is not None:
            blocking, blocking_height = (ridge[0], ridge[1]), ridge[2]
        else:  # not reached with real numbers: no sample closer than the target means -90 required, so visible
            blocking = (target_lat, target_lon)
    return AccessReading(
        visible=visible,
        elevation_deg=actual_elevation,
        azimuth_deg=azimuth,
        slant_range_km=_true_slant_range_km(range_km, mask.height_m, target_height_m),
        blocking_point=blocking,
        blocking_height_m=blocking_height,
    )


def check_access_straight_line(
    lat1: float,
    lon1: float,
    height1_m: float,
    lat2: float,
    lon2: float,
    height2_m: float,
    elevation_grid: ElevationGrid,
) -> AccessReading:
    """Straight-line terrain-profile check for a pair where NEITHER side
    is a fixed facility a mask could be precomputed for (airborne-to-
    airborne, or the SUT vs. an airborne emitter) - samples terrain along
    the direct path and checks whether any sample rises above the
    curvature-corrected line connecting the two endpoints. Edited ground (E2) gets a finer 7 m pass
    (first_edit_block), so a thin edit between the 0.5 km samples still blocks. Any sample with
    no real terrain data (true almost everywhere outside the one small
    Delhi validation patch today) is treated as sea-level (0m) rather than
    skipped, so the curvature-corrected comparison below naturally produces
    a real radio horizon everywhere, not just inside real terrain
    coverage - fixing a real, previously-shipped gap where a target outside
    the Delhi patch had no distance limit enforced at all. AzElMask uses the same sea-level assumption for samples without
    terrain data, so a fixed facility and a moving pair agree about the
    radio horizon."""
    range_km = haversine_distance_km(lat1, lon1, lat2, lon2)
    azimuth = initial_bearing_deg(lat1, lon1, lat2, lon2)
    range_m = range_km * 1000.0
    elevation = elevation_angle_deg(height1_m, height2_m, range_m)
    if range_m <= 0:
        return AccessReading(
            visible=True, elevation_deg=elevation, azimuth_deg=azimuth,
            slant_range_km=_true_slant_range_km(range_km, height1_m, height2_m),
        )

    # Standard "flattened profile" technique: subtracting curvature_drop_m
    # (evaluated at each point's own distance from point 1) from every
    # real height turns the 3D great-circle problem into a plain 2D
    # straight-line-vs-profile comparison.
    flattened_height2 = height2_m - curvature_drop_m(range_m)
    edit_hit = first_edit_block(lat1, lon1, height1_m, lat2, lon2, height2_m, elevation_grid, range_m)  # E2
    steps = max(2, int(range_km / RANGE_STEP_KM))
    # E2: over a LayeredTerrain, a point-by-point read costs about 30 us a sample, so every sample's height is
    # read in one heights_m call and only the samples that may rise above the line are walked below.
    heights = None
    candidates = range(1, steps)
    if isinstance(elevation_grid, LayeredTerrain):
        candidates, heights = _layered_candidates(lat1, lon1, height1_m, lat2, lon2, flattened_height2, range_m,
                                                  steps, elevation_grid)
    for i in candidates:
        t = i / steps
        if edit_hit is not None and t > edit_hit[0]: break  # E2: the edited sample is nearer
        sample_lat = lat1 + (lat2 - lat1) * t
        sample_lon = lon1 + (lon2 - lon1) * t
        d_m = range_m * t
        if heights is not None:  # E2: the height read for sample i in the batch (heights_m = height_m per point)
            terrain_height_m = float(heights[i - 1])
        elif elevation_grid.has_coverage(sample_lat, sample_lon):
            terrain_height_m = elevation_grid.height_m(sample_lat, sample_lon)
        else:
            terrain_height_m = 0.0
        flattened_terrain_m = terrain_height_m - curvature_drop_m(d_m)
        line_height_m = height1_m + (flattened_height2 - height1_m) * t
        if flattened_terrain_m > line_height_m:
            return AccessReading(
                visible=False, elevation_deg=elevation, azimuth_deg=azimuth,
                slant_range_km=_true_slant_range_km(range_km, height1_m, height2_m),
                blocking_point=(sample_lat, sample_lon),
                blocking_height_m=terrain_height_m,
            )
    if edit_hit is not None:  # E2: the first edited sample above the line blocks it
        return AccessReading(visible=False, elevation_deg=elevation, azimuth_deg=azimuth,
                             slant_range_km=_true_slant_range_km(range_km, height1_m, height2_m),
                             blocking_point=(edit_hit[1], edit_hit[2]), blocking_height_m=edit_hit[3])
    return AccessReading(
        visible=True, elevation_deg=elevation, azimuth_deg=azimuth,
        slant_range_km=_true_slant_range_km(range_km, height1_m, height2_m),
    )
