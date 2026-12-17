"""The Earth model every line-of-sight calculation shares: the mean radius, the 4/3 effective radius
(standard-atmosphere refraction), how far a point drops below the observer's tangent plane, and the
elevation angle between two heights. Moved here from engine.py (E3) so terrain_mask.py and engine.py
can both use it without importing each other; engine.py re-exports the same names."""

import math

# The mean Earth radius (great-circle positions, the viewer's fragment height) and the 4/3 effective
# radius (radio/optical rays bend slightly around the Earth under a standard atmosphere).
EARTH_RADIUS_M = 6371000.0
EFFECTIVE_EARTH_RADIUS_M = EARTH_RADIUS_M * 4.0 / 3.0


def curvature_drop_m(range_m: float) -> float:
    """How far a point at this horizontal range lies below the observer's flat tangent plane on the
    4/3 effective Earth: range^2 / (2 R_eff)."""
    return (range_m**2) / (2 * EFFECTIVE_EARTH_RADIUS_M)


def elevation_angle_deg(observer_height_m: float, target_height_m: float, range_m: float) -> float:
    """Elevation angle from observer to target, curvature- and refraction-corrected: the target is
    lowered by curvature_drop_m, then atan2(height difference, range). 0 = level, positive = above the
    horizon. A zero or negative range gives 90."""
    if range_m <= 0:
        return 90.0
    height_diff = (target_height_m - curvature_drop_m(range_m)) - observer_height_m
    return math.degrees(math.atan2(height_diff, range_m))
