"""Check for the scenario route data (fgcore/mapping/scenario_route.py and
the "route" field of a scenario's meta block):

1  blank waypoint altitudes are filled evenly by distance between the
   nearest known altitudes; blank speeds carry the previous leg's speed;
2  profile_targets gives the altitude part-way along a leg (steady climb)
   and that leg's speed, and clamps before the start / past the end;
3  leg_climb_rates_fpm gives each leg's climb in ft/min;
4  a route round-trips through the scenario meta block, a file without
   "route" loads with an empty route, and a bad entry is skipped;
5  validation: a route needs an airborne start, the last waypoint needs an
   altitude, and out-of-range values are reported.

Run from the repository root:

    python tests/check_scenario_route.py

Pure Python, no Qt. Prints SCENARIO_ROUTE_OK when every check passes."""

import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.mapping.geo import destination_point_deg  # noqa: E402
from fgcore.mapping.scenario_info import (  # noqa: E402
    ScenarioInfo, StartPosition, scenario_info_from_dict, scenario_meta_dict, validate_scenario_info,
)
from fgcore.mapping.scenario_route import (  # noqa: E402
    RouteWaypoint, leg_climb_rates_fpm, profile_targets, route_from_list, route_profile, route_to_list,
)


def close(a: float, b: float, tol: float = 1e-6) -> bool:
    return abs(a - b) <= tol


# Start at (12.0, 77.0); three waypoints due east, 10 km apart each.
START_LAT, START_LON = 12.0, 77.0
p1 = destination_point_deg(START_LAT, START_LON, 90.0, 10.0)
p2 = destination_point_deg(*p1, 90.0, 10.0)
p3 = destination_point_deg(*p2, 90.0, 10.0)
route = (
    RouteWaypoint(*p1, altitude_ft=None, speed_kt=120.0),
    RouteWaypoint(*p2, altitude_ft=None, speed_kt=None),
    RouteWaypoint(*p3, altitude_ft=6000.0, speed_kt=150.0),
)

# 1. Filling blanks.
profile = route_profile(START_LAT, START_LON, 3000.0, 100.0, route)
assert len(profile) == 4, profile
distances = [p[0] for p in profile]
assert close(distances[0], 0.0) and close(distances[1], 10.0, 1e-3) and close(distances[3], 30.0, 1e-3), distances
altitudes = [p[1] for p in profile]
assert close(altitudes[0], 3000.0) and close(altitudes[1], 4000.0, 0.5) and close(altitudes[2], 5000.0, 0.5), altitudes
assert close(altitudes[3], 6000.0), altitudes
speeds = [p[2] for p in profile]
assert speeds == [100.0, 120.0, 120.0, 150.0], speeds

# 2. Targets along the route.
alt, spd = profile_targets(profile, 5.0)
assert close(alt, 3500.0, 1.0) and spd == 120.0, (alt, spd)
alt, spd = profile_targets(profile, 25.0)
assert close(alt, 5500.0, 1.0) and spd == 150.0, (alt, spd)
assert profile_targets(profile, -1.0) == (3000.0, 120.0), profile_targets(profile, -1.0)
assert profile_targets(profile, 99.0) == (6000.0, 150.0), profile_targets(profile, 99.0)
# A route with no waypoints has a one-point profile: always the start values.
assert profile_targets(route_profile(START_LAT, START_LON, 3000.0, 100.0, ()), 4.0) == (3000.0, 100.0)

# 3. Climb rates: leg 1 climbs 1000 ft over 10 km at 120 kt.
rates = leg_climb_rates_fpm(profile)
minutes = 10.0 / (120.0 * 1.852) * 60.0
assert len(rates) == 3 and close(rates[0], 1000.0 / minutes, 1.0), rates
assert rates[2] > 0, rates

# 4. Storage round trip.
start = StartPosition(mode="airborne", lat=START_LAT, lon=START_LON, altitude_ft=3000.0, speed_kt=100.0)
info = ScenarioInfo(name="R", folder="C:/tmp", start_position=start, route=route)
meta = scenario_meta_dict(info)
assert meta["route"] == route_to_list(route), meta["route"]
loaded = scenario_info_from_dict({"name": "R", "meta": meta}, "C:/tmp/R.json")
assert loaded.route == route, loaded.route
meta_old = {key: value for key, value in meta.items() if key != "route"}
assert scenario_info_from_dict({"name": "R", "meta": meta_old}, "C:/tmp/R.json").route == ()
bad = route_from_list([{"lat": 1.0, "lon": 2.0, "altitude_ft": None, "speed_kt": None}, {"lat": "x"}, "junk", None])
assert bad == (RouteWaypoint(1.0, 2.0),), bad
assert route_from_list("not a list") == ()

# 5. Validation.
assert "route" not in validate_scenario_info(info), validate_scenario_info(info)
runway = replace(info, start_position=StartPosition(mode="runway", airport_icao="VOBG"))
assert "airborne" in validate_scenario_info(runway)["route"], validate_scenario_info(runway)
no_end = replace(info, route=route[:2])
assert "last waypoint" in validate_scenario_info(no_end)["route"], validate_scenario_info(no_end)
bad_alt = replace(info, route=(RouteWaypoint(*p1, altitude_ft=-5.0), route[2]))
assert "altitude" in validate_scenario_info(bad_alt)["route"], validate_scenario_info(bad_alt)
bad_lat = replace(info, route=(RouteWaypoint(95.0, 10.0, altitude_ft=100.0),))
assert "latitude" in validate_scenario_info(bad_lat)["route"], validate_scenario_info(bad_lat)
bad_speed = replace(info, route=(RouteWaypoint(*p1, altitude_ft=100.0, speed_kt=0.0),))
assert "speed" in validate_scenario_info(bad_speed)["route"], validate_scenario_info(bad_speed)

print("SCENARIO_ROUTE_OK")
