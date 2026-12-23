# Scenario Route and Start Scenario — Design Spec

Date: 2026-12-23. Approved in chat (approach A, draggable route waypoints).

## Goal

A scenario can hold the SUT's whole flight: an airborne start point with
start altitude and speed, then a list of route waypoints, each with its own
altitude and speed. The last waypoint is the end (its altitude is the end
altitude). Opening the scenario puts the SUT at the start, mid-air, paused.
A **Start Scenario** button un-pauses everything and the SUT flies the
route, climbing or descending steadily along each leg. At the last waypoint
everything pauses and the status bar says the scenario finished.

## User decisions (2026-12-23)

| Question | Answer |
|---|---|
| At the last waypoint | Pause everything (FlightGear, both clocks) and say "Scenario finished" |
| Altitude change between waypoints | Spread evenly over the leg, arriving at the waypoint's altitude |
| Airborne emitters | Wait until Start too |
| Building the route | Click points on the 2D Map, then fine-tune in a table; typing allowed |
| Flight method | Approach A: FlightCore's own pursuit guidance (`_sut_pattern`), not FlightGear's route manager, not the Fly-To queue |
| Dragging | Route waypoints drawn on the 2D Map can be dragged while the scenario is not running |

## What already exists and is reused

- `StartPosition` airborne mode (lat, lon, altitude, speed, heading), saved
  in the scenario "meta" block; `_apply_scenario_start` places the SUT there
  paused (`reposition_in_air`). Reset to Start calls it again.
- Airborne emitters run on `_sim_elapsed_clock`, which stops while paused,
  and Reset to Start puts them back at their path starts. "Everything waits"
  needs no new code.
- `_on_pattern_fly_with_sut_requested("custom", params)` flies a waypoint
  list with filleted turns and pursuit guidance; `_update_sut_pattern_guidance`
  tracks progress along the true path (`total_progress_km`) and knows when a
  non-repeating path is finished.
- The map's multi-point route builder (`MapView.set_armed_route_builder`,
  `multi_point_route_requested`): click points, right-click Finish.
- `_set_live_playing(playing)` pauses or plays FlightGear and both clocks.

## Design

### 1. Data — `fgcore/mapping/scenario_route.py` (new, pure, no Qt)

```python
@dataclass(frozen=True)
class RouteWaypoint:
    lat: float
    lon: float
    altitude_ft: float | None = None   # None = filled in evenly
    speed_kt: float | None = None      # None = previous leg's speed
```

- `ScenarioInfo.route: tuple[RouteWaypoint, ...] = ()`.
- Stored as `meta["route"]`: a list of `{"lat", "lon", "altitude_ft", "speed_kt"}`
  (`null` for blank). A file without it loads with an empty route; a
  malformed entry is skipped (same leniency as `_number_or`).
- `route_profile(start_lat, start_lon, start_alt_ft, start_speed_kt, route)`
  returns the filled profile: one point per waypoint plus the start, each
  `(distance_km_from_start, altitude_ft, speed_kt)` measured along the
  straight legs. A blank altitude is interpolated by distance between the
  nearest known altitudes before and after it. A blank speed takes the
  previous leg's speed (the start speed for leg 1). A waypoint's speed is
  the speed flown on the leg that ends at it.
- `profile_targets(profile, progress_km)` → `(altitude_ft, speed_kt)`:
  altitude linear within the leg containing `progress_km`; speed is that
  leg's speed. Before 0 → start values; past the end → end values.
- `leg_climb_rates_fpm(profile)` → one signed ft/min per leg:
  `Δalt / (leg_km / leg_speed)`. Used for the table's Climb column.
- Validation (in `validate_scenario_info`, key `"route"`):
  - a non-empty route needs an airborne start;
  - each waypoint: lat in [-90, 90], lon in [-180, 180], altitude > 0 when
    given, speed > 0 when given;
  - the last waypoint must have an altitude (it is the end altitude).

### 2. Building it — SUT Properties > Basic > Scenario Route (new page)

`ScenarioRouteForm` (new, `fgcore/gui/widgets/scenario_route_form.py`), with
the same interface as the other scenario forms (`set_values`, `apply_to`,
`show_errors`, `changed`), bound with `_InfoFormBinding`:

- Table columns: #, Lat, Lon, Altitude (ft, blank allowed), Speed (kt, blank
  allowed), Climb (ft/min, read-only, red above
  `MAX_COMFORTABLE_CLIMB_FPM = 1000`).
- Buttons: Add (a point 5 km past the last one, or past the start),
  Remove, Move Up, Move Down, **Pick on Map**.
- Pick on Map emits `pick_on_map_requested`; MainWindow arms the map's
  route builder and sends the finished click list back through
  `set_picked_points(points)`, which replaces the table rows (altitude and
  speed blank). The Properties window is non-modal, so the map stays usable.
- The page note says: the SUT starts heading toward waypoint 1 when a route
  is set (the Start Position heading is used only without a route).
- The New Scenario dialog is unchanged; a route is added afterwards here.
- The existing "Basic > Route" page (FlightGear's live route manager) is
  renamed "Basic > FlightGear Route" so the two can't be confused.

### 3. On the 2D Map

- `MapView.set_scenario_route(points, editable)`: draws the start point and
  the waypoints joined by a dashed line, each waypoint numbered with its
  altitude ("2 · 4500 ft", blank altitudes shown as the filled value in
  brackets).
- While `editable` (the scenario is not running), pressing within
  `_MARKER_HIT_RADIUS_PX` (14 px) of a waypoint and dragging moves it; release emits
  `scenario_route_point_moved(index, lat, lon)`. MainWindow stores it in
  `ScenarioInfo.route`, marks the scenario modified and refreshes the route
  drawing and an open Scenario Route page.
- Any armed map mode (emitter placement, route builder, ...) takes priority
  over dragging.

### 4. Running it

- `_apply_scenario_start` (scenario open, Reset to Start, connect after a
  pending start): stops any SUT pattern in progress, places the SUT at the
  start paused as today, but when a route exists the heading sent is the
  bearing from the start point to waypoint 1. It then sets
  `_scenario_route_armed = bool(route)`, shows the **Start Scenario**
  button, and makes the map route editable.
- **Start Scenario** is a green text action on the animation toolbar,
  visible only while a scenario sits at its start (after
  `_apply_scenario_start`, before the first play). Pressing it is the same
  as Play.
- The first `_set_live_playing(True)` while armed (Start Scenario, Play, or
  FlightGear reporting it was un-paused) disarms and calls
  `_begin_scenario_route()`:
  - calls `_on_pattern_fly_with_sut_requested("custom", params)` with
    waypoints = start point + route points, `altitude_ft`/`speed_kt` = the
    start values, `repeat=False`, `teleport=False`, and
    `params["scenario_route"] = profile`;
  - Speed Hold is always engaged for a scenario route (the SUT was just
    placed at the start speed, same reason teleport forces it).
  - hides Start Scenario; the map route stops being editable.
- Each guidance update with a `scenario_route` profile computes
  `profile_targets` at the current progress (progress scaled by
  `straight_length / path_length` so the filleted path maps onto the
  profile's straight-leg distances) and sends the altitude target when it
  moved ≥ 20 ft and the speed target when it moved ≥ 1 kt, at most once a
  second each.
- Pause/Play mid-run: guidance is position-based, so it resumes where it
  was. No change needed.
- Without a FlightGear connection Start Scenario is disabled like Play
  (existing `set_live_enabled`).

### 5. End

The route counts as finished when the path tracker says so, when the
furthest progress seen is within 0.1 km of the path's end, or when the SUT is
within 0.5 km of the last waypoint after flying at least half the route
(the tracker reads a hair short at the exact end and briefly jumps back
when an open path is overflown). Then: `_on_clear_sut_pattern()`,
`_set_live_playing(False)`, status bar "Scenario finished - Reset to Start
runs it again" (10 s). The scenario's stop time still applies as before,
whichever comes first. Reset to Start re-arms and shows Start Scenario.

### 6. Errors

- Route with no waypoints: Start Scenario just un-pauses (existing
  behaviour).
- A lost FlightGear connection disconnects (existing `connection_lost`).
- The climb column warns about legs steeper than 1000 ft/min; the aircraft
  still tries and keeps climbing past the waypoint if it can't keep up
  (`ponytail:` constant, not per-aircraft performance).

## Testing

- `tests/check_scenario_route.py` (pure): blank altitude interpolation,
  speed carry-forward, `profile_targets` inside and past legs, climb rates,
  meta round-trip, old file without `route` loads, validation messages.
- `tests/check_scenario_route_run.py` (offscreen MainWindow, temporary
  db_path, fake autopilot recording calls): open a scenario with a route →
  paused, heading toward waypoint 1, Start Scenario visible; Start → play
  sent, SUT pattern active with the profile, Speed Hold engaged; feed
  samples along the route → altitude targets follow the profile; feed a
  sample at the end → paused and "Scenario finished"; Reset → armed again;
  drag signal → route updated and scenario modified.
- `tests/check_scenario_route_form.py` (offscreen): table ↔ ScenarioInfo,
  blank cells, climb column colour, Pick on Map fills rows.
- Existing checks re-run: property pages, workspace tabs, noon start,
  connection lost, terrain editor UI.
- Live check by the user on the real FlightGear.

## Out of scope

Routes from a runway start (needs automatic take-off); waypoint arrival-time
or heading constraints; dragging the live Fly-To waypoints; per-aircraft
climb performance; changes to data logging.
