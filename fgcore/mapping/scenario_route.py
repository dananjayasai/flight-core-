"""The SUT's scenario route (docs/superpowers/specs/
2026-12-23-scenario-route-start-design.md): the waypoints the SUT flies
after the scenario's airborne start point, each with an optional altitude
and speed.

Pure data and functions, no Qt. Stored in a scenario file's "meta" block as
"route" (route_to_list / route_from_list). MainWindow turns the route into
a profile (route_profile) when the scenario starts and asks it for the
altitude and speed to command at each point along the way
(profile_targets)."""

from dataclasses import dataclass

from fgcore.mapping.geo import haversine_distance_km

_KT_TO_KMH = 1.852

# Legs that need a steeper climb or descent than this show red in the
# Scenario Route table.
# ponytail: one fixed limit for every aircraft; a per-aircraft climb rate
# from the platform profile when routes are flown by very different types.
MAX_COMFORTABLE_CLIMB_FPM = 1000.0


@dataclass(frozen=True)
class RouteWaypoint:
    """One route point. altitude_ft None = filled in evenly between the
    nearest known altitudes (route_profile); speed_kt None = the previous
    leg's speed. speed_kt is the speed flown on the leg that ends here."""

    lat: float
    lon: float
    altitude_ft: float | None = None
    speed_kt: float | None = None


def _number(value: object) -> float | None:
    """value as a float when it is a real number (a bool is not one),
    otherwise None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def route_to_list(route: tuple[RouteWaypoint, ...]) -> list[dict]:
    """The "route" list written into a scenario's meta block; a blank
    altitude or speed is written as null."""
    return [
        {"lat": w.lat, "lon": w.lon, "altitude_ft": w.altitude_ft, "speed_kt": w.speed_kt}
        for w in route
    ]


def route_from_list(data: object) -> tuple[RouteWaypoint, ...]:
    """Reads route_to_list's form back. Anything that isn't a list gives an
    empty route; an entry without a numeric lat and lon is skipped, so a
    hand-edited file with one bad point still loads the rest."""
    if not isinstance(data, list):
        return ()
    route = []
    for item in data:
        if not isinstance(item, dict):
            continue
        lat, lon = _number(item.get("lat")), _number(item.get("lon"))
        if lat is None or lon is None:
            continue
        route.append(RouteWaypoint(lat, lon, _number(item.get("altitude_ft")), _number(item.get("speed_kt"))))
    return tuple(route)


def validate_route(route: tuple[RouteWaypoint, ...], start_mode: str) -> str | None:
    """The first problem with route as one message, or None when it is fine.
    A route needs an airborne start; the last waypoint is the end and must
    have an altitude; every value must be in range."""
    if not route:
        return None
    if start_mode != "airborne":
        return "A scenario route needs an airborne start (Start Position page)."
    # Written as "not (in range)" so a NaN (text the route table couldn't
    # read as a number) fails every check too.
    for number, w in enumerate(route, start=1):
        if not -90.0 <= w.lat <= 90.0:
            return f"Waypoint {number}: latitude must be between -90 and 90."
        if not -180.0 <= w.lon <= 180.0:
            return f"Waypoint {number}: longitude must be between -180 and 180."
        if w.altitude_ft is not None and not w.altitude_ft > 0.0:
            return f"Waypoint {number}: altitude must be above 0 ft (or blank)."
        if w.speed_kt is not None and not w.speed_kt > 0.0:
            return f"Waypoint {number}: speed must be above 0 kt (or blank)."
    if route[-1].altitude_ft is None:
        return "The last waypoint needs an altitude: it is the end altitude."
    return None


def route_profile(
    start_lat: float, start_lon: float, start_altitude_ft: float, start_speed_kt: float,
    route: tuple[RouteWaypoint, ...],
) -> list[tuple[float, float, float]]:
    """The route with every blank filled in, as one (distance_km, altitude_ft,
    speed_kt) point for the start and one per waypoint. distance_km is
    measured from the start along the straight legs.

    A blank altitude is interpolated by distance between the nearest known
    altitudes before it (the start altitude at worst) and after it; with no
    known altitude after it, it keeps the one before. A blank speed takes
    the previous leg's speed (the start speed for leg 1)."""
    points = [(start_lat, start_lon)] + [(w.lat, w.lon) for w in route]
    distances = [0.0]
    for (lat1, lon1), (lat2, lon2) in zip(points, points[1:]):
        distances.append(distances[-1] + haversine_distance_km(lat1, lon1, lat2, lon2))
    known_altitudes = [start_altitude_ft] + [w.altitude_ft for w in route]
    speeds = [start_speed_kt]
    for w in route:
        speeds.append(w.speed_kt if w.speed_kt is not None else speeds[-1])

    altitudes = []
    for i, altitude in enumerate(known_altitudes):
        if altitude is not None:
            altitudes.append(altitude)
            continue
        before = max(j for j in range(i) if known_altitudes[j] is not None)
        after = next((j for j in range(i + 1, len(known_altitudes)) if known_altitudes[j] is not None), None)
        if after is None:
            altitudes.append(known_altitudes[before])
            continue
        span = distances[after] - distances[before]
        fraction = (distances[i] - distances[before]) / span if span > 0 else 0.0
        altitudes.append(known_altitudes[before] + fraction * (known_altitudes[after] - known_altitudes[before]))
    return list(zip(distances, altitudes, speeds))


def profile_targets(profile: list[tuple[float, float, float]], progress_km: float) -> tuple[float, float]:
    """(altitude_ft, speed_kt) to command progress_km along the route.
    Altitude changes linearly along the leg containing progress_km (a
    steady climb or descent arriving at the waypoint's altitude); speed is
    that leg's speed. Before the start: the start altitude with leg 1's
    speed. Past the end: the end altitude and the last leg's speed."""
    if len(profile) == 1:
        return profile[0][1], profile[0][2]
    for (d0, a0, _s0), (d1, a1, s1) in zip(profile, profile[1:]):
        if progress_km <= d1:
            if progress_km <= d0:
                return a0, s1
            fraction = (progress_km - d0) / (d1 - d0) if d1 > d0 else 1.0
            return a0 + fraction * (a1 - a0), s1
    return profile[-1][1], profile[-1][2]


def leg_climb_rates_fpm(profile: list[tuple[float, float, float]]) -> list[float]:
    """One signed climb rate per leg in ft/min (negative = descent): the
    leg's altitude change divided by the time the leg takes at its speed.
    A zero-length leg gives 0."""
    rates = []
    for (d0, a0, _s0), (d1, a1, s1) in zip(profile, profile[1:]):
        minutes = (d1 - d0) / (max(s1, 1.0) * _KT_TO_KMH) * 60.0
        rates.append((a1 - a0) / minutes if minutes > 0 else 0.0)
    return rates
