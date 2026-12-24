"""Check: planned routes for airborne emitters (docs/superpowers/specs/
2026-12-23-routes-and-positions-design.md, sections 3-4).

Covers fgcore/mapping/planned_route.py (data, validation, the timeline)
and the per-waypoint turn radius in emitters.waypoints_to_segments.
Run: python tests/check_planned_route.py  ->  PLANNED_ROUTE_OK"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fgcore.mapping.emitters import (  # noqa: E402
    min_achievable_turn_radius_km,
    pattern_flight_path,
    position_at_elapsed_time,
    waypoints_to_segments,
)
from fgcore.mapping.geo import angle_diff_deg, destination_point_deg, haversine_distance_km  # noqa: E402
from fgcore.mapping.planned_route import (  # noqa: E402
    PlannedRoute,
    PlannedWaypoint,
    build_timeline,
    flyable,
    pattern_to_waypoints,
    planned_route_from_dict,
    planned_route_to_dict,
    validate_planned_route,
)

KMS_PER_KT = 1.852 / 3600.0  # km per second at 1 kt
LAT0, LON0 = 13.0, 77.5


def close(a, b, tol, what):
    assert abs(a - b) <= tol, f"{what}: {a} != {b} (tol {tol})"


def point(bearing_deg, km, origin=(LAT0, LON0)):
    return destination_point_deg(origin[0], origin[1], bearing_deg, km)


def straight_route(km, v0, v1=None, accel=None, end="stop"):
    lat1, lon1 = point(90.0, km)
    return PlannedRoute("waypoints", (
        PlannedWaypoint(LAT0, LON0, 5000.0, v0, accel_kts=accel),
        PlannedWaypoint(lat1, lon1, 5000.0, v1),
    ), end_action=end)


# 1. Constant speed, straight leg: exact arrival time, midpoint at half time.
route = straight_route(10.0, 300.0)
tl = build_timeline(route)
expected = 10.0 / (300.0 * KMS_PER_KT)
close(tl.arrival_times_sec[1], expected, 1e-6, "straight arrival")
mid = tl.state_at(expected / 2.0)
close(haversine_distance_km(LAT0, LON0, mid.lat, mid.lon), 5.0, 1e-6, "midpoint distance")
close(mid.speed_kt, 300.0, 1e-9, "constant speed")

# 2. Blank acceleration: even change across the leg, t = 2d / (v0 + v1).
tl = build_timeline(straight_route(20.0, 200.0, 400.0))
close(tl.arrival_times_sec[1], 2 * 20.0 / ((200.0 + 400.0) * KMS_PER_KT), 1e-6, "blank-accel time")
close(tl.state_at(tl.arrival_times_sec[1] - 1e-6).speed_kt, 400.0, 1e-3, "arrives at v1")

# 3. Entered acceleration: change at that rate, then hold.
tl = build_timeline(straight_route(20.0, 200.0, 300.0, accel=2.0))
t_acc = 100.0 / 2.0
d_acc = (200.0 + 300.0) / 2.0 * KMS_PER_KT * t_acc
close(tl.arrival_times_sec[1], t_acc + (20.0 - d_acc) / (300.0 * KMS_PER_KT), 1e-6, "entered-accel time")
close(tl.state_at(25.0).speed_kt, 250.0, 1e-6, "speed mid-acceleration")
close(tl.state_at(t_acc + 5.0).speed_kt, 300.0, 1e-9, "speed after acceleration")
errors = validate_planned_route(straight_route(1.0, 200.0, 300.0, accel=0.1))
assert 0 in errors and "accel" in errors[0].lower(), errors

# 4. Blank altitude spread by distance; climb per leg (ft/min).
b, c = point(0.0, 10.0), point(0.0, 30.0)
route = PlannedRoute("waypoints", (
    PlannedWaypoint(LAT0, LON0, 1000.0, 300.0),
    PlannedWaypoint(b[0], b[1], None),
    PlannedWaypoint(c[0], c[1], 4000.0),
), end_action="stop")
tl = build_timeline(route)
close(tl.state_at(tl.arrival_times_sec[1]).altitude_ft, 2000.0, 1.0, "spread altitude")
leg_min = tl.arrival_times_sec[1] / 60.0
close(tl.leg_climb_fpm[1], 1000.0 / leg_min, 1.0, "climb rate")
assert tl.leg_climb_fpm[0] is None

# 5. Turn radius: entered radius used at the corner, else the automatic one.
corner = point(90.0, 20.0)
end = point(0.0, 20.0, corner)
segs = waypoints_to_segments([(LAT0, LON0), corner, end], 300.0, turn_radii_km=[None, 2.0, None])
arcs = [s for s in segs if s.kind == "arc"]
assert len(arcs) == 1, segs
close(arcs[0].radius_km, 2.0, 1e-9, "entered radius")
segs = waypoints_to_segments([(LAT0, LON0), corner, end], 300.0)
close([s for s in segs if s.kind == "arc"][0].radius_km, min_achievable_turn_radius_km(300.0), 1e-9, "auto radius")

# 5b. The rounded corner really is tangent to both legs (the fillet length
# is R * tan(D / 2); R / tan(D / 2) was only right at 90 degrees): for a
# 60-degree heading change the arc's middle is R * (1 / cos(30) - 1) from
# the corner, and the path after the turn reaches the next waypoint.
from fgcore.mapping.emitters import fillet_route, sample_flight_path  # noqa: E402
from fgcore.mapping.planned_route import _point_at_km  # noqa: E402
corner = point(90.0, 20.0)
end = point(30.0, 20.0, corner)
segs, places = fillet_route([(LAT0, LON0), corner, end], turn_radii_km=[None, 3.0, None], speeds_kt=[300.0] * 3)
mid = _point_at_km((LAT0, LON0, 90.0), segs, places[1])
close(haversine_distance_km(mid[0], mid[1], *corner), 3.0 * (1 / math.cos(math.radians(30.0)) - 1), 0.01, "fillet middle")
last = sample_flight_path(LAT0, LON0, 90.0, segs)[-1]
close(haversine_distance_km(*last, *end), 0.0, 0.01, "path reaches the next waypoint")

# 5c. A near reversal (out and back) doesn't turn back early: the turn
# starts at most 2.41 turn radii (the 135-degree tangent length) before the
# far waypoint, on a tighter arc.
far = point(0.0, 20.0)
back = point(178.0, 20.0, far)
segs, places = fillet_route([(LAT0, LON0), far, back], speeds_kt=[300.0] * 3)
closest = min(haversine_distance_km(lat, lon, *far) for lat, lon in sample_flight_path(LAT0, LON0, 0.0, segs))
assert closest < 2.42 * min_achievable_turn_radius_km(300.0), f"turned back {closest:.2f} km before the far waypoint"

# 6. Repeat: a closed loop, back at waypoint 1 after one lap, continuous.
p1, p2 = point(90.0, 20.0), point(45.0, 25.0)
square = (PlannedWaypoint(LAT0, LON0, 5000.0, 300.0), PlannedWaypoint(p1[0], p1[1]), PlannedWaypoint(p2[0], p2[1]))
tl = build_timeline(PlannedRoute("waypoints", square, end_action="repeat"))
s0, s_lap = tl.state_at(0.0), tl.state_at(tl.lap_time_sec)
close(haversine_distance_km(s0.lat, s0.lon, s_lap.lat, s_lap.lon), 0.0, 1e-3, "lap returns to start")
assert haversine_distance_km(s0.lat, s0.lon, LAT0, LON0) < 2 * min_achievable_turn_radius_km(300.0), "starts at waypoint 1"
assert not tl.state_at(10 * tl.lap_time_sec).finished
prev = tl.state_at(0.0)
for i in range(1, 400):
    s = tl.state_at(i * tl.lap_time_sec / 200.0)
    step = haversine_distance_km(prev.lat, prev.lon, s.lat, s.lon)
    assert step < 300.0 * KMS_PER_KT * tl.lap_time_sec / 200.0 * 1.05, f"jump at step {i}: {step} km"
    prev = s

# 7. Circle over the last waypoint: right-hand orbit through it.
tl = build_timeline(PlannedRoute("waypoints", square, end_action="circle"))
radius = min_achievable_turn_radius_km(300.0)
headings = []
for i in range(40):
    s = tl.state_at(tl.lap_time_sec + 3.0 * i)
    assert haversine_distance_km(s.lat, s.lon, p2[0], p2[1]) <= 2 * radius + 1e-3
    assert not s.finished and s.target_bank_deg > 0
    headings.append(s.heading_deg)
assert all(angle_diff_deg(a, b) > 0 for a, b in zip(headings, headings[1:])), "turning right"

# 8. Stop there: holds the last waypoint, finished, speed 0.
tl = build_timeline(PlannedRoute("waypoints", square, end_action="stop"))
s = tl.state_at(tl.lap_time_sec + 100.0)
close(haversine_distance_km(s.lat, s.lon, p2[0], p2[1]), 0.0, 0.01, "stop position")
assert s.finished and s.speed_kt == 0.0 and s.vertical_speed_fps == 0.0

# 9. A planned pattern flies the same positions as Flight Control's path.
params = {"center_lat": LAT0, "center_lon": LON0, "diameter_km": 10.0, "clockwise": True,
          "altitude_ft": 8000.0, "speed_kt": 250.0}
tl = build_timeline(PlannedRoute("pattern", pattern_kind="circle", pattern_params=params))
start_lat, start_lon, start_heading, segments = pattern_flight_path("circle", params)
for t in (0.0, 17.0, 333.0, 5000.0):
    lat, lon, heading, _i, _f = position_at_elapsed_time(start_lat, start_lon, start_heading, segments, 250.0, t, True)
    s = tl.state_at(t)
    close(haversine_distance_km(lat, lon, s.lat, s.lon), 0.0, 1e-9, f"pattern position t={t}")
    close(s.altitude_ft, 8000.0, 1e-9, "pattern altitude")
converted = pattern_to_waypoints(PlannedRoute("pattern", pattern_kind="circle", pattern_params=params))
assert converted.route_type == "waypoints" and len(converted.waypoints) >= 8
assert all(w.altitude_ft == 8000.0 and w.speed_kt == 250.0 for w in converted.waypoints)
assert converted.end_action == "repeat"

# 10. Determinism, dict round trip, tolerant reading.
tl = build_timeline(PlannedRoute("waypoints", square, end_action="repeat"))
assert tl.state_at(123.4) == tl.state_at(123.4)
route = PlannedRoute("waypoints", square + (PlannedWaypoint(1.0, 2.0, None, None, 3.0, 1.5),), end_action="circle")
assert planned_route_from_dict(planned_route_to_dict(route)) == route
data = planned_route_to_dict(route)
data["waypoints"].append({"lat": "x", "lon": 3})
data["end_action"] = "teleport"
loaded = planned_route_from_dict(data)
assert loaded.waypoints == route.waypoints and loaded.end_action == "repeat"
assert planned_route_from_dict({"route_type": "bogus"}) is None and planned_route_from_dict(None) is None

# 11. Validation.
assert "route" in validate_planned_route(PlannedRoute("waypoints", square[:1]))
assert 0 in validate_planned_route(PlannedRoute("waypoints", (PlannedWaypoint(LAT0, LON0), square[1])))
assert 0 in validate_planned_route(PlannedRoute("waypoints", (PlannedWaypoint(95.0, LON0, None, 300.0), square[1])))
assert validate_planned_route(PlannedRoute("waypoints", square)) == {}
assert "pattern" in validate_planned_route(PlannedRoute("pattern", pattern_kind="circle", pattern_params={}))
assert validate_planned_route(PlannedRoute("pattern", pattern_kind="circle", pattern_params=params)) == {}

# 12. Storage: database columns (a fresh and an upgraded database) and the
# scenario file's schema 6 keys.
import sqlite3  # noqa: E402
import tempfile  # noqa: E402

from fgcore.mapping.marker_store import MarkerStore  # noqa: E402
from fgcore.mapping.models import MapMarker, MarkerKind  # noqa: E402
from fgcore.mapping.scenario import build_scenario_dict, validate_scenario_dict  # noqa: E402

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:  # the stores keep their SQLite files open
    # An old database: map_markers without the two new columns.
    old_db = Path(folder) / "old.db"
    conn = sqlite3.connect(old_db)
    conn.execute("CREATE TABLE map_markers (id INTEGER PRIMARY KEY, kind TEXT, name TEXT, lat REAL, lon REAL, "
                 "range_km REAL)")
    conn.execute("INSERT INTO map_markers (kind, name, lat, lon, range_km) VALUES ('emitter_airborne', 'A', 1, 2, 5)")
    conn.commit()
    conn.close()
    store = MarkerStore(old_db)
    marker = store.load_all()[0]
    assert marker.planned_route is None and marker.altitude_msl_m is None
    plan = PlannedRoute("waypoints", square, end_action="circle")
    store.update_fields(marker.id, planned_route=plan, altitude_msl_m=None)
    assert store.load_all()[0].planned_route == plan
    store.update_fields(marker.id, planned_route=None)
    assert store.load_all()[0].planned_route is None
    # A fresh database: add() writes both fields.
    store = MarkerStore(Path(folder) / "new.db")
    added = store.add(MapMarker(MarkerKind.EMITTER_STATIC, "F", 1.0, 2.0, altitude_msl_m=812.5))
    airborne = store.add(MapMarker(MarkerKind.EMITTER_AIRBORNE, "A", 1.0, 2.0, planned_route=plan))
    loaded = {m.id: m for m in store.load_all()}
    assert loaded[added.id].altitude_msl_m == 812.5 and loaded[airborne.id].planned_route == plan

entry = {"kind": "emitter_airborne", "name": "A", "lat": 1.0, "lon": 2.0, "attachments": [],
         "planned_route": planned_route_to_dict(PlannedRoute("waypoints", square))}
facility = {"kind": "emitter_static", "name": "F", "lat": 1.0, "lon": 2.0, "attachments": [], "altitude_msl_m": 900.0}
assert validate_scenario_dict(build_scenario_dict("s", [entry, facility], None, None)) == []
assert build_scenario_dict("s", [], None, None)["schema_version"] >= 6
bad_kind = dict(entry, kind="emitter_static")
bad_route = dict(entry, planned_route={"route_type": "waypoints", "waypoints": [{"lat": float("nan"), "lon": 1}]})
bad_alt = dict(facility, altitude_msl_m="high")
for bad in (bad_kind, bad_route, dict(entry, planned_route={"route_type": "teleport"}), bad_alt):
    assert validate_scenario_dict(build_scenario_dict("s", [bad], None, None)), bad
# Hand-edited pattern fields: text is dropped by the parser (reported as
# missing), and a size past the Flight Control limits is refused, so a file
# can't crash the plan build or make it build millions of segments.
s_turn = dict(params, base_heading_deg=0.0, sweep_deg=45.0, radius_km=2.0, repeat_count=3)
good_pattern = {"route_type": "pattern", "pattern_kind": "s_turn", "pattern_params": s_turn}
assert flyable(planned_route_from_dict(good_pattern))
anticlockwise = planned_route_from_dict(dict(good_pattern, pattern_params=dict(s_turn, clockwise=False)))
assert anticlockwise.pattern_params["clockwise"] is False, "true/false switches survive the parser"
text_size = dict(good_pattern, pattern_params=dict(s_turn, radius_km="2"))
huge = dict(good_pattern, pattern_params=dict(s_turn, repeat_count=1e9))
infinite = dict(good_pattern, pattern_params=dict(s_turn, radius_km=float("inf")))
wide_sweep = dict(good_pattern, pattern_params=dict(s_turn, sweep_deg=1e12))
no_sweep = dict(good_pattern, pattern_params={k: v for k, v in s_turn.items() if k != "sweep_deg"})
fast = {"route_type": "waypoints", "waypoints": [{"lat": LAT0, "lon": LON0, "speed_kt": 1e300},
                                                 {"lat": LAT0 + 0.1, "lon": LON0}]}
half_weave = dict(good_pattern, pattern_params=dict(s_turn, repeat_count=0.5))
fast_pattern = dict(good_pattern, pattern_params=dict(s_turn, speed_kt=1e300))
for bad in (text_size, huge, infinite, wide_sweep, no_sweep, fast, half_weave, fast_pattern):
    assert not flyable(planned_route_from_dict(bad)), bad
    assert validate_scenario_dict(build_scenario_dict("s", [dict(entry, planned_route=bad)], None, None)), bad
assert validate_scenario_dict(build_scenario_dict("s", [dict(entry, planned_route=good_pattern)], None, None)) == []

v5 = build_scenario_dict("s", [dict(facility)], None, None)
v5["schema_version"] = 5
del v5["emitters"][0]["altitude_msl_m"]
assert validate_scenario_dict(v5) == []

print("PLANNED_ROUTE_OK")
