"""The maths behind edits made in the 3D View (docs/superpowers/specs/
2026-12-26-edit-from-3d-design.md, section 5): moving a whole planned
route by a drag, shifting its altitudes by a Shift+drag, and turning a
dragged antenna height into the Position page's own fields.

Pure functions, no Qt. MainWindow applies their results through the same
handlers the 2D Map and the Properties windows use."""
import math
from dataclasses import replace

from fgcore.mapping.planned_route import PlannedRoute

_EARTH_RADIUS_M = 6371000.0
# The Position page's limits (emitter_form: mast 0-500 m, fixed altitude
# -500 to 30000 m) and a planned waypoint's altitude limit (above 0, at
# most 100000 ft; planned_route._WAYPOINT_MAX).
MAST_RANGE_M = (0.0, 500.0)
ALTITUDE_MSL_RANGE_M = (-500.0, 30000.0)
WAYPOINT_ALT_RANGE_FT = (1.0, 100000.0)


def _clamp(value: float, limits: tuple[float, float]) -> float:
    """value held inside limits (low, high)."""
    return min(limits[1], max(limits[0], value))


def enu_offset(lat0: float, lon0: float, lat1: float, lon1: float) -> tuple[float, float]:
    """How far (north_m, east_m) point 1 lies from point 0, on a sphere.
    East is measured at point 0's latitude, which is exact enough for a
    drag of a few hundred kilometres."""
    north = math.radians(lat1 - lat0) * _EARTH_RADIUS_M
    east = math.radians(lon1 - lon0) * _EARTH_RADIUS_M * math.cos(math.radians(lat0))
    return north, east


def offset_point(lat: float, lon: float, north_m: float, east_m: float) -> tuple[float, float]:
    """(lat, lon) moved north_m north and east_m east, the reverse of
    enu_offset. The latitude is held on the Earth and the longitude wrapped
    to -180..180, so a route dragged across the date line stays valid."""
    new_lat = _clamp(lat + math.degrees(north_m / _EARTH_RADIUS_M), (-90.0, 90.0))
    cos_lat = max(1e-9, math.cos(math.radians(lat)))
    new_lon = lon + math.degrees(east_m / (_EARTH_RADIUS_M * cos_lat))
    return new_lat, (new_lon + 180.0) % 360.0 - 180.0


def offset_route(route: PlannedRoute, north_m: float, east_m: float) -> PlannedRoute:
    """route moved as a whole: every waypoint of a waypoint route, or the
    centre of a pattern, shifted north_m/east_m. Each point moves by the
    same metres (not the same degrees), so the route keeps its shape and
    leg lengths."""
    if route.route_type == "pattern":
        params = dict(route.pattern_params)
        if "center_lat" in params and "center_lon" in params:
            params["center_lat"], params["center_lon"] = offset_point(
                params["center_lat"], params["center_lon"], north_m, east_m)
        return replace(route, pattern_params=params)
    moved = []
    for w in route.waypoints:
        lat, lon = offset_point(w.lat, w.lon, north_m, east_m)
        moved.append(replace(w, lat=round(lat, 6), lon=round(lon, 6)))
    return replace(route, waypoints=tuple(moved))


def shift_route_altitude(route: PlannedRoute, delta_ft: float, default_ft: float) -> PlannedRoute:
    """route with every altitude raised by delta_ft (lowered when negative),
    each held inside WAYPOINT_ALT_RANGE_FT. A pattern shifts its one
    altitude. A waypoint route shifts each waypoint that has its own
    altitude; blank ones are filled in from those (build_timeline), so they
    move by the same amount. With no altitude at all the route flies at
    default_ft (the emitter's own altitude), so waypoint 1 gets
    default_ft + delta_ft and the rest follow it."""
    if route.route_type == "pattern":
        params = dict(route.pattern_params)
        params["altitude_ft"] = _clamp(params.get("altitude_ft", default_ft) + delta_ft, WAYPOINT_ALT_RANGE_FT)
        return replace(route, pattern_params=params)
    waypoints = list(route.waypoints)
    if waypoints and all(w.altitude_ft is None for w in waypoints):
        waypoints[0] = replace(waypoints[0], altitude_ft=default_ft)
    shifted = [w if w.altitude_ft is None
               else replace(w, altitude_ft=_clamp(w.altitude_ft + delta_ft, WAYPOINT_ALT_RANGE_FT))
               for w in waypoints]
    return replace(route, waypoints=tuple(shifted))


def antenna_fields(mast_m: float, altitude_msl_m: float | None, delta_m: float, sea: bool) -> dict:
    """The Position page field a Shift+drag of a ground or sea object sets:
    the antenna went up by delta_m (down when negative). A facility at a
    fixed altitude (altitude_msl_m set) changes that altitude; anything
    else (a facility on the terrain, a ship or marine craft, which float at
    sea level) changes its mast height mast_m. Working from the stored
    value, not from a height measured in the 3D View, keeps a small drag a
    small change even where the viewer's terrain differs slightly from
    FlightCore's. Values are held inside the page's own limits and rounded
    to its 0.1 m step."""
    if altitude_msl_m is not None and not sea:
        return {"altitude_msl_m": round(_clamp(altitude_msl_m + delta_m, ALTITUDE_MSL_RANGE_M), 1)}
    return {"mast_height_agl_m": round(_clamp(mast_m + delta_m, MAST_RANGE_M), 1)}
