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

from fgcore.los.elevation_grid import ElevationGrid
from fgcore.mapping.geo import destination_point_deg, haversine_distance_km, initial_bearing_deg

# 4/3 effective-Earth-radius model: the standard correction for how a
# radio/optical ray bends slightly around the Earth's curvature under a
# standard atmosphere - universally used in real-world RF/radar line-of-
# sight work, not a bare geometric-only (straight-ray) model. Matters at
# the multi-km ranges these emitters actually operate over; negligible at
# short range.
_EARTH_RADIUS_M = 6371000.0
_EFFECTIVE_EARTH_RADIUS_M = _EARTH_RADIUS_M * 4.0 / 3.0

# Az-El mask sampling density - a tradeoff between horizon-profile
# smoothness and how long precomputing one emitter's mask takes (done
# once per placement/move, not per tick, so this can afford to be fairly
# fine without becoming a live-tick cost).
AZIMUTH_STEP_DEG = 2.0
RANGE_STEP_KM = 0.5
# Real terrain (today) only covers a small Delhi validation patch anyway
# (~78km across) - capping the mask's own ray length here is just a sane
# bound, not a real limitation until full-India terrain exists.
MAX_MASK_RANGE_KM = 50.0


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


def curvature_drop_m(range_m: float) -> float:
    """How far a point at this range drops below a perfectly flat plane
    tangent to the observer, once the Earth's curvature (adjusted for
    standard-atmosphere refraction via the 4/3-Earth-radius model above)
    is accounted for."""
    return (range_m**2) / (2 * _EFFECTIVE_EARTH_RADIUS_M)


def elevation_angle_deg(observer_height_m: float, target_height_m: float, range_m: float) -> float:
    """Elevation angle from observer to target, curvature/refraction-
    corrected via curvature_drop_m: 0 = level with the observer, positive
    = above the horizon, negative = below."""
    if range_m <= 0:
        return 90.0
    height_diff = (target_height_m - curvature_drop_m(range_m)) - observer_height_m
    return math.degrees(math.atan2(height_diff, range_m))


class AzElMask:
    """A precomputed horizon mask for one fixed ground-based emitter: the
    minimum elevation angle terrain allows at each of AZIMUTH_STEP_DEG-
    spaced azimuths - built once per emitter placement/move, looked up
    cheaply (required_elevation_deg) on every subsequent access check
    against a moving target instead of re-walking terrain every time."""

    def __init__(self, lat: float, lon: float, height_m: float, elevation_grid: ElevationGrid):
        self.lat = lat
        self.lon = lon
        self.height_m = height_m
        self._num_samples = int(360.0 / AZIMUTH_STEP_DEG)
        self._required_elevation: list[float] = [0.0] * self._num_samples
        # No real terrain here at all (outside the current small validation
        # patch) - every lookup falls back to flat-earth (0 degrees
        # minimum, STK's own "simple mode") via the all-zeros array above,
        # rather than fabricating a mask from edge-clamped guesses.
        self.has_terrain = elevation_grid.has_coverage(lat, lon)
        if not self.has_terrain:
            return
        for i in range(self._num_samples):
            azimuth = i * AZIMUTH_STEP_DEG
            max_required = 0.0  # never less permissive than "must clear the local horizontal"
            range_km = RANGE_STEP_KM
            while range_km <= MAX_MASK_RANGE_KM:
                sample_lat, sample_lon = destination_point_deg(lat, lon, azimuth, range_km)
                if not elevation_grid.has_coverage(sample_lat, sample_lon):
                    break  # ran off the edge of real data - stop rather than extrapolate from a clamped guess
                terrain_height_m = elevation_grid.height_m(sample_lat, sample_lon)
                required = elevation_angle_deg(height_m, terrain_height_m, range_km * 1000.0)
                if required > max_required:
                    max_required = required
                range_km += RANGE_STEP_KM
            self._required_elevation[i] = max_required

    def required_elevation_deg(self, azimuth_deg: float) -> float:
        """Minimum elevation angle to be visible at this azimuth,
        linearly interpolated between the two nearest sampled azimuths -
        0.0 (flat-earth) if this mask has no real terrain data at all."""
        if not self.has_terrain:
            return 0.0
        pos = (azimuth_deg % 360.0) / AZIMUTH_STEP_DEG
        i0 = int(pos) % self._num_samples
        i1 = (i0 + 1) % self._num_samples
        t = pos - int(pos)
        return self._required_elevation[i0] + t * (self._required_elevation[i1] - self._required_elevation[i0])


def check_access_from_mask(mask: AzElMask, target_lat: float, target_lon: float, target_height_m: float) -> AccessReading:
    """Access from a fixed ground emitter (mask.lat/lon/height_m) to a
    moving target - a cheap lookup against the precomputed mask, no
    terrain sampling at check time at all."""
    range_km = haversine_distance_km(mask.lat, mask.lon, target_lat, target_lon)
    azimuth = initial_bearing_deg(mask.lat, mask.lon, target_lat, target_lon)
    actual_elevation = elevation_angle_deg(mask.height_m, target_height_m, range_km * 1000.0)
    required_elevation = mask.required_elevation_deg(azimuth)
    visible = actual_elevation >= required_elevation
    return AccessReading(
        visible=visible,
        elevation_deg=actual_elevation,
        azimuth_deg=azimuth,
        slant_range_km=_true_slant_range_km(range_km, mask.height_m, target_height_m),
        # The mask only ever tells us THAT terrain blocks somewhere along
        # this azimuth, not exactly where (that would need re-walking the
        # ray) - the target's own position is a reasonable, cheap stand-in
        # for "roughly where the blockage is," not a precise blocking
        # coordinate.
        blocking_point=None if visible else (target_lat, target_lon),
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
    curvature-corrected line connecting the two endpoints. Any sample with
    no real terrain data (true almost everywhere outside the one small
    Delhi validation patch today) is treated as sea-level (0m) rather than
    skipped, so the curvature-corrected comparison below naturally produces
    a real radio horizon everywhere, not just inside real terrain
    coverage - fixing a real, previously-shipped gap where a target outside
    the Delhi patch had no distance limit enforced at all. AzElMask's own
    no-terrain fallback is NOT touched here - it has a separate, different,
    pre-existing behavior (comparing curvature-corrected elevation against
    a flat 0 degree threshold effectively requires the target to be at or
    above the observer's own height, not just above ground level, which is
    a different and in some cases incorrect criterion from the flat-earth
    radio horizon this fix implements). That is a genuine pre-existing
    limitation of AzElMask, out of scope for this fix, and does not affect
    this branch's new RWR feature (which never calls
    check_access_from_mask - RWR only checks airborne-vs-airborne pairs via
    this straight-line function)."""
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
    steps = max(2, int(range_km / RANGE_STEP_KM))
    for i in range(1, steps):
        t = i / steps
        sample_lat = lat1 + (lat2 - lat1) * t
        sample_lon = lon1 + (lon2 - lon1) * t
        d_m = range_m * t
        if elevation_grid.has_coverage(sample_lat, sample_lon):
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
            )
    return AccessReading(
        visible=True, elevation_deg=elevation, azimuth_deg=azimuth,
        slant_range_km=_true_slant_range_km(range_km, height1_m, height2_m),
    )
