"""Range/AOA (Angle of Arrival) computation for the four emitter kinds
(static/airborne/marine/ship) against the main, user-controlled aircraft.

In-scope for DO-178C purposes (see certification/PSAC.md sec 1.1) - built
from certification/requirements/BASELINE_REQUIREMENTS.md's REQ-EM-*
entries, written before this module (requirements-first, unlike the
reverse-documented session-11 baseline).
"""

from dataclasses import dataclass

from fgcore.mapping.geo import destination_point_deg, haversine_distance_km, initial_bearing_deg
from fgcore.mapping.models import MapMarker

_KT_TO_KMH = 1.852


def compute_range_km(aircraft_lat: float, aircraft_lon: float, emitter_lat: float, emitter_lon: float) -> float:
    """Great-circle range from the aircraft to an emitter, in kilometers.

    Satisfies: REQ-EM-010
    """
    return haversine_distance_km(aircraft_lat, aircraft_lon, emitter_lat, emitter_lon)


def compute_aoa_deg(
    aircraft_lat: float,
    aircraft_lon: float,
    aircraft_heading_deg: float,
    emitter_lat: float,
    emitter_lon: float,
) -> float:
    """Angle of Arrival of an emitter relative to the aircraft's own
    heading, in the range -180..+180 (0 = dead ahead, positive = right,
    negative = left) - the same convention as the Navigation panel's
    heading-error computation, applied to an emitter instead of a route
    target.

    Satisfies: REQ-EM-020
    """
    bearing_deg = initial_bearing_deg(aircraft_lat, aircraft_lon, emitter_lat, emitter_lon)
    return ((bearing_deg - aircraft_heading_deg + 180) % 360) - 180


@dataclass(frozen=True)
class EmitterReading:
    marker: MapMarker
    range_km: float
    aoa_deg: float


def compute_emitter_readings(
    aircraft_lat: float,
    aircraft_lon: float,
    aircraft_heading_deg: float,
    markers: list[MapMarker],
) -> list[EmitterReading]:
    """Range/AOA for every emitter-kind marker in markers, computed fresh
    against the aircraft's current position/heading - non-emitter markers
    (waypoints, destinations, airports) are skipped.

    Satisfies: REQ-EM-030, REQ-EM-040
    """
    readings = []
    for marker in markers:
        if not marker.kind.is_emitter:
            continue
        range_km = compute_range_km(aircraft_lat, aircraft_lon, marker.lat, marker.lon)
        aoa_deg = compute_aoa_deg(aircraft_lat, aircraft_lon, aircraft_heading_deg, marker.lat, marker.lon)
        readings.append(EmitterReading(marker=marker, range_km=range_km, aoa_deg=aoa_deg))
    return readings


def advance_airborne_position(
    lat: float, lon: float, heading_deg: float, speed_kt: float, elapsed_sec: float
) -> tuple[float, float]:
    """Dead-reckons an airborne emitter's position forward by elapsed_sec at
    a constant heading/speed - used to actually move an EMITTER_AIRBORNE
    marker between the user's lat/lon/heading/speed edits, rather than only
    jumping when a value is manually changed.

    Satisfies: REQ-EM-050
    """
    distance_km = speed_kt * _KT_TO_KMH * (elapsed_sec / 3600.0)
    return destination_point_deg(lat, lon, heading_deg, distance_km)


# Default distance (km) within which a waypoint counts as "reached" -
# matches the same-purpose threshold main_window.py already uses for the
# main aircraft's own nav-target arrival notification
# (_TARGET_ARRIVAL_THRESHOLD_KM = 1.5), scaled down since airborne emitter
# routes are typically flown at a much smaller/tighter scale (a circle/
# racetrack pattern) than a cross-country nav leg.
DEFAULT_WAYPOINT_ARRIVAL_THRESHOLD_KM = 0.5


def advance_along_route(
    lat: float,
    lon: float,
    waypoints: list[tuple[float, float]],
    current_index: int,
    speed_kt: float,
    elapsed_sec: float,
    arrival_threshold_km: float = DEFAULT_WAYPOINT_ARRIVAL_THRESHOLD_KM,
    repeat: bool = True,
) -> tuple[float, float, float, int, bool]:
    """Advances an airborne emitter one tick along a waypoint route, built
    entirely from the already-verified primitives above rather than new
    low-level geo math: bearing to the current target waypoint
    (initial_bearing_deg), one dead-reckoning step along that bearing
    (advance_airborne_position), then an arrival check
    (haversine_distance_km) against arrival_threshold_km. On arrival,
    advances to the next waypoint - wrapping to 0 if repeat, else holding
    at the last waypoint (further calls are then a no-op position-wise,
    reached_final_waypoint stays True).

    Returns (new_lat, new_lon, new_heading_deg, new_waypoint_index,
    reached_final_waypoint). Empty waypoints list is a no-op: returns the
    input position unchanged with new_waypoint_index=0.

    Satisfies: REQ-EM-060
    """
    if not waypoints:
        return lat, lon, 0.0, 0, False

    current_index = max(0, min(current_index, len(waypoints) - 1))
    target_lat, target_lon = waypoints[current_index]
    heading_deg = initial_bearing_deg(lat, lon, target_lat, target_lon)
    new_lat, new_lon = advance_airborne_position(lat, lon, heading_deg, speed_kt, elapsed_sec)

    if haversine_distance_km(new_lat, new_lon, target_lat, target_lon) > arrival_threshold_km:
        return new_lat, new_lon, heading_deg, current_index, False

    at_final = current_index == len(waypoints) - 1
    if at_final and not repeat:
        return target_lat, target_lon, heading_deg, current_index, True
    return target_lat, target_lon, heading_deg, (current_index + 1) % len(waypoints), False


def generate_circle_waypoints(
    center_lat: float, center_lon: float, radius_km: float, num_points: int = 16
) -> list[tuple[float, float]]:
    """Waypoints evenly spaced around a circle of radius_km centered on
    (center_lat, center_lon) - fed into advance_along_route the same as
    any custom waypoint list, so a "circle pattern" is just a route with
    generated points, not a separate flight mode.

    Approximation, disclosed rather than hidden: travel between waypoints
    is straight-line dead reckoning (same as everywhere else in this app),
    so the flown path is a num_points-sided polygon approximating a
    circle, not a true continuous arc - denser num_points reads smoother.

    Satisfies: REQ-EM-070
    """
    return [
        destination_point_deg(center_lat, center_lon, (360.0 / num_points) * i, radius_km)
        for i in range(num_points)
    ]


def generate_racetrack_waypoints(
    center_lat: float,
    center_lon: float,
    orientation_deg: float,
    length_km: float,
    width_km: float,
    turn_points: int = 8,
) -> list[tuple[float, float]]:
    """Waypoints tracing a racetrack pattern centered on (center_lat,
    center_lon): two straight legs of length_km, oriented at
    orientation_deg, joined by two semicircular turns of radius
    width_km / 2 (turn_points waypoints each, so the turns read as curved
    rather than a sharp diamond cut-corner - same straight-line-between-
    waypoints approximation as generate_circle_waypoints).

    Satisfies: REQ-EM-080
    """
    turn_radius_km = width_km / 2.0
    half_length_km = length_km / 2.0
    # Local axes: "forward" runs along orientation_deg (the racetrack's
    # long axis), "right" is 90 degrees clockwise from it - both ends'
    # geometry is built by walking from a leg-center point that's already
    # offset half a turn radius to the side, then out along the leg.
    leg1_center = destination_point_deg(center_lat, center_lon, (orientation_deg + 90) % 360, turn_radius_km)
    leg2_center = destination_point_deg(center_lat, center_lon, (orientation_deg - 90) % 360, turn_radius_km)

    def leg_endpoint(leg_center: tuple[float, float], along_bearing: float) -> tuple[float, float]:
        return destination_point_deg(leg_center[0], leg_center[1], along_bearing, half_length_km)

    waypoints: list[tuple[float, float]] = []
    # Leg 1: from turn 2's exit into turn 1's entry.
    waypoints.append(leg_endpoint(leg1_center, (orientation_deg + 180) % 360))
    waypoints.append(leg_endpoint(leg1_center, orientation_deg))
    # Turn 1: semicircle around leg1's forward end, from leg1's side over
    # to leg2's side.
    turn1_pivot = leg_endpoint(leg1_center, orientation_deg)
    for i in range(1, turn_points):
        bearing = (orientation_deg + 90) - (180.0 / turn_points) * i
        waypoints.append(destination_point_deg(turn1_pivot[0], turn1_pivot[1], bearing % 360, turn_radius_km))
    # Leg 2: back the other way.
    waypoints.append(leg_endpoint(leg2_center, orientation_deg))
    waypoints.append(leg_endpoint(leg2_center, (orientation_deg + 180) % 360))
    # Turn 2: semicircle back to leg1's start.
    turn2_pivot = leg_endpoint(leg2_center, (orientation_deg + 180) % 360)
    for i in range(1, turn_points):
        bearing = (orientation_deg - 90) - (180.0 / turn_points) * i
        waypoints.append(destination_point_deg(turn2_pivot[0], turn2_pivot[1], bearing % 360, turn_radius_km))
    return waypoints


def generate_figure8_waypoints(
    center_lat: float,
    center_lon: float,
    orientation_deg: float,
    loop_radius_km: float,
    points_per_loop: int = 16,
) -> list[tuple[float, float]]:
    """Waypoints tracing a figure-8: two tangent circles of loop_radius_km,
    centered loop_radius_km to either side of (center_lat, center_lon)
    along orientation_deg, each traced as a full loop (generate_circle_waypoints)
    - flown consecutively, the shared crossing point at the center is what
    reads as a figure-8 rather than two separate circles.

    Satisfies: REQ-EM-090
    """
    loop1_center = destination_point_deg(center_lat, center_lon, orientation_deg, loop_radius_km)
    loop2_center = destination_point_deg(center_lat, center_lon, (orientation_deg + 180) % 360, loop_radius_km)
    loop1 = generate_circle_waypoints(loop1_center[0], loop1_center[1], loop_radius_km, points_per_loop)
    loop2 = generate_circle_waypoints(loop2_center[0], loop2_center[1], loop_radius_km, points_per_loop)
    # Reverse the second loop so the pattern actually crosses through the
    # shared center point in a consistent rotational direction (tangent
    # circles traced the same rotational sense just touch and bounce back,
    # not cross) - a real figure-8 alternates direction loop to loop.
    return loop1 + list(reversed(loop2))
