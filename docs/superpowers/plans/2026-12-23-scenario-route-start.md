# Scenario Route and Start Scenario Implementation Plan

**Goal:** a saved SUT route with per-waypoint altitude/speed, flown from a
paused airborne start when Start Scenario is pressed, pausing at the end.

**Spec:** docs/superpowers/specs/2026-12-23-scenario-route-start-design.md

**Execution:** inline (executing-plans), one commit per task.

## Global constraints

- Offline only; no new dependencies.
- Comments say what the code does and how.
- Tests build a MainWindow only with a temporary db_path; run with plain `python`.
- Old scenario files (no `meta.route`) must load and behave exactly as before.

## Tasks

1. **Route data** — `fgcore/mapping/scenario_route.py` (`RouteWaypoint`,
   `route_to_list`, `route_from_list`, `route_profile`, `profile_targets`,
   `leg_climb_rates_fpm`, `validate_route`); `ScenarioInfo.route`,
   `meta["route"]`, `validate_scenario_info` key `"route"`.
   Check: `tests/check_scenario_route.py` → `SCENARIO_ROUTE_OK`.
2. **Route page** — `fgcore/gui/widgets/scenario_route_form.py`
   (`ScenarioRouteForm`), SUT Properties page "Basic > Scenario Route",
   "Basic > Route" renamed "Basic > FlightGear Route".
   Check: `tests/check_scenario_route_form.py` → `SCENARIO_ROUTE_FORM_OK`.
3. **Map drawing and dragging** — `MapView.set_scenario_route`,
   `scenario_route_point_moved`, drag handling under any armed mode.
   Covered by task 4's check plus the form check.
4. **Running it** — MainWindow: Start Scenario toolbar action,
   `_scenario_route_armed`, `_begin_scenario_route`, profile targets in
   `_update_sut_pattern_guidance`, end pause, Pick on Map, drag handling,
   heading toward waypoint 1.
   Check: `tests/check_scenario_route_run.py` → `SCENARIO_ROUTE_RUN_OK`.
5. **Docs and regression** — HOW_TO_USE, PROGRESS_LOG; re-run
   check_property_pages, check_workspace_tabs, check_noon_start,
   check_connection_lost, check_terrain_editor_ui, check_view3d_panel.
