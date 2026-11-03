"""Small great-circle math helpers shared by the map/autopilot 'Fly To'
feature, the Emitters/Patterns tabs' range/AOA and route-following math, and
anywhere else two lat/lon points need a bearing/distance/destination
computed between them.

All three functions below treat the Earth as a perfect sphere (not the more
accurate WGS84 ellipsoid) - standard formulas from the aviation/navigation
"great-circle" reference (e.g. Ed Williams' Aviation Formulary,
movable-type.co.uk/scripts/latlong.html), accurate to a few tenths of a
percent over the distances this app deals with (a few hundred km at most),
which is well within GPS/telemetry noise anyway. If you ever need
survey-grade precision, swap these for a proper ellipsoidal geodesic
library (e.g. Vincenty/Karney) - the call signatures here would stay the
same, only the internals change.

Every angle in/out of this module is in DEGREES, not radians - conversion
happens at the top/bottom of each function, so callers never need to think
about radians. Bearings/headings follow the standard aviation convention:
0-360 degrees, 0 = true north, increasing clockwise (90 = east, 180 =
south, 270 = west) - the same convention FlightGear's own heading-deg
property uses, which is why these compose directly with telemetry without
any extra conversion.
"""

import math

# phi (lat) / lambda (lon) below match the standard spherical-trig symbols
# used in every reference this module's formulas are drawn from - keeping
# the same variable names makes it possible to check this code line-by-line
# against those references later, instead of having to reverse-translate
# renamed variables first.


def initial_bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial great-circle bearing (0-360, 0 = true north, clockwise) from
    point 1 to point 2 - "which way do I need to point to start heading
    toward point 2 right now" (the bearing itself changes gradually along
    a great-circle route except due north/south/east/west legs, but for
    the short legs this app deals with - one waypoint or emitter route leg
    at a time - treating it as constant between dead-reckoning ticks is a
    fine approximation, same as advance_along_route in emitters.py already
    assumes).

    Worked example (used to double-check this formula before trusting it -
    re-run this if the formula is ever touched): starting at the equator
    (0,0) heading toward a point due east on the equator, e.g. (0, 10) -
    bearing should come out to exactly 90 (east). Starting at (0,0) toward
    (10, 0) (due north) should come out to exactly 0.
    """
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dlambda = math.radians(lon2 - lon1)
    # Standard formula: bearing = atan2(sin(Δλ)·cos(φ2), cos(φ1)·sin(φ2) −
    # sin(φ1)·cos(φ2)·cos(Δλ)). atan2 (not atan) so the result lands in the
    # correct quadrant (all 360 degrees, not just -90..+90) automatically.
    x = math.sin(dlambda) * math.cos(phi2)
    y = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlambda)
    # atan2 alone returns -180..+180; +360 then %360 folds the negative
    # half back into the standard 0..360 compass-bearing range.
    return (math.degrees(math.atan2(x, y)) + 360) % 360


_EARTH_RADIUS_KM = 6371.0  # mean Earth radius - the one constant every formula below shares.


def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle ("as the crow flies") distance between two points, in
    kilometers - this is what every "Range (km)"/"Distance Remaining"
    field in the Emitters/Patterns/Navigation panels ultimately comes from.

    Worked example: (0,0) to (0,1) - one degree of longitude at the
    equator - should come out to ~111.2 km (1 degree of arc * Earth's
    ~6371 km radius * pi/180); this is also the standard "sanity check"
    number for any change to this formula, since it doesn't depend on the
    latitude-dependent cos(phi) term at all.
    """
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    # Haversine formula: a = sin²(Δφ/2) + cos(φ1)·cos(φ2)·sin²(Δλ/2), then
    # distance = 2R·asin(√a). Preferred over the simpler spherical law of
    # cosines for exactly this use case (mostly short distances) because it
    # stays numerically stable there - the law-of-cosines version loses
    # precision (from floating-point rounding inside an acos() near 1.0)
    # for exactly the short-range cases this app spends most of its time
    # computing (a waypoint a few km away, an emitter's range ring).
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def destination_point_deg(lat1: float, lon1: float, bearing_deg: float, distance_km: float) -> tuple[float, float]:
    """Destination point given a start point, initial bearing, and
    great-circle distance - the direct geodetic problem, complementing
    initial_bearing_deg/haversine_distance_km's inverse problem. This is
    what every generate_*_waypoints() function in emitters.py is built
    from (each preset pattern is just a list of destination points walked
    around a shape), and what advance_airborne_position/advance_along_route
    use every tick to move an emitter forward along its current heading.

    Worked example: starting at (0,0), bearing 90 (due east), distance
    ~111.2 km (one degree of longitude at the equator, see
    haversine_distance_km's own worked example) should land almost exactly
    on (0, 1).

    Satisfies: REQ-NAV-030
    """
    phi1 = math.radians(lat1)
    lambda1 = math.radians(lon1)
    theta = math.radians(bearing_deg)
    delta = distance_km / _EARTH_RADIUS_KM  # angular distance, in radians, along the great circle

    # Standard "direct" formula (movable-type.co.uk/scripts/latlong.html
    # "Destination point given distance and bearing from start point"):
    # φ2 = asin(sin φ1·cos δ + cos φ1·sin δ·cos θ)
    # λ2 = λ1 + atan2(sin θ·sin δ·cos φ1, cos δ − sin φ1·sin φ2)
    phi2 = math.asin(math.sin(phi1) * math.cos(delta) + math.cos(phi1) * math.sin(delta) * math.cos(theta))
    lambda2 = lambda1 + math.atan2(
        math.sin(theta) * math.sin(delta) * math.cos(phi1),
        math.cos(delta) - math.sin(phi1) * math.sin(phi2),
    )
    # +540 then %360 then -180 normalizes longitude into -180..+180 (rather
    # than the -540..+540 atan2+accumulated-lambda1 could otherwise produce
    # for a point that crosses the antimeridian) - equivalent to the more
    # common "+540 % 360 - 180" idiom for wrapping into a signed range.
    return math.degrees(phi2), (math.degrees(lambda2) + 540) % 360 - 180


def cross_track_and_along_track_km(
    lat1: float, lon1: float, bearing_deg: float, lat3: float, lon3: float
) -> tuple[float, float]:
    """Given a great-circle path starting at point 1 heading bearing_deg,
    and an arbitrary point 3 - returns (cross_track_km, along_track_km):
    cross_track_km is the signed perpendicular distance from point 3 to
    that path (positive = point 3 is to the right of the path, negative =
    left, same left/right sense as Segment.turn_deg's own sign convention);
    along_track_km is the signed distance from point 1, along the path, to
    the point on the path closest to point 3 (negative if that closest
    point is actually BEHIND point 1, i.e. point 3 is "before the start").

    Standard great-circle cross-track/along-track formulas (Aviation
    Formulary / movable-type.co.uk "Cross-track distance" - same reference
    family this module's other functions already cite), extended with the
    explicit along-track sign check the plain formula alone doesn't give:
    acos always returns a value in [0, pi], so whether point 3 is ahead of
    or behind point 1 has to be recovered separately by comparing the
    bearing to point 3 against the path's own bearing (further than 90
    degrees off means "behind").

    Used by the pursuit-guidance controller (SUT pattern following, see
    fgcore/gui/main_window.py's _update_sut_pattern_guidance) to measure how
    far off its intended curve the real aircraft actually is, rather than
    only tracking raw cumulative distance flown - cumulative distance alone
    conflates genuine along-path progress with sideways drift. Without this
    cross-track correction, pure-pursuit tracking that steers purely by
    odometry tends to converge onto a smaller-radius circle than the one
    actually configured ("cutting the corner")."""
    angular_dist_13 = haversine_distance_km(lat1, lon1, lat3, lon3) / _EARTH_RADIUS_KM
    bearing_13 = math.radians(initial_bearing_deg(lat1, lon1, lat3, lon3))
    bearing_12 = math.radians(bearing_deg)
    cross_track_rad = math.asin(math.sin(angular_dist_13) * math.sin(bearing_13 - bearing_12))
    # clamp() guards acos's domain against a floating-point nudge just past
    # +-1.0 (e.g. cos(angular_dist_13)/cos(cross_track_rad) landing at
    # 1.0000000000000002) - mathematically impossible, routinely happens in
    # floating point for a point essentially ON the path.
    #
    # cos(cross_track_rad) is exactly 0 only when point 3 is a literal
    # quarter of Earth's circumference away (~10,007km) and exactly
    # perpendicular to the path - a degenerate input outside this module's
    # documented range ("a few hundred km at most") and never reachable
    # through this app's real call sites, but cheap to guard against
    # outright rather than let a freak input raise ZeroDivisionError out
    # of a per-sample guidance path.
    cos_cross_track = math.cos(cross_track_rad)
    if abs(cos_cross_track) < 1e-12:
        along_track_rad = math.pi / 2.0
    else:
        cos_along = math.cos(angular_dist_13) / cos_cross_track
        along_track_rad = math.acos(max(-1.0, min(1.0, cos_along)))
    if abs(angle_diff_deg(math.degrees(bearing_12), math.degrees(bearing_13))) > 90.0:
        along_track_rad = -along_track_rad
    return cross_track_rad * _EARTH_RADIUS_KM, along_track_rad * _EARTH_RADIUS_KM


def angle_diff_deg(from_deg: float, to_deg: float) -> float:
    """Signed shortest-path angular difference from from_deg to to_deg, in
    (-180, 180]: positive means to_deg is clockwise/right of from_deg,
    negative means counter-clockwise/left - e.g. angle_diff_deg(350, 10) is
    +20 (a turn through north), not -340 (backwards through south). The
    standard "+180, mod 360, -180" wraparound idiom, factored out here as a
    single shared implementation since it's needed by this module's own
    Angle of Arrival math (emitters.py's compute_aoa_deg), the Navigation
    panel's heading-error calc (main_window.py's _on_sample), and replay's
    heading interpolation - rather than left as an unlabeled one-liner
    repeated at each call site.

    Worked example: from_deg=0 (north), to_deg=90 (east) -> +90 (right turn);
    from_deg=0, to_deg=270 (west) -> -90 (left turn).
    """
    return ((to_deg - from_deg + 180) % 360) - 180


def bearing_within_sector(facing_deg: float, sector_width_deg: float, bearing_deg: float) -> bool:
    """True if bearing_deg falls within sector_width_deg (the FULL
    width, centered on facing_deg) of the facing direction - e.g.
    facing_deg=90, sector_width_deg=120 covers bearings 30..150.
    sector_width_deg >= 360 always returns True (omnidirectional)
    regardless of the other two arguments - the explicit short-circuit
    avoids relying on angle_diff_deg's exact behavior at the 180-degree
    boundary for the one case that's supposed to mean "everywhere."
    Uses the same shared angle_diff_deg this module's own AOA/heading-
    error math already uses, for the identical reason: one shared
    wraparound implementation, not a second one that could silently
    disagree.

    Worked examples: facing_deg=0, sector_width_deg=120, bearing_deg=50
    -> True (|angle_diff_deg(0, 50)| = 50 <= 60); bearing_deg=70 ->
    False (|angle_diff_deg(0, 70)| = 70 > 60); facing_deg=350,
    sector_width_deg=40, bearing_deg=5 -> True (angle_diff_deg(350, 5)
    = 15, correctly wraps across the 0/360 boundary, 15 <= 20)."""
    if sector_width_deg >= 360.0:
        return True
    return abs(angle_diff_deg(facing_deg, bearing_deg)) <= sector_width_deg / 2.0
