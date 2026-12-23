# Routes and positions (STK property pages, group A) - design

Date: 2026-12-23. Status: approved in brainstorming, to be built.

Part of "everything editable like STK" (docs/stk_reference/stk_property_pages.md).
The five groups are A routes and positions (this spec), B per-object graphics,
C detailed RF, D scenario-wide settings, E edit from the 3D View. Each group
has its own spec.

## 1. Goal

STK lets you plan an aircraft's route in its properties (a waypoint table with
altitude, speed, turn radius, acceleration and arrival time) and place a
facility by latitude/longitude in several formats with an altitude choice.
FlightCore today:

- an airborne emitter's Basic > Route page is only an "Open Flight Control..."
  button; routes and patterns are live commands that start flying at once, use
  one altitude and one speed for the whole route, and are saved only while
  running;
- a Facility/Ship/Marine Position page takes decimal degrees only, always puts
  the antenna on the terrain plus the mast height, and has no Pick on Map.

After this work:

- an airborne emitter has a **planned route** (waypoints or a pattern), part of
  the emitter like any other property: saved with the scenario, flown from
  Start Scenario on every run, back at its start after Reset to Start;
- the Position page takes decimal degrees, degrees-minutes-seconds or MGRS, can
  set a fixed altitude above sea level, and has Pick on Map.

## 2. User decisions (brainstorming answers)

| Question | Answer |
|---|---|
| Route model | Planned, like STK: saved whether running or not, flown from Start Scenario, reset by Reset to Start; Flight Control can still override it live. |
| Patterns in the Route page | Yes: Route type is Waypoints or Pattern; a button converts a pattern to an editable waypoint table. |
| Extra waypoint columns | All four: Turn radius, Acceleration, Climb rate (read-only), Arrival time (read-only). |
| End of a waypoint route | A choice per emitter: Repeat / Circle over the last waypoint / Stop there. Default Repeat. Patterns always loop. |
| Position options | All four: altitude choice, degrees-minutes-seconds, MGRS, Pick on Map. |
| Approach | A planned-route timeline worked out once, looked up by scenario time (not fed through the live machinery). |

## 3. Planned route: data

New pure module `fgcore/mapping/planned_route.py` (no Qt).

```python
@dataclass(frozen=True)
class PlannedWaypoint:
    lat: float
    lon: float
    altitude_ft: float | None = None     # None = spread evenly (see 4.3)
    speed_kt: float | None = None        # None = previous waypoint's speed
    turn_radius_km: float | None = None  # None = automatic radius from speed
    accel_kts: float | None = None       # kt per second; None = smooth default (see 4.2)

@dataclass(frozen=True)
class PlannedRoute:
    route_type: str                      # "waypoints" or "pattern"
    waypoints: tuple[PlannedWaypoint, ...] = ()
    end_action: str = "repeat"           # "repeat", "circle", "stop" (waypoints only)
    pattern_kind: str = ""               # same kinds as the Flight Control window
    pattern_params: dict = field(default_factory=dict)  # same fields as Flight Control, plus altitude_ft, speed_kt
```

- `planned_route_to_dict` / `planned_route_from_dict` read and write it. A bad
  entry in a hand-edited file is skipped the way `scenario_route.route_from_list`
  skips one, so the rest still loads; an unknown route_type or end_action reads
  as no planned route / "repeat".
- `validate_planned_route(route) -> dict[int | str, str]` gives the problems by
  row (waypoint index) or field name, for red cells on the Route page:
  at least 2 waypoints; latitude -90..90, longitude -180..180; the first
  waypoint has a speed; every entered altitude > 0, speed > 0, turn radius > 0,
  acceleration > 0; a speed change that the entered acceleration can't finish
  inside its leg (4.2); a pattern needs its kind's fields, an altitude and a
  speed > 0.

`MapMarker` gets `planned_route: PlannedRoute | None = None` (airborne
emitters only; ignored on other kinds).

## 4. Planned route: the timeline

`build_timeline(route) -> Timeline` works the whole flight out once;
`timeline.state_at(t_sec) -> PlanState(lat, lon, heading_deg, altitude_ft,
speed_kt, target_bank_deg, vertical_speed_fps, finished)` looks it up. The same
t always gives the same state.

### 4.1 Path geometry

- Waypoints go through the existing `waypoints_to_segments`, extended with an
  optional per-waypoint turn radius list (`turn_radii_km`, one entry per
  waypoint, None = today's automatic radius from speed). Callers that don't
  pass it are unchanged. The per-corner cap to what the legs have room for
  stays.
- The speed used for the automatic radius at a corner is that waypoint's
  speed (after blanks are filled in).
- **Repeat** adds a closing leg from the last waypoint back to the first, so
  the route is a loop that is flown round and round (no jump back).
- Each waypoint's place along the path is its corner's arc midpoint (the
  start of the path for waypoint 1, the end for the last one). Leg k runs
  between the places of waypoints k and k+1.
- A position along the path at distance s km comes from the existing
  `position_at_elapsed_time` (distance and time are interchangeable at a fixed
  speed).

### 4.2 Speed along a leg

- The speed at each waypoint is its own speed, or the previous waypoint's when
  blank.
- **Acceleration blank**: the speed changes evenly over the whole leg
  (constant acceleration from v_k to v_k+1 across the leg's length).
- **Acceleration entered on waypoint k**: leaving waypoint k the speed changes
  toward v_k+1 at that rate, then holds. If the leg is too short to get there
  at that rate, that cell is red (validation) rather than arriving at another
  speed.
- Times come from the exact constant-acceleration formulas, so arrival times
  are exact. On the Repeat closing leg the speed changes from the last
  waypoint's speed to the first's.

### 4.3 Altitude along a leg

- A blank altitude is filled in by distance between the nearest known
  altitudes before and after it (the same rule as the SUT's scenario route,
  `route_profile`); with none after, it keeps the one before. The first
  waypoint with no altitude takes the first known altitude after it; a route
  with no altitudes at all flies at the emitter's current altitude.
- Altitude changes linearly with distance along each leg, arriving at the
  next waypoint's altitude. `vertical_speed_fps` is the leg's climb at the
  current speed.

### 4.4 End of the route

- **Repeat**: loops for ever (via the closing leg).
- **Circle over the last waypoint**: after the last waypoint it orbits,
  turning right, on a circle that passes through the last waypoint, radius =
  that waypoint's turn radius (or the automatic one), at its altitude and
  speed, until the scenario ends.
- **Stop there**: holds the last waypoint's position, heading and altitude
  with speed 0 (`finished` = True).

### 4.5 Patterns

A planned pattern builds its segments with the same function the Flight
Control window uses for that kind (`_pattern_flight_path`, moved from
main_window.py into `fgcore/mapping/emitters.py` as `pattern_flight_path` so
the pure module can use it; main_window keeps the old name as an import), so
it flies exactly the same path, at its own altitude and constant speed,
looping. An S-Turn (the one kind that doesn't end where it starts,
`NON_REPEATABLE_PATTERN_KINDS`) flies once and then holds, like Stop there. **Convert to waypoints** samples the
pattern's path into waypoints (the existing `sample_flight_path`), each with
the pattern's altitude and speed, and switches the page to Waypoints.

### 4.6 What the timeline also gives

Per waypoint: arrival time from the start; per leg: climb rate in ft/min
(red over `MAX_COMFORTABLE_CLIMB_FPM`, the existing 1000 ft/min); totals:
length and time of one pass (one lap for Repeat).

## 5. Flying a planned route

- MainWindow keeps one `_plan_start_sim` (simulated seconds,
  `_sim_elapsed_clock`):
  - opening a scenario and Reset to Start set it to None: planned emitters sit
    at t = 0 (their first waypoint / pattern start);
  - the first play at the start (Start Scenario, Play, or FlightGear reporting
    un-pause - the existing `_scenario_start_armed` hand-off) sets it to now;
  - with no scenario start armed (Quick Fly), it is set on the first tick.
- `_airborne_emitter_state[id]["plan"]` holds the emitter's built Timeline
  (None = no planned route). It is rebuilt whenever the marker's planned route
  changes (Route page Apply, map drag, scenario load).
- In `_on_airborne_emitter_tick`, an emitter with a plan and no live override
  takes lat, lon, heading, altitude, speed, vertical speed and target bank
  from `plan.state_at(sim_now - _plan_start_sim)` (t = 0 while
  `_plan_start_sim` is None). The existing bank roll-rate ramp, persistence,
  FlightGear push, map, panels and logging then run unchanged. This branch
  runs before the loop's "speed 0 = skip" guard, so an emitter waiting at its
  start is still placed there.
- **Live override**: any live command from the Flight Control window or the
  Patterns panel (start route, start pattern, fly-to, edit speed / heading /
  altitude) sets `state["live_override"] = True`; from then the emitter runs
  on today's live code. Reset to Start clears the flag and the emitter goes
  back to its plan. The Route page shows "Under live control until Reset to
  Start" while the flag is set.
- An emitter without a planned route behaves exactly as today.

## 6. The Route page (airborne emitter, Basic > Route)

New widget `fgcore/gui/widgets/planned_route_form.py`, built on the scenario
route form (`scenario_route_form.py`: table, Pick on Map, climb column) rather
than from scratch. Replaces the page's single button.

- **Route type**: None / Waypoints / Pattern. None = no planned route.
- **Waypoints**: table columns Latitude, Longitude, Altitude (ft), Speed (kt),
  Turn radius (km), Accel (kt/s) (entered; blank allowed except lat/lon), Climb
  (ft/min) and Arrival (mm:ss) (shown only). Buttons Add, Insert, Delete,
  Pick on Map, Clear. **At the end**: Repeat / Circle over the last waypoint /
  Stop there. A total line, e.g. "6 waypoints · 182 km · 24 min 10 s".
- **Pattern**: kind, centre latitude/longitude (with Pick on Map), a
  **Size, altitude and speed...** button that opens the same dialog the map's
  "Fly Pattern Here" uses (`MapPatternParamsDialog`, so fields, ranges and
  defaults are shared), a one-line summary of the result, and **Convert to
  waypoints**.
- **Open Flight Control...** stays at the bottom.
- The live-override note (section 5).
- Problem cells/fields are red with the message, and OK/Apply is refused while
  any remain, as on the other property pages.
- Pick on Map arms the existing map route builder; each click adds a waypoint
  until the route is finished (right-click > Finish Route) or Esc.

## 7. 2D Map

- Each airborne emitter's planned waypoint route is drawn as a dashed line with
  waypoint dots and the emitter's name at the start (a planned pattern draws
  its path, no dots).
- Dragging a dot moves that waypoint: the marker's planned route is updated,
  the timeline rebuilt, the scenario marked modified, and an open Route page
  refreshed unless it has unapplied edits. This generalises the SUT scenario
  route's drawing and drag code to a list of routes.
- The 3D View does not draw planned routes in this group (it shows the
  emitters flying them); route lines in 3D belong to group B.

## 8. Positions (Facility, Ship, Marine: Basic > Position)

### 8.1 Coordinate format

- **Coordinate format**: Decimal degrees / Deg-min-sec / MGRS. The latitude
  and longitude boxes change to match (DMS: `12°58'21.4"N`, `77°35'40.0"E`;
  MGRS: one box, e.g. `43P GQ 12345 67890`). Positions are still stored in
  decimal degrees. The chosen format is remembered app-wide (settings store).
- New pure module `fgcore/mapping/mgrs.py`: WGS-84 UTM and MGRS conversion both
  ways (1 m precision, 5-digit easting/northing; fewer digits accepted on
  entry), the Norway and Svalbard zone exceptions, latitude 80°S..84°N; plus
  DMS formatting and parsing (accepting `12 58 21.4 N`, `12°58'21.4"N`,
  `-12.5`). Outside the MGRS range the MGRS box shows "—" and degrees must be
  used. Unreadable text is a red field with the reason.

### 8.2 Altitude

- **Altitude**: "On terrain + mast height" (today, the default) / "Fixed
  altitude above sea level" with a value in metres.
- `MapMarker` gets `altitude_msl_m: float | None = None` (None = on terrain +
  mast).
- The fixed altitude is the antenna height in the one shared helper
  `_emitter_lat_lon_height_m` (detection, line of sight, masking), in the
  no-terrain fallback in `_platform_map_state`, and in the 3D scene feed
  (`fgcore/view3d/scene_feed.py`).
- Ships and Marine craft do not show the Altitude row; they stay at sea level
  as today.

### 8.3 Pick on Map

A **Pick on Map** button: the next left click on the 2D Map sets the latitude
and longitude (Esc cancels).

## 9. Storage

- **Database** (`map_markers`): two new columns, added the existing way in
  `database.connect`'s migrations: `planned_route TEXT` (JSON, like
  `viewshed`) and `altitude_msl_m REAL`. `MarkerStore` reads and writes them;
  `update_fields` accepts them. Old databases upgrade automatically.
- **Scenario file**: each emitter gets optional `planned_route` (the dict
  form) and `altitude_msl_m`. `SCHEMA_VERSION` goes 5 -> 6. Version 5 files
  load with neither (no change for them). The live `route` key is still read
  and written as today; an emitter under its plan (no live override) has no
  live route, so none is written.

## 10. Tests

One runnable check script per area (plain `python`, prints `..._OK`); each must
fail on the code before the change.

- `tests/check_planned_route.py`: arrival times on a known straight route; an
  entered turn radius is used and the automatic one otherwise; blank and
  entered acceleration timing (exact formulas); acceleration that can't finish
  in its leg is a validation error; blank altitudes spread and climb rates;
  Repeat (closing leg, loops), Circle (passes through the last waypoint,
  constant radius), Stop (holds, finished); a pattern flies the same positions
  as Flight Control's path for that kind; the same t gives the same state;
  dict round trip and bad entries skipped.
- `tests/check_mgrs.py`: published reference points (UTM/MGRS tables), zone
  edges including Norway/Svalbard, round trips at many points, short MGRS
  entry, DMS parse/format, out-of-range gives "—".
- `tests/check_planned_route_ui.py` (offscreen, temporary database): Route
  page table, red cells, Convert to waypoints, Pick on Map fills rows; map drag
  updates the marker and the page; scenario v6 round trip, v5 file loads; an
  emitter with a plan sits at its start until Start Scenario, moves after it,
  returns on Reset to Start; a Flight Control command overrides it until
  Reset.
- `tests/check_positions.py`: the Position page's three formats round trip,
  bad text is red, Pick on Map sets lat/lon, Ships/Marine hide Altitude;
  detection/line-of-sight height and the 3D feed use `altitude_msl_m` when set
  and terrain + mast otherwise.
- Still passing: the scenario route, emitter, property pages, detection,
  masking and 3D feed checks.

## 11. Not in this group

Route lines in the 3D View (group B); display units (group D); planned routes
for the SUT (it has its scenario route); per-waypoint times typed in (STK's
"time" mode) - arrival times are shown, not entered.
