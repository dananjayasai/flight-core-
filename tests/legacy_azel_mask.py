"""FROZEN COPY of fgcore/los/engine.py as it was before E3 (2-degree, 0.5 km, 50 km AzElMask), kept only so
tests/e3_regression_report.py can compare the old engine with the new horizon tables. Never import it from fgcore."""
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
    """A precomputed horizon profile for one fixed ground-based emitter.

    For each of AZIMUTH_STEP_DEG-spaced azimuths it stores a profile: the
    running maximum terrain elevation angle seen from the antenna at every
    RANGE_STEP_KM step out to MAX_MASK_RANGE_KM. A target is visible when
    its own elevation angle is at least the profile value for the terrain
    strictly closer than the target, so a near target in front of a far
    ridge is not hidden by that ridge.

    Terrain samples with no elevation data count as sea level (0 m), the
    same assumption check_access_straight_line makes. That gives a real
    curvature-corrected horizon everywhere: with no terrain at all, the
    profile is the smooth-earth horizon, so a radar on a mast or hill can
    see a target below its own height until the Earth's curvature hides
    it. Beyond MAX_MASK_RANGE_KM the profile is extended with sea-level
    terrain analytically (see _sea_level_beyond_mask_deg).

    Built once per emitter placement or edit; required_elevation_deg is a
    cheap lookup done on every access check against a moving target."""

    def __init__(self, lat: float, lon: float, height_m: float, elevation_grid: ElevationGrid):
        self.lat = lat
        self.lon = lon
        self.height_m = height_m
        self._num_azimuths = int(round(360.0 / AZIMUTH_STEP_DEG))
        self._num_ranges = int(round(MAX_MASK_RANGE_KM / RANGE_STEP_KM))
        # has_terrain keeps its old meaning: real elevation data exists at
        # the emitter itself. Without it every azimuth sees the same
        # sea-level profile, so it is computed once and shared.
        self.has_terrain = elevation_grid.has_coverage(lat, lon)
        if self.has_terrain:
            self._profiles = [
                self._build_profile(elevation_grid, i * AZIMUTH_STEP_DEG) for i in range(self._num_azimuths)
            ]
        else:
            sea_level_profile = self._build_profile(None, 0.0)
            self._profiles = [sea_level_profile] * self._num_azimuths

    def _build_profile(self, elevation_grid: ElevationGrid | None, azimuth_deg: float) -> list[float]:
        """Walks one azimuth outward in RANGE_STEP_KM steps. Entry k holds
        the highest terrain elevation angle among the samples at ranges
        (1..k+1) * RANGE_STEP_KM. elevation_grid=None means sea level
        everywhere (the shared no-terrain profile)."""
        profile: list[float] = []
        running_max = -90.0
        for k in range(self._num_ranges):
            range_km = (k + 1) * RANGE_STEP_KM
            terrain_height_m = 0.0
            if elevation_grid is not None:
                sample_lat, sample_lon = destination_point_deg(self.lat, self.lon, azimuth_deg, range_km)
                if elevation_grid.has_coverage(sample_lat, sample_lon):
                    terrain_height_m = elevation_grid.height_m(sample_lat, sample_lon)
            angle = elevation_angle_deg(self.height_m, terrain_height_m, range_km * 1000.0)
            if angle > running_max:
                running_max = angle
            profile.append(running_max)
        return profile

    def _profile_value(self, profile: list[float], range_km: float) -> float:
        """The profile entry covering every sample strictly closer than
        range_km. A sample exactly at the target's range doesn't count
        (the 1e-9 keeps 1.0 km / 0.5 km from rounding up to 3 samples).
        No sample closer than the target means nothing can block it:
        -90 degrees."""
        count = math.ceil(range_km / RANGE_STEP_KM - 1e-9) - 1
        count = max(0, min(len(profile), count))
        return -90.0 if count == 0 else profile[count - 1]

    def _sea_level_beyond_mask_deg(self, range_km: float) -> float:
        """Highest elevation angle of sea-level ground between
        MAX_MASK_RANGE_KM and range_km. Along a smooth earth the angle to
        sea level rises until the antenna's own horizon distance
        sqrt(2 * R_eff * h) and falls after it, so the maximum over the
        interval is at that distance clamped into the interval."""
        horizon_m = math.sqrt(2.0 * _EFFECTIVE_EARTH_RADIUS_M * max(self.height_m, 0.0))
        start_m = MAX_MASK_RANGE_KM * 1000.0
        end_m = range_km * 1000.0
        distance_m = min(max(horizon_m, start_m), end_m)
        return elevation_angle_deg(self.height_m, 0.0, distance_m)

    def horizon_profile(self) -> list[tuple[float, float]]:
        """[(azimuth_deg, elevation_deg), ...] every AZIMUTH_STEP_DEG from
        0: the highest terrain elevation angle seen in that direction out
        to MAX_MASK_RANGE_KM, which is the last entry of each stored
        profile (no new terrain sampling). This is the classic Az-El
        mask the Properties window's AzElMask page draws;
        required_elevation_deg is the range-dependent form line of sight
        checks against."""
        return [(i * AZIMUTH_STEP_DEG, profile[-1]) for i, profile in enumerate(self._profiles)]

    def required_elevation_deg(self, azimuth_deg: float, range_km: float) -> float:
        """Minimum elevation angle a target at this azimuth and horizontal
        range needs to be visible. Linearly interpolated between the two
        nearest sampled azimuths; past MAX_MASK_RANGE_KM it is also at
        least the sea-level horizon beyond the stored profile."""
        pos = (azimuth_deg % 360.0) / AZIMUTH_STEP_DEG
        i0 = int(pos) % self._num_azimuths
        i1 = (i0 + 1) % self._num_azimuths
        t = pos - int(pos)
        a0 = self._profile_value(self._profiles[i0], range_km)
        a1 = self._profile_value(self._profiles[i1], range_km)
        required = a0 + t * (a1 - a0)
        if range_km > MAX_MASK_RANGE_KM:
            required = max(required, self._sea_level_beyond_mask_deg(range_km))
        return required


def check_access_from_mask(mask: AzElMask, target_lat: float, target_lon: float, target_height_m: float) -> AccessReading:
    """Access from a fixed ground emitter (mask.lat/lon/height_m) to a
    moving target - a cheap lookup against the precomputed mask, no
    terrain sampling at check time at all."""
    range_km = haversine_distance_km(mask.lat, mask.lon, target_lat, target_lon)
    azimuth = initial_bearing_deg(mask.lat, mask.lon, target_lat, target_lon)
    actual_elevation = elevation_angle_deg(mask.height_m, target_height_m, range_km * 1000.0)
    required_elevation = mask.required_elevation_deg(azimuth, range_km)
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
