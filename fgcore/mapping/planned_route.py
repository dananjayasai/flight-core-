"""Planned routes for airborne emitters (docs/superpowers/specs/
2026-12-23-routes-and-positions-design.md, sections 3-4).

A planned route is part of an emitter, like its name or range ring: a
list of waypoints (each with an optional altitude, speed, turn radius and
acceleration) or one of the Flight Control window's patterns. It is
stored on MapMarker.planned_route, in the database and in scenario files
(planned_route_to_dict / planned_route_from_dict).

build_timeline works the whole flight out once - the rounded corners,
where each waypoint sits along the path, how the speed and altitude
change on every leg - and Timeline.state_at(t) then gives the emitter's
position, heading, altitude, speed and bank t seconds after Start
Scenario. The same t always gives the same state, so runs repeat exactly
and Reset to Start only has to go back to t = 0.

Pure data and functions, no Qt."""

import math
from bisect import bisect_right
from dataclasses import dataclass, field

from fgcore.mapping.emitters import (
    Segment,
    compute_bank_deg,
    fillet_route,
    min_achievable_turn_radius_km,
    pattern_flight_path,
    position_at_elapsed_time,
    sample_flight_path,
    segment_duration_sec,
)
from fgcore.mapping.geo import haversine_distance_km, initial_bearing_deg

ROUTE_TYPES = ("waypoints", "pattern")
END_ACTIONS = ("repeat", "circle", "stop")
# The pattern kinds a planned route can use: the Flight Control window's
# kinds ("custom" is a waypoint list, which Waypoints covers).
PATTERN_KINDS = ("circle", "racetrack", "figure8", "standoff_orbit", "s_turn")
# Each pattern kind's size fields (all must be numbers above 0), as in
# main_window._pattern_flight_path / patterns_panel.DIMENSION_FIELD_SPECS.
PATTERN_SIZE_FIELDS = {
    "circle": ("diameter_km",),
    "racetrack": ("length_km", "diameter_km"),
    "figure8": ("loop_diameter_km",),
    "standoff_orbit": ("radius_km",),
    "s_turn": ("radius_km", "repeat_count"),
}
# The largest value each size field may have: the Flight Control window's
# limits (patterns_panel.DIMENSION_FIELD_SPECS). repeat_count also bounds
# how many segments an S-Turn path is built from, so a hand-edited file
# can't make the app build millions of them.
_PATTERN_SIZE_MAX = {"diameter_km": 500.0, "length_km": 500.0, "loop_diameter_km": 200.0,
                     "radius_km": 500.0, "repeat_count": 50.0}
# Each kind's angle fields (required; pattern_flight_path reads them) and
# their allowed range: headings 0-360, an S-Turn's sweep 1-90 degrees as in
# the Flight Control window (a huge sweep would make the path sampling
# loop for ever).
_PATTERN_ANGLE_FIELDS = {
    "racetrack": {"orientation_deg": (0.0, 360.0)},
    "figure8": {"orientation_deg": (0.0, 360.0)},
    "s_turn": {"base_heading_deg": (0.0, 360.0), "sweep_deg": (1.0, 90.0)},
}
# The largest waypoint values a route may have (all must also be above 0):
# far beyond any real aircraft, but small enough that the timeline's
# arithmetic stays well behaved.
_WAYPOINT_MAX = {"altitude_ft": 100000.0, "speed_kt": 2000.0, "turn_radius_km": 500.0, "accel_kts": 100.0}
# The one kind whose path doesn't end where it starts: flown once, then held
# (patterns_panel.NON_REPEATABLE_PATTERN_KINDS).
_ONE_PASS_PATTERN_KINDS = ("s_turn",)
# Speed used when a route somehow has none (validation asks for one on
# waypoint 1, so only an unvalidated route ever falls back to this).
_FALLBACK_SPEED_KT = 250.0
_KMS_PER_KT = 1.852 / 3600.0  # km per second at 1 kt


@dataclass(frozen=True)
class PlannedWaypoint:
    """One waypoint. Blank (None) values: altitude is filled in evenly by
    distance between its neighbours; speed keeps the previous waypoint's;
    turn radius is the tightest a coordinated turn manages at its speed;
    acceleration means the speed changes evenly over the whole next leg.
    speed_kt is the speed when passing this waypoint; accel_kts (kt per
    second) is the rate used leaving it toward the next waypoint's speed."""

    lat: float
    lon: float
    altitude_ft: float | None = None
    speed_kt: float | None = None
    turn_radius_km: float | None = None
    accel_kts: float | None = None


@dataclass(frozen=True)
class PlannedRoute:
    """route_type "waypoints" flies waypoints and then does end_action
    ("repeat": back to waypoint 1 and round again; "circle": orbit through
    the last waypoint; "stop": hold there). route_type "pattern" flies
    pattern_kind with pattern_params (the Flight Control window's fields:
    center_lat, center_lon, the kind's size fields, clockwise, plus
    altitude_ft and speed_kt), looping."""

    route_type: str
    waypoints: tuple[PlannedWaypoint, ...] = ()
    end_action: str = "repeat"
    pattern_kind: str = ""
    pattern_params: dict = field(default_factory=dict)


@dataclass(frozen=True)
class PlanState:
    """Where a planned emitter is at one moment. target_bank_deg is the
    coordinated-turn bank for the current segment (the tick eases the shown
    bank toward it); finished is True once a "stop" route (or a one-pass
    pattern) has reached its end and holds there with speed 0."""

    lat: float
    lon: float
    heading_deg: float
    altitude_ft: float
    speed_kt: float
    target_bank_deg: float
    vertical_speed_fps: float
    finished: bool


# --- storage ----------------------------------------------------------------


def _number(value: object) -> float | None:
    """value as a float when it is a real number (a bool is not one)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


_WAYPOINT_KEYS = ("altitude_ft", "speed_kt", "turn_radius_km", "accel_kts")


def planned_route_to_dict(route: PlannedRoute) -> dict:
    """The form stored in scenario files and the database (JSON-safe)."""
    return {
        "route_type": route.route_type,
        "waypoints": [
            {"lat": w.lat, "lon": w.lon, **{key: getattr(w, key) for key in _WAYPOINT_KEYS}}
            for w in route.waypoints
        ],
        "end_action": route.end_action,
        "pattern_kind": route.pattern_kind,
        "pattern_params": dict(route.pattern_params),
    }


def planned_route_from_dict(data: object) -> PlannedRoute | None:
    """Reads planned_route_to_dict's form back. Not a dict, or an unknown
    route_type, gives None (no planned route). A waypoint without a numeric
    lat and lon is skipped, so a hand-edited file with one bad point still
    loads the rest; an unknown end_action reads as "repeat"."""
    if not isinstance(data, dict) or data.get("route_type") not in ROUTE_TYPES:
        return None
    waypoints = []
    for item in data.get("waypoints") or []:
        if not isinstance(item, dict):
            continue
        lat, lon = _number(item.get("lat")), _number(item.get("lon"))
        if lat is None or lon is None:
            continue
        waypoints.append(PlannedWaypoint(lat, lon, *(_number(item.get(key)) for key in _WAYPOINT_KEYS)))
    end_action = data.get("end_action")
    # Pattern fields keep only true/false switches (e.g. clockwise) and
    # finite numbers; text, NaN and infinity are dropped, so
    # validate_planned_route reports them as missing instead of the
    # timeline failing on them.
    params = data.get("pattern_params") if isinstance(data.get("pattern_params"), dict) else {}
    kept = {}
    for key, value in params.items():
        number = _number(value)
        if isinstance(value, bool):
            kept[key] = value
        elif number is not None and math.isfinite(number):
            kept[key] = number
    return PlannedRoute(
        data["route_type"], tuple(waypoints), end_action if end_action in END_ACTIONS else "repeat",
        str(data.get("pattern_kind") or ""), kept,
    )


# --- validation ---------------------------------------------------------------


def _positive(value: float | None) -> bool:
    """True for a number above 0 ("not <= 0" would let NaN through)."""
    return value is not None and value > 0.0


def flyable(route: PlannedRoute) -> bool:
    """True when the route can be built into a timeline: no validation
    error other than an acceleration that doesn't fit its leg (the timeline
    spreads that speed change over the leg instead). Never raises: a route
    the validator itself can't work through counts as not flyable."""
    try:
        return all("doesn't fit" in message for message in validate_planned_route(route).values())
    except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError, OverflowError):
        return False


def validate_planned_route(route: PlannedRoute) -> dict:
    """The route's problems, keyed by waypoint index (an int, for the Route
    page's red table rows) or "route" / "pattern"; {} when it can be flown.
    Written as "not (in range)" so NaN (unreadable table text) fails too."""
    errors: dict = {}
    if route.route_type == "pattern":
        params = route.pattern_params
        missing = [
            key for key in ("center_lat", "center_lon", "altitude_ft", "speed_kt")
            + PATTERN_SIZE_FIELDS.get(route.pattern_kind, ()) + tuple(_PATTERN_ANGLE_FIELDS.get(route.pattern_kind, ()))
            if _number(params.get(key)) is None
        ]
        if route.pattern_kind not in PATTERN_KINDS:
            errors["pattern"] = "Choose a pattern."
        elif missing:
            errors["pattern"] = "Set the pattern's centre, size, altitude and speed."
        elif not (-90.0 <= params["center_lat"] <= 90.0 and -180.0 <= params["center_lon"] <= 180.0):
            errors["pattern"] = "The centre is out of range."
        elif not all(_positive(params[key]) for key in ("speed_kt",) + PATTERN_SIZE_FIELDS[route.pattern_kind]):
            errors["pattern"] = "Speed and size must be above 0."
        elif not all(params[key] <= _PATTERN_SIZE_MAX[key] for key in PATTERN_SIZE_FIELDS[route.pattern_kind]):
            errors["pattern"] = "The pattern is too big (up to 500 km across, 50 weave cycles)."
        elif not all(low <= params[key] <= high
                     for key, (low, high) in _PATTERN_ANGLE_FIELDS.get(route.pattern_kind, {}).items()):
            errors["pattern"] = "Headings must be 0-360° and an S-Turn's sweep 1-90°."
        elif not params["altitude_ft"] > 0.0:
            errors["pattern"] = "Altitude must be above 0 ft."
        elif params["speed_kt"] > _WAYPOINT_MAX["speed_kt"] or params["altitude_ft"] > _WAYPOINT_MAX["altitude_ft"]:
            errors["pattern"] = "At most 2000 kt and 100000 ft."
        elif "repeat_count" in params and params["repeat_count"] != int(params["repeat_count"]):
            # The path is built from int(repeat_count) weaves: 0.5 would give an empty path.
            errors["pattern"] = "Weave cycles must be a whole number (1-50)."
        return errors
    if len(route.waypoints) < 2:
        return {"route": "A route needs at least 2 waypoints."}
    for index, w in enumerate(route.waypoints):
        if not (-90.0 <= w.lat <= 90.0 and -180.0 <= w.lon <= 180.0):
            errors[index] = f"Waypoint {index + 1}: latitude -90..90 and longitude -180..180."
        elif index == 0 and w.speed_kt is None:
            errors[index] = "Waypoint 1 needs a speed: it is the starting speed."
        elif any(getattr(w, key) is not None and not _positive(getattr(w, key)) for key in _WAYPOINT_KEYS):
            errors[index] = f"Waypoint {index + 1}: altitude, speed, turn radius and acceleration must be above 0."
        elif any(getattr(w, key) is not None and getattr(w, key) > _WAYPOINT_MAX[key] for key in _WAYPOINT_KEYS):
            errors[index] = (f"Waypoint {index + 1}: at most 100000 ft, 2000 kt, a 500 km turn radius "
                             "and 100 kt/s acceleration.")
    if not errors:
        for index in build_timeline(route).infeasible_accel_rows:
            errors[index] = (
                f"Waypoint {index + 1}: at this acceleration the speed change doesn't fit in the next leg."
            )
    return errors


# --- the timeline -------------------------------------------------------------


@dataclass(frozen=True)
class _Piece:
    """A stretch of constant acceleration: starts at path distance s0_km
    and time t0_sec with speed v0_kms (km/s), accelerating at a_kms2."""

    t0_sec: float
    s0_km: float
    v0_kms: float
    a_kms2: float


class Timeline:
    """A planned route worked out once (build_timeline). state_at(t) looks
    the emitter up t seconds after Start Scenario; arrival_times_sec,
    leg_climb_fpm, lap_length_km, lap_time_sec and path_points feed the
    Route page and the 2D Map."""

    def __init__(self) -> None:
        self.arrival_times_sec: list[float] = []
        # leg_climb_fpm[k]: the climb (ft/min, negative = descent) of the
        # leg ending at waypoint k; None for waypoint 1 unless the route
        # repeats (then it is the closing leg's).
        self.leg_climb_fpm: list[float | None] = []
        self.lap_length_km = 0.0
        self.lap_time_sec = 0.0
        self.path_points: list[tuple[float, float]] = []
        self.infeasible_accel_rows: list[int] = []
        self._state = lambda t: None

    def state_at(self, t_sec: float) -> PlanState:
        """The emitter's state t_sec seconds after Start Scenario (t <= 0
        is the start)."""
        return self._state(max(0.0, t_sec))

    def path_3d(self, samples: int = 200) -> list[tuple[float, float, float]]:
        """The flown path with altitudes, (lat, lon, altitude_ft), for the 3D
        View's route line: state_at sampled evenly over one lap (or the
        whole route when it doesn't repeat). Worked out on the first call
        and kept, since the 3D scene asks for it every half second."""
        if getattr(self, "_path_3d", None) is None:
            end = self.lap_time_sec or (self.arrival_times_sec[-1] if self.arrival_times_sec else 0.0)
            states = [self.state_at(end * i / samples) for i in range(samples + 1)] if end > 0.0 else []
            self._path_3d = [(s.lat, s.lon, s.altitude_ft) for s in states]
        return self._path_3d


def _filled_values(
    route: PlannedRoute, default_altitude_ft: float,
) -> tuple[list[float], list[float], list[float]]:
    """Per waypoint: altitude, speed and turn radius with the blanks
    filled in (PlannedWaypoint's docstring). Altitudes are spread by
    straight-line distance like the SUT's scenario route (route_profile);
    before the first known altitude, the first known one; after the last,
    the last; none at all, default_altitude_ft."""
    waypoints = route.waypoints
    speeds = []
    for w in waypoints:
        speeds.append(w.speed_kt if w.speed_kt is not None else (speeds[-1] if speeds else _FALLBACK_SPEED_KT))
    distances = [0.0]
    for a, b in zip(waypoints, waypoints[1:]):
        distances.append(distances[-1] + haversine_distance_km(a.lat, a.lon, b.lat, b.lon))
    known = [i for i, w in enumerate(waypoints) if w.altitude_ft is not None]
    altitudes = []
    for i, w in enumerate(waypoints):
        if w.altitude_ft is not None:
            altitudes.append(w.altitude_ft)
            continue
        before = [j for j in known if j < i]
        after = [j for j in known if j > i]
        if not known:
            altitudes.append(default_altitude_ft)
        elif not before:
            altitudes.append(waypoints[after[0]].altitude_ft)
        elif not after:
            altitudes.append(waypoints[before[-1]].altitude_ft)
        else:
            j, k = before[-1], after[0]
            span = distances[k] - distances[j]
            fraction = (distances[i] - distances[j]) / span if span > 0 else 0.0
            altitudes.append(waypoints[j].altitude_ft + fraction * (waypoints[k].altitude_ft - waypoints[j].altitude_ft))
    radii = [
        w.turn_radius_km if w.turn_radius_km is not None else min_achievable_turn_radius_km(speed)
        for w, speed in zip(waypoints, speeds)
    ]
    return altitudes, speeds, radii


def _leg_pieces(
    length_km: float, v0_kt: float, v1_kt: float, accel_kts: float | None, t0: float, s0: float,
) -> tuple[list[_Piece], float, bool]:
    """The constant-acceleration pieces of one leg, its duration, and
    whether an entered acceleration couldn't fit the speed change in the
    leg (then the change is spread over the whole leg instead, as with a
    blank acceleration)."""
    v0, v1 = v0_kt * _KMS_PER_KT, v1_kt * _KMS_PER_KT
    if length_km <= 0:
        return [], 0.0, False
    infeasible = False
    if accel_kts is not None and v1 != v0:
        a = accel_kts * _KMS_PER_KT * (1.0 if v1 > v0 else -1.0)
        t_change = (v1 - v0) / a
        d_change = (v0 + v1) / 2.0 * t_change
        if d_change <= length_km:
            t_cruise = (length_km - d_change) / v1
            pieces = [_Piece(t0, s0, v0, a), _Piece(t0 + t_change, s0 + d_change, v1, 0.0)]
            return pieces, t_change + t_cruise, False
        infeasible = True
    # Even change over the whole leg: v1^2 = v0^2 + 2 a L, t = 2 L / (v0 + v1).
    duration = 2.0 * length_km / (v0 + v1)
    a = (v1 * v1 - v0 * v0) / (2.0 * length_km)
    return [_Piece(t0, s0, v0, a)], duration, infeasible


def _point_at_km(start: tuple[float, float, float], segments: list[Segment], s_km: float):
    """(lat, lon, heading_deg, segment_index) s_km along the path. Uses
    position_at_elapsed_time at 1 km/h (1/1.852 kt), where s_km
    kilometres take s_km hours, so its exact segment walking is reused."""
    lat, lon, heading, index, _finished = position_at_elapsed_time(
        start[0], start[1], start[2], segments, 1.0 / 1.852, s_km * 3600.0, repeat=False,
    )
    return lat, lon, heading, index


def build_timeline(route: PlannedRoute, default_altitude_ft: float = 3000.0) -> Timeline:
    """Works route out once (module docstring). default_altitude_ft is used
    only by a waypoint route with no altitude anywhere. The route should
    pass validate_planned_route; an unvalidated one still builds (missing
    speeds fall back to 250 kt) so the Route page can show partial times."""
    if route.route_type == "pattern":
        return _pattern_timeline(route)
    timeline = Timeline()
    waypoints = route.waypoints
    n = len(waypoints)
    if n < 2:
        w = waypoints[0] if waypoints else PlannedWaypoint(0.0, 0.0)
        still = PlanState(w.lat, w.lon, 0.0, w.altitude_ft or default_altitude_ft, 0.0, 0.0, 0.0, True)
        timeline._state = lambda t: still
        timeline.arrival_times_sec = [0.0] * n
        timeline.leg_climb_fpm = [None] * n
        return timeline
    altitudes, speeds, radii = _filled_values(route, default_altitude_ft)
    accels = [w.accel_kts for w in waypoints]
    points = [(w.lat, w.lon) for w in waypoints]
    repeat = route.end_action == "repeat"
    # The point indices of the lap and where its flying starts. A repeating
    # route goes round P0 P1 .. Pn-1 P0 P1 P2: every waypoint, P0 and P1
    # included, is then a rounded corner, and the lap runs from P1's corner
    # (index 1) to P1's corner again (index n + 1), starting the clock at
    # P0's corner (index n) so t = 0 is waypoint 1.
    if repeat:
        order = list(range(n)) + [0, 1, 2 % n]
        first, last, clock_index = 1, n + 1, n
    else:
        order = list(range(n))
        first, last, clock_index = 0, n - 1, 0
    path_points = [points[i] for i in order]
    segments, places = fillet_route(
        path_points, turn_radii_km=[radii[i] for i in order], speeds_kt=[speeds[i] for i in order],
    )
    start = (path_points[0][0], path_points[0][1], initial_bearing_deg(*path_points[0], *path_points[1]))

    # Pieces for each leg of the lap; times count from the lap's first point.
    pieces: list[_Piece] = []
    times = {first: 0.0}  # point index -> time of passing it within the lap
    leg_minutes = {}
    t = 0.0
    for k in range(first, last):
        i, j = order[k], order[k + 1]
        leg_pieces, duration, infeasible = _leg_pieces(
            places[k + 1] - places[k], speeds[i], speeds[j], accels[i], t, places[k],
        )
        if infeasible and i not in timeline.infeasible_accel_rows:
            timeline.infeasible_accel_rows.append(i)
        pieces += leg_pieces
        t += duration
        times[k + 1] = t
        leg_minutes[j] = (altitudes[j] - altitudes[i], duration / 60.0)
    lap_time = t
    offset = times[clock_index]
    timeline.lap_time_sec = lap_time
    timeline.lap_length_km = places[last] - places[first]
    timeline.path_points = sample_flight_path(*start, segments)
    if repeat:
        timeline.arrival_times_sec = [0.0] + [(times[k] - offset) % lap_time for k in range(1, n)]
    else:
        timeline.arrival_times_sec = [times[k] for k in range(n)]
    for k in range(n):
        entry = leg_minutes.get(k)  # (altitude change ft, minutes) of the leg ending at waypoint k
        timeline.leg_climb_fpm.append(None if entry is None else (entry[0] / entry[1] if entry[1] > 0 else 0.0))
    piece_starts = [p.t0_sec for p in pieces]
    leg_start_times = [times[k] for k in range(first, last)]

    def state_on_lap(t_lap: float) -> PlanState:
        """The state t_lap seconds after the lap's first point (0..lap_time)."""
        piece = pieces[max(0, bisect_right(piece_starts, t_lap) - 1)]
        dt = t_lap - piece.t0_sec
        s = piece.s0_km + piece.v0_kms * dt + 0.5 * piece.a_kms2 * dt * dt
        v = piece.v0_kms + piece.a_kms2 * dt
        k = first + max(0, bisect_right(leg_start_times, t_lap) - 1)
        i, j = order[k], order[k + 1]
        leg_length = places[k + 1] - places[k]
        fraction = min(1.0, max(0.0, (s - places[k]) / leg_length)) if leg_length > 0 else 1.0
        altitude = altitudes[i] + fraction * (altitudes[j] - altitudes[i])
        climb_ft_per_km = (altitudes[j] - altitudes[i]) / leg_length if leg_length > 0 else 0.0
        lat, lon, heading, index = _point_at_km(start, segments, s)
        speed_kt = v / _KMS_PER_KT
        return PlanState(
            lat, lon, heading, altitude, speed_kt, compute_bank_deg(segments[index], speed_kt),
            climb_ft_per_km * v,  # ft per km times km per s = ft per s
            False,
        )

    end_state = state_on_lap(lap_time)
    orbit = [Segment(kind="arc", heading_deg=end_state.heading_deg, radius_km=radii[-1], turn_deg=360.0)]

    def state(t_sec: float) -> PlanState:
        if repeat:
            return state_on_lap((t_sec + offset) % lap_time if lap_time > 0 else 0.0)
        if t_sec < lap_time:
            return state_on_lap(t_sec)
        if route.end_action == "stop" or radii[-1] <= 0:
            return PlanState(end_state.lat, end_state.lon, end_state.heading_deg, altitudes[-1], 0.0, 0.0, 0.0, True)
        # Circle: a right-hand orbit that starts (and passes again each
        # lap) at the last waypoint, at its altitude and speed.
        lat, lon, heading, _index, _finished = position_at_elapsed_time(
            end_state.lat, end_state.lon, end_state.heading_deg, orbit, speeds[-1], t_sec - lap_time, repeat=True,
        )
        return PlanState(lat, lon, heading, altitudes[-1], speeds[-1], compute_bank_deg(orbit[0], speeds[-1]), 0.0, False)

    timeline._state = state
    return timeline


def _pattern_timeline(route: PlannedRoute) -> Timeline:
    """A planned pattern: the Flight Control window's own path for the kind
    (pattern_flight_path), at the pattern's altitude and constant speed,
    looping; a one-pass kind (S-Turn) holds at its end."""
    params = route.pattern_params
    speed_kt, altitude_ft = params["speed_kt"], params["altitude_ft"]
    start_lat, start_lon, start_heading, segments = pattern_flight_path(route.pattern_kind, params)
    if not segments:
        raise ValueError("the pattern has no path")  # a second guard; validation should have refused it
    repeat = route.pattern_kind not in _ONE_PASS_PATTERN_KINDS
    timeline = Timeline()
    timeline.lap_time_sec = sum(segment_duration_sec(s, speed_kt) for s in segments)
    timeline.lap_length_km = timeline.lap_time_sec * speed_kt * _KMS_PER_KT
    timeline.path_points = sample_flight_path(start_lat, start_lon, start_heading, segments)

    def state(t_sec: float) -> PlanState:
        lat, lon, heading, index, finished = position_at_elapsed_time(
            start_lat, start_lon, start_heading, segments, speed_kt, t_sec, repeat,
        )
        if finished:
            return PlanState(lat, lon, heading, altitude_ft, 0.0, 0.0, 0.0, True)
        return PlanState(lat, lon, heading, altitude_ft, speed_kt, compute_bank_deg(segments[index], speed_kt), 0.0, False)

    timeline._state = state
    return timeline


def pattern_to_waypoints(route: PlannedRoute) -> PlannedRoute:
    """Convert to waypoints: one lap of the pattern's path sampled into
    waypoints, each with the pattern's altitude and speed. A closed pattern
    repeats; a one-pass pattern (S-Turn) stops at its end."""
    params = route.pattern_params
    start_lat, start_lon, start_heading, segments = pattern_flight_path(route.pattern_kind, params)
    points = sample_flight_path(start_lat, start_lon, start_heading, segments, points_per_arc=16)
    deduped = [points[0]]
    for lat, lon in points[1:]:
        if haversine_distance_km(*deduped[-1], lat, lon) > 0.01:
            deduped.append((lat, lon))
    closed = route.pattern_kind not in _ONE_PASS_PATTERN_KINDS
    if closed and len(deduped) > 2 and haversine_distance_km(*deduped[0], *deduped[-1]) <= 0.01:
        deduped.pop()  # the loop's end is its start; Repeat flies back to it
    altitude, speed = params.get("altitude_ft"), params.get("speed_kt")
    return PlannedRoute(
        "waypoints", tuple(PlannedWaypoint(lat, lon, altitude, speed) for lat, lon in deduped),
        end_action="repeat" if closed else "stop",
    )
