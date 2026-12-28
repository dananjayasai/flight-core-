# Edit from the 3D View (STK "everything editable", group E) - design

Date: 2026-12-26. Status: approved in brainstorming, to be built.

Part of "everything editable like STK" (docs/stk_reference/stk_property_pages.md).
The five groups are:
- A: routes and positions;
- B: per-object graphics;
- C: detailed RF;
- D: scenario-wide settings;
- E: edit from the 3D View (this spec).

A-D are merged.

## 1. Goal

What the 3D View (fc3d.exe, E1) can do today:
- a left click selects an object;
- in Edit mode, you can drag a Facility, Ship or Marine craft to move it, or drag its ring to turn it.

It can't do these:
- open an object's Properties;
- edit routes;
- add or delete objects;
- change any height.

Group E lets the user do from the 3D View what the 2D Map and the Properties windows already do:

1. **Open Properties from 3D.** A double-click on an object opens its Properties window. A right-click menu has Properties..., Look at, Hide in 3D and the 2D map's own items.
2. **Edit routes in 3D.** Waypoint routes can be edited:
   - drag a waypoint over the ground;
   - Shift+drag it up or down;
   - right-click it > Delete Waypoint;
   - right-click a leg > Insert Waypoint Here.
3. **Insert objects in 3D.** Right-click the ground > Add Emitter > a kind opens the same Insert dialog as the 2D Map, filled in with that point.
4. **Aircraft position and altitude, ground antenna height.** In Edit mode:
   - dragging an aircraft moves its whole planned path, and Shift+drag shifts its altitude;
   - Shift+drag on a ground object changes its antenna height.

## 2. Decisions (from brainstorming)

| Question | Decision |
|---|---|
| Who draws menus and dialogs | FlightCore (Qt). The viewer only reports gestures; every change uses the code the 2D Map and Properties windows use |
| Altitude gesture | Shift + drag. A plain drag keeps the altitude |
| Dragging an aircraft | Moves its whole planned path, shape kept (every waypoint, or the pattern centre). With no plan: its start position |
| When aircraft can be edited | Any time. During a run the aircraft continues from its current time on the moved path (as after a Route page Apply) |
| Shift+drag on a ground object | Antenna height: the mast height (terrain + mast mode), the altitude above sea level (fixed-altitude mode); ships and marine craft always change the mast |
| Which routes are editable | An aircraft's planned waypoint route, and the SUT's scenario route plus its start point (airborne start only). Pattern shapes move only with their aircraft |

## 3. Gestures

Always available, Edit mode or not:
- left click: select (as now);
- double-click: Properties;
- right-click: the menu.

Everything else needs the toolbar's **Edit** toggle.

| Target | Plain drag | Shift + drag |
|---|---|---|
| Facility / Ship / Marine body | move (as now) | antenna height (section 2) |
| Its facing ring | turn (as now) | - |
| Aircraft (airborne emitter) | move its whole planned path; no plan: its start position | every waypoint's altitude shifts by the same amount (a pattern: its altitude); no plan: its altitude |
| Route handle (waypoint, SUT start point) | move over the ground, altitude kept | move straight up or down |
| SUT | not draggable (FlightGear flies it; Move SUT Here... stays in the menu) | - |

- **Click or drag:** a press and release closer than `kClickTolerancePx` (4 px) is a click. A right-drag still zooms the camera, as now.
- **Double-click:** on an object it is used (the camera's fly-to does not run). Over the ground it still flies there.
- **Height drags:** the new height is where the pointer ray meets an upright plane through the grabbed point that faces the camera. This feels the same at any zoom. Below the ground (or below sea level for ships) the drag stops at the limit.
- **While dragging:** a ghost shows the result:
  - the existing arrow for ground objects;
  - a sphere for route handles;
  - the aircraft's marker for aircraft.

  A label shows the value in the scenario's altitude unit, rounded to whole feet or metres (section 5). Nothing changes until release.
- **Cancelling:** Esc cancels, and so does releasing over the sky. When Shift is pressed or released mid-drag, the gesture keeps the mode it started in.

## 4. Viewer -> FlightCore messages

These are added to the existing `selected`, `edit` (position or facing), `key`, terrain and camera messages.

- `{"type": "context", "screen_x", "screen_y", "object_id": str|null, "route": {"owner": str, "index": int}|null, "leg": {"owner": str, "after": int, "lat", "lon"}|null, "lat": float|null, "lon": float|null}`
  - Sent for a right-click with no drag.
  - `screen_x` / `screen_y` are global screen pixels (Win32 GetCursorPos), so the menu opens at the cursor in docked, popped-out and standalone modes.
  - `route` is the handle under the pointer. Handles are pickable only in Edit mode, like the drag handles.
  - `leg` is the nearest route segment within 8 screen pixels, found by projecting the handles. `after` is the index of the point before it; `lat` / `lon` is the point on the leg.
  - `lat` / `lon` is the ground under the pointer (null over the sky).
- `{"type": "open_properties", "id": str}`: a double-click on an object.
- `{"type": "edit", "id", "alt_delta_m": float}` on a ground object: Shift+drag. It carries how far the antenna went up (negative: down); FlightCore adds it to the stored mast height or fixed altitude. (Changed while building: an absolute height measured on the viewer's terrain could make a small drag jump where that terrain differs slightly from FlightCore's elevation grid.)
- `{"type": "edit", "id", "from": {"lat","lon"}, "to": {"lat","lon"}}`: an aircraft dragged. `from` is where it was grabbed (its pose at the press) and `to` is where it was released.
- `{"type": "edit", "id", "alt_delta_m": float}`: Shift+drag on an aircraft.
- `{"type": "route_point", "owner": str, "index": int, "lat", "lon"}` or `{..., "alt_m": float}`: a handle dragged or height-dragged.
  - Owner `"sut"`: index 0 is the start point, index i >= 1 is `route[i-1]`.
  - Owner `"<marker id>"`: index i is `planned_route.waypoints[i]`.

## 5. FlightCore -> viewer additions (scene message)

- `"route_handles": [{"owner": str, "points": [{"lat","lon","alt_m"}]}]`.
  - One entry per editable route: each airborne emitter with a waypoint planned route (not a pattern, and not while a live Flight Control route overrides it), and the SUT with an airborne start (the start point plus `route`).
  - The points are the waypoints at their profile altitudes, not the flown path drawn by `routes`.
  - Hidden owners (3D Graphics) get no handles.
- `"units": {"air": "ft"|"m", "ground": "ft"|"m"}`: the altitude units for the drag labels. Air is used for waypoints and aircraft; ground for masts and antenna heights. It follows the scenario's Units ("feet in the air, metres on the ground" = ft/m).
- Both are optional and lenient: a scene without them parses with no handles and ft/m.

In Edit mode the viewer draws each handle as a small sphere (6 px on screen, in the owner's colour) with a thin line to the ground. The layer is hidden outside Edit mode and when the Routes layer is off.

## 6. Applying edits in FlightCore

- **Checking.** `validate_edit` in `fgcore/view3d/scene_feed.py` is extended, and a new `validate_route_point` is added. Both raise `EditRejected` with a reason for:
  - an unknown object, owner or index;
  - a non-finite or out-of-range value (Position page limits for masts and altitudes, the waypoint altitude limits for routes);
  - an aircraft with a plan that can't be moved;
  - a SUT that starts on a runway.

  The controller shows "Not applied: <reason>" and resends the scene, so a refused drag snaps back (as now).
- **Route points:**
  - a marker waypoint goes through `MainWindow._on_planned_route_point_moved`;
  - a SUT route point goes through `_on_scenario_route_point_moved`;
  - the SUT start point goes into `start_position`.

  Each gains an altitude form: the waypoint's `altitude_ft` / `start_position.altitude_ft`, converted from metres. The existing effects follow:
  - the plan is rebuilt;
  - the map redraws;
  - an open Route page reloads if it has no unapplied edits;
  - the scenario is marked modified.
- **Aircraft path move:** the drag becomes an offset north and east in metres (from `from` to `to`). That offset is applied at each waypoint, or at the pattern centre, or at the marker position when there is no plan, so the shape doesn't stretch with latitude. The result is stored like a Route page Apply, then `_rebuild_plan` runs. A running aircraft continues from its current time on the moved path.
- **Aircraft altitude:** `alt_delta_m` is added to every waypoint that has its own altitude, or to the pattern's altitude, or to the live altitude when there is no plan. It is clamped to the waypoint altitude limits.
- **Ground antenna height:**
  - terrain + mast mode: mast = antenna altitude minus the ground height (the same terrain lookup as the Position page; sea level with no terrain), clamped to the mast limits;
  - fixed-altitude mode: `altitude_msl_m`;
  - ships and marine craft: mast = antenna altitude.

  The result is applied like a Position page Apply. An open Properties window's form is updated in place (as for moves today).
- **Right-click menu:** `MapView`'s menu building becomes `MapView.exec_context_menu(global_pos, lat, lon, marker, extra)`. `contextMenuEvent` calls it, and so does the 3D controller (through MainWindow). `extra` is the 3D items. With no ground point (sky), only the object and route items are shown. The 3D items:
  - on an object: **Properties...** (the existing open), **Look at** (camera message), **Hide in 3D** (3D Graphics show_3d = False, applied like the 3D Graphics page);
  - on a route handle: **Delete Waypoint** (refused with a message when it would leave fewer points than a route needs);
  - on a route leg: **Insert Waypoint Here** (the new point sits at the leg point, at the average altitude of its two ends).
- **Double-click** opens the object's Properties (`open_marker_properties` / SUT Properties).
- There is no undo, as on the 2D Map.

## 7. Testing

- `tests/check_edit_3d.py` (new), with a temporary database:
  - each message's validation and refusals;
  - route point move and altitude for a planned route and the SUT route and start point;
  - aircraft offset for a waypoint route and a pattern;
  - aircraft altitude delta;
  - antenna height in each mode;
  - route_handles in the scene (and none for patterns or hidden owners);
  - the context menu's items for an object, a handle, a leg, the ground and the sky (the menu built, not shown);
  - Delete and Insert Waypoint.
- The viewer `--selftest` gets new parts:
  - handles drawn in Edit mode and hidden outside it;
  - a handle picked;
  - the height-plane maths;
  - the context message for a handle, a leg and the sky;
  - double-click on an object (open_properties, no fly-to) and on the ground;
  - Shift+drag sending `alt_delta_m` / `route_point` with `alt_m`.
- The full suite before merge. Live checking is the user's.

## 8. Build order

1. FlightCore side of edits: validate/apply for route points, aircraft offset and altitude, and antenna height. The scene gains `route_handles` and `units`. Checks use simulated messages.
2. The right-click menu refactor plus the 3D context and open_properties handling.
3. Viewer: handles layer, context and double-click messages, Shift+drag height plane, route point drags, aircraft drags. Then rebuild and self-test.
4. Docs (HOW_TO_USE, PROGRESS_LOG) and the full suite.

## 9. Not in this group

- Pattern shape handles (centre and radius drags); the Route page can turn a pattern into waypoints.
- Undo.
- Editing attachments (beam pointing) in 3D.
- Editing terrain in 3D beyond what E2 already does.
- Dragging the SUT itself.
