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


def angle_diff_deg(from_deg: float, to_deg: float) -> float:
    """Signed shortest-path angular difference from from_deg to to_deg, in
    (-180, 180]: positive means to_deg is clockwise/right of from_deg,
    negative means counter-clockwise/left - e.g. angle_diff_deg(350, 10) is
    +20 (a turn through north), not -340 (backwards through south). The
    standard "+180, mod 360, -180" wraparound idiom, factored out here
    (session 25 - found live-duplicated three ways: this module's own
    Angle of Arrival math in emitters.py's compute_aoa_deg, the Navigation
    panel's heading-error calc in main_window.py's _on_sample, and session
    replay's heading interpolation) rather than left as an unlabeled
    one-liner repeated wherever two headings/bearings need comparing.

    Worked example (same one compute_aoa_deg's own docstring already
    verified this formula against, before it existed as a shared
    function): from_deg=0 (north), to_deg=90 (east) -> +90 (right turn);
    from_deg=0, to_deg=270 (west) -> -90 (left turn).
    """
    return ((to_deg - from_deg + 180) % 360) - 180
