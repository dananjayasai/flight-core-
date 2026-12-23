# Routes and positions (group A) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline, this session) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Planned routes (waypoints or pattern) for airborne emitters, flown from Start Scenario, edited on an STK-style Route page and on the 2D Map; Position page with decimal / DMS / MGRS entry, a fixed-altitude choice and Pick on Map.

**Architecture:** A pure module (`planned_route.py`) builds a time-parameterised timeline once per route; the emitter tick looks it up at scenario time. A pure `mgrs.py` converts coordinates. Two new optional `MapMarker` fields (`planned_route`, `altitude_msl_m`) flow through the database, the scenario file (schema 6) and the Properties window bindings.

**Tech Stack:** Python 3, PySide6, SQLite. Checks are plain `python tests/check_*.py` scripts printing `..._OK`.

**Spec:** docs/superpowers/specs/2026-12-23-routes-and-positions-design.md

## Global Constraints

- Offline only; no new dependencies.
- Comments and docstrings say what the code does and how.
- Tests that build a MainWindow use a temporary `db_path` (never the real project database).
- Older scenario files (schema 1-5) and databases load unchanged.
- An emitter without a planned route behaves exactly as today.
- `MAX_COMFORTABLE_CLIMB_FPM` (1000) from `scenario_route.py` is the climb limit.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

---

### Task 1: Path helpers in emitters.py

**Files:** Modify `fgcore/mapping/emitters.py`, `fgcore/gui/main_window.py`.

**Produces:**
- `waypoints_to_segments(waypoints, speed_kt=0.0, max_bank_deg=..., turn_radii_km=None, speeds_kt=None)`: `turn_radii_km[i]` (one per waypoint, None = automatic) overrides the radius at interior corner i; `speeds_kt[i]` (one per waypoint) is the speed used for corner i's automatic radius. Both default None = today's behaviour.
- `pattern_flight_path(kind, params) -> (start_lat, start_lon, start_heading_deg, segments)`: moved verbatim from main_window's `_pattern_flight_path`; main_window imports it as `_pattern_flight_path`.

- [ ] Covered by Task 2's check (entered radius used; default call unchanged).
- [ ] Commit with Task 2.

### Task 2: planned_route.py - data, validation, timeline

**Files:** Create `fgcore/mapping/planned_route.py`, `tests/check_planned_route.py`.

**Produces:**
- `PlannedWaypoint(lat, lon, altitude_ft=None, speed_kt=None, turn_radius_km=None, accel_kts=None)`, `PlannedRoute(route_type, waypoints=(), end_action="repeat", pattern_kind="", pattern_params={})`; constants `ROUTE_TYPES = ("waypoints", "pattern")`, `END_ACTIONS = ("repeat", "circle", "stop")`.
- `planned_route_to_dict(route) -> dict`, `planned_route_from_dict(data) -> PlannedRoute | None`.
- `validate_planned_route(route) -> dict` - keys: waypoint index (int) or "route"/"pattern"; values: messages.
- `build_timeline(route, default_altitude_ft=3000.0) -> Timeline` with `state_at(t) -> PlanState`, `arrival_times_sec: list[float]` (one per waypoint), `leg_climb_fpm: list[float]`, `lap_length_km`, `lap_time_sec`, `path_points: list[(lat, lon)]` (for drawing).
- `PlanState(lat, lon, heading_deg, altitude_ft, speed_kt, target_bank_deg, vertical_speed_fps, finished)`.
- `pattern_to_waypoints(route) -> PlannedRoute` (Convert to waypoints).

Check cases (each asserted):
1. Straight 2-point route, 10 km at 300 kt, no accel: arrival[1] = 10/(300*1.852)*3600 s; state at half time is the midpoint.
2. Speed 200 -> 400 kt over a straight 20 km leg, blank accel: leg time = 2d/(v0+v1).
3. Entered accel 2 kt/s from 200 to 300 kt: 50 s accelerating, then constant; total time matches the closed form. Accel 0.1 kt/s on a 1 km leg -> validation error on that row.
4. Blank middle altitude is spread by distance; climb rates reported per leg.
5. A 90° corner with turn_radius_km=2.0 gives an arc segment of radius 2.0; default radius otherwise equals `min_achievable_turn_radius_km(speed)`.
6. Repeat: after one lap time, back at waypoint 1 (closing leg); positions continuous across the lap boundary.
7. Circle: long after the end, distance to the last waypoint never exceeds 2*radius and the turn is right-handed (heading increasing).
8. Stop: after the end, position = last waypoint, `finished` True, speed 0.
9. Pattern (circle) positions equal `position_at_elapsed_time` on `pattern_flight_path` at the same speed.
10. Same t twice -> identical state. Dict round trip; a bad waypoint entry is skipped; unknown end_action -> "repeat".
11. Validation: 1 waypoint -> error; first waypoint without speed -> error; lat 95 -> error.

- [ ] Write the check; run it; it fails (module missing).
- [ ] Implement Tasks 1-2; run the check -> `PLANNED_ROUTE_OK`.
- [ ] Commit.

### Task 3: mgrs.py - MGRS/UTM and DMS

**Files:** Create `fgcore/mapping/mgrs.py`, `tests/check_mgrs.py`.

**Produces:** `latlon_to_mgrs(lat, lon, digits=5) -> str | None` (None outside 80°S..84°N), `mgrs_to_latlon(text) -> (lat, lon)` (raises ValueError with a reason), `format_dms(value, is_lat) -> str`, `parse_dms(text, is_lat) -> float` (raises ValueError).

Check cases: published points (e.g. 0°N 0°E -> 31N AA 66021 00000; known DMA examples), Norway 32V and Svalbard zone exceptions, round trip within 1.5 m at a grid of points, 3-digit entry accepted, DMS `12°58'21.4"N` <-> 12.97261, `12 58 21.4 S` negative, `-12.5` accepted, out-of-range latitude -> None.

- [ ] Write check; fails; implement; `MGRS_OK`; commit.

### Task 4: Storage - marker fields, database, scenario file

**Files:** Modify `fgcore/mapping/models.py`, `fgcore/flightlog/database.py`, `fgcore/mapping/marker_store.py`, `fgcore/mapping/scenario.py`, `fgcore/gui/main_window.py` (save/load of emitters). Extend `tests/check_planned_route.py`.

**Produces:** `MapMarker.planned_route: PlannedRoute | None`, `MapMarker.altitude_msl_m: float | None`; columns `planned_route TEXT`, `altitude_msl_m REAL` (migration + `EDITABLE_MARKER_COLUMNS`); `MarkerStore.update_fields(planned_route=PlannedRoute|None, altitude_msl_m=...)` serialises the route; scenario `SCHEMA_VERSION = 6`, emitter keys `planned_route` (dict) and `altitude_msl_m` written only when set, validated when present.

Check cases: temp-db MarkerStore round trip of both fields; an old database without the columns migrates; `validate_scenario_data` accepts a v6 emitter with a planned route, rejects a malformed one, accepts a v5 file.

- [ ] Extend check; fails; implement; passes; commit.

### Task 5: Flying a planned route (MainWindow)

**Files:** Modify `fgcore/gui/main_window.py`. Create `tests/check_planned_route_ui.py` (flying part).

Behaviour (spec section 5): `_plan_start_sim`; `state["plan"]` rebuilt by `_rebuild_plan(marker_id)` on registration, Apply of `planned_route`, map drag, scenario load; tick branch before the speed guard; `live_override` set in `_on_airborne_emitter_edited` (existing emitter), `_on_airborne_route_start`, `_on_airborne_route_stop`; cleared by `reset_to_start`; scenario start arms (None), first play sets now, Quick Fly sets on first tick.

Check cases (offscreen MainWindow, temp db, fake sim clock where needed): a planned emitter sits at waypoint 1 while armed; after `_set_live_playing(True)` and advancing the sim clock, it is where `state_at(t)` says; Reset to Start returns it to waypoint 1; `_on_airborne_emitter_edited` overrides (position follows live code) until Reset; scenario save/load (v6) keeps the plan.

- [ ] Write; fails; implement; passes; commit.

### Task 6: Route page and 2D Map

**Files:** Create `fgcore/gui/widgets/planned_route_form.py`. Modify `fgcore/gui/widgets/object_property_pages.py`, `fgcore/gui/widgets/map_view.py`, `fgcore/gui/main_window.py`. Extend `tests/check_planned_route_ui.py`.

**Produces:** `PlannedRouteForm(QWidget)` with `changed`, `pick_on_map_requested`, `pattern_pick_requested`, `open_flight_control_requested` signals, `set_route(route, live_override)`, `route() -> PlannedRoute | None`, `set_picked_points(points)`, `set_pattern_center(lat, lon)`, `validation_errors()`, `show_errors()`; a `PlannedRouteBinding(EditBinding)` committing `{"planned_route": route}` via `on_apply`; `window.planned_route_binding` / `window.planned_route_form` on airborne windows; `MapView.set_planned_routes(routes)` where routes is a list of `(marker_id, name, path_points, waypoints)` and signal `planned_route_point_moved(int marker_id, int index, float lat, float lon)`.

Check cases: table columns and red cells; Arrival/Climb columns filled; Convert to waypoints; Pick on Map fills rows; Apply stores the route (marker + db); map drag moves a waypoint, updates the marker and an open clean page.

- [ ] Write; fails; implement; passes; commit.

### Task 7: Positions

**Files:** Modify `fgcore/gui/widgets/emitter_form.py`, `fgcore/gui/widgets/object_property_pages.py`, `fgcore/gui/main_window.py` (`_emitter_lat_lon_height_m`, `_platform_map_state`, position pick, settings), `fgcore/view3d/scene_feed.py`. Create `tests/check_positions.py`.

**Produces:** EmitterForm (ground kinds, Properties) gets `format_combo` (decimal/dms/mgrs), `lat_text`/`lon_text`/`mgrs_text` line edits, `altitude_combo` + `altitude_msl_spin` (Facility only), `pick_button` and signal `pick_position_requested`; `marker_fields()` adds `altitude_msl_m`; `validation_errors()` reports unreadable coordinate text; settings key for the format.

Check cases: the three formats show the same point and edits round trip to the spins; bad DMS/MGRS text -> error; Ship/Marine have no altitude row; `_emitter_lat_lon_height_m` gives altitude_msl_m when set and ground+mast otherwise; scene feed uses it; Pick on Map sets lat/lon on the open form.

- [ ] Write; fails; implement; passes; commit.

### Task 8: Docs and regression

**Files:** `progress/HOW_TO_USE.md`, `progress/PROGRESS_LOG.md`.

- [ ] Run the existing checks: scenario route (3), property pages, properties bugfixes, attachment bugfixes, mask detection/UI, view3d feed/panel, workspace tabs, emitter-related checks.
- [ ] Update both docs; commit.
