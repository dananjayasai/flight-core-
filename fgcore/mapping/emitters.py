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
