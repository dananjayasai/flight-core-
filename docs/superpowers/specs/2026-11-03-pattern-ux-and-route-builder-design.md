# Pattern UX Fixes + Multi-Point Route Builder - Design Spec

## Context

Four related requests about how patterns and routes are placed on the map:

1. Right-click "Fly Pattern Here" only offers Circle/Racetrack/Figure-8 - S-Turn, Standoff Orbit, and Straight-Line Run exist in the drag/drop tree but were never added here.
2. **Confirmed bug**: wherever you click (right-click or the tree) is used as a pattern's *center*, not its start - the aircraft/emitter actually starts flying from a point offset by the pattern's own radius/half-length, not from where you clicked.
3. The underlying geometry already supports a turn direction (`circle_flight_path`/`racetrack_flight_path`'s `clockwise`, `figure8_flight_path`'s `clockwise_first` - all in `fgcore/mapping/emitters.py`) but `MainWindow._pattern_flight_path` never threads it through from the params dict - every call site silently uses the hardcoded default. No UI exposes it either.
4. A new, more convenient way to build a multi-point route by clicking points on the map and confirming once, instead of the existing one-point-at-a-time "Add Route Waypoint To" (which already works but was undiscovered - fixed separately, see `PROGRESS_LOG.md` session 103) or typing waypoints by hand in the Custom Waypoints card.

## Goals

- Fix the center-vs-start placement bug for every click-to-place pattern path (right-click, the tree's click-to-arm, and Standoff Orbit's target-click).
- Expose the existing `clockwise`/`clockwise_first` parameters in `MapPatternParamsDialog` for Circle/Racetrack/Figure-8/Standoff Orbit, and add an equivalent direction toggle for S-Turn (its own direction is the sign of `sweep_deg`, already supported by `s_turn_flight_path` - no new geometry needed there either).
- Add S-Turn, Standoff Orbit, and Straight-Line Run to the right-click menu, each via the entry point that actually fits their real interaction (S-Turn: same list as Circle/Racetrack/Figure-8; Standoff Orbit: a new entry only shown when right-clicking an existing emitter marker; Straight-Line Run: a new entry that arms the existing two-click mechanism starting from the clicked point).
- Add a new multi-point route builder: right-click "Start Multi-Point Route Here" (New Airborne Emitter / Main Aircraft (SUT), mirroring "Fly Pattern Here"'s own two submenus) arms the mode and captures the clicked point as point 1; each left-click afterward adds another point with a live dashed preview; right-click while armed shows "Finish Route (N points)" / "Cancel Route" instead of the normal menu. Available in both Live and Simulation Mode (the map/tree is the same shared `MapPanel` in both - no mode-gating needed, confirmed by reading `MapView.contextMenuEvent`'s existing `_simulation_mode_active` check, which only gates the unrelated "Start Scenario Here" entry).

## Non-goals

- No dialog step for the new multi-point route (matches Straight-Line Run's own precedent exactly: fixed default altitude/speed, non-repeating, no interruption).
- No change to "Add Route Waypoint To" (the existing one-emitter-at-a-time mechanism) - it already works correctly, this adds an alternative, not a replacement.
- No change to any pattern's stored JSON schema (`scenario.py`) - `clockwise`/`clockwise_first` join `pattern_params` the same way every other dimension already does; the center-vs-start fix changes what numeric value gets computed for `center_lat`/`center_lon`, not the schema shape itself.

## Architecture

### 1. Center-vs-start fix

New helper in `fgcore/gui/main_window.py`, next to `_pattern_flight_path`:

```python
def _center_for_click_as_start(kind: str, click_lat: float, click_lon: float, params: dict) -> tuple[float, float]:
    """Given the point the user actually clicked and the params a pattern
    needs (minus center_lat/center_lon, which this computes), returns the
    center value that makes the pattern's own real start point land
    exactly on click_lat/click_lon - the fix for a confirmed bug where
    center_lat/center_lon were being set directly to the click, so the
    actual flight start ended up offset by the pattern's own radius/
    half-length instead of landing where the user clicked.

    Works generically for every center-based kind (circle/racetrack/
    figure8/standoff_orbit/s_turn all translate rigidly with their
    center - shifting the center by some delta shifts the computed start
    point by the exact same delta, true for all of them since none of
    their geometry depends on absolute position, only on the offset from
    center) by computing the path ONCE with the click used as a trial
    center, measuring how far that lands the start point from the actual
    click, and shifting the trial center by the opposite of that gap -
    rather than inverting each kind's own center-to-start formula by
    hand, which would have to be re-derived and re-verified per kind.
    "custom" (a plain waypoint list, used by Straight-Line Run and the
    new multi-point route builder) has no center concept at all and
    never calls this - its start is just waypoints[0] directly."""
    trial_params = dict(params)
    trial_params["center_lat"] = click_lat
    trial_params["center_lon"] = click_lon
    trial_start_lat, trial_start_lon, _start_heading, _segments = _pattern_flight_path(kind, trial_params)
    return click_lat + (click_lat - trial_start_lat), click_lon + (click_lon - trial_start_lon)
```

Every call site that currently does `params["center_lat"] = lat; params["center_lon"] = lon` directly from a click calls this first instead:

```python
center_lat, center_lon = _center_for_click_as_start(kind, lat, lon, params)
params["center_lat"] = center_lat
params["center_lon"] = center_lon
```

Call sites needing this change: `MainWindow._on_pattern_context_requested` (right-click "Fly Pattern Here"), and the tree's own pattern-click path (`MapView.set_armed_pattern`'s consumer, same `_on_pattern_context_requested` handler - confirmed by reading `map_panel.py`, the tree forwards to the identical `pattern_context_requested` signal `contextMenuEvent` already uses, so one fix covers both entry points). Standoff Orbit's target-click (`_on_standoff_orbit_target_requested`) is explicitly **excluded** - its center is deliberately the clicked *emitter's* position, not a point the aircraft should start at; that is correct as-is and must not change.

### 2. Clockwise/anticlockwise

`_pattern_flight_path` (`main_window.py`) gains explicit, read-from-params direction arguments on the three branches that already support one:

```python
if kind == "circle":
    return circle_flight_path(center_lat, center_lon, params["diameter_km"] / 2.0, clockwise=params.get("clockwise", True))
if kind == "racetrack":
    return racetrack_flight_path(
        center_lat, center_lon, params["orientation_deg"], params["length_km"], params["diameter_km"],
        clockwise=params.get("clockwise", True),
    )
if kind == "figure8":
    return figure8_flight_path(
        center_lat, center_lon, params["orientation_deg"], params["loop_diameter_km"] / 2.0,
        clockwise_first=params.get("clockwise", True),
    )
if kind == "standoff_orbit":
    return circle_flight_path(center_lat, center_lon, params["radius_km"], clockwise=params.get("clockwise", True))
```

`.get("clockwise", True)` rather than `params["clockwise"]`: a saved scenario from before this change, or any other params dict that never set it, keeps today's exact behavior (clockwise) rather than raising a `KeyError` - the same backward-compatible default pattern `MapMarker`'s own optional fields already use throughout this codebase.

S-Turn has no `clockwise` key - its direction is the sign of `sweep_deg` (already fully supported by `s_turn_flight_path`, confirmed by reading it: `[+s, -2s, +s]` bends right-then-left-then-right for positive `sweep_deg`, the mirror image for negative). The new UI control for S-Turn is a direction toggle that flips the sign of whatever sweep magnitude the user entered, rather than a `clockwise` boolean key - `_pattern_flight_path`'s S-Turn branch needs no change at all, since `sweep_deg` already flows through params unchanged.

`DEFAULT_PATTERN_DIMENSIONS`/`DIMENSION_FIELD_SPECS` (`fgcore/gui/widgets/patterns_panel.py`) gain a `clockwise` entry (a checkbox field, default `True`) for circle/racetrack/figure8/standoff_orbit, surfaced in both `MapPatternParamsDialog` (the map-shortcut dialog) and the Patterns tab's own per-kind dialog (same dict, same dialog class, already shared - confirmed by reading `_on_pattern_context_requested`'s own docstring: "Routes to the exact same two handlers the Patterns tab's own two buttons per card use"). S-Turn's existing sweep-angle field gets a direction toggle next to it instead of a new key.

### 3. Right-click menu additions

In `fgcore/gui/widgets/map_view.py`:

- `_PATTERN_MENU_KINDS` gains `("S-Turn", "s_turn")` - no other change needed, it already flows through the exact same `pattern_actions`/`pattern_context_requested` path as Circle/Racetrack/Figure-8.
- **Standoff Orbit**: `contextMenuEvent`'s existing `if marker is not None and marker.id is not None:` block (today only offering Remove/Stop Pattern) gains, when `marker.kind.is_emitter`, a new `"Standoff Orbit Around This"` submenu (New Airborne Emitter / Main Aircraft (SUT)), emitting the *existing* `standoff_orbit_target_requested` signal (`Signal(int, bool)` - marker_id, fly_with_sut) with this marker's id - the identical signal the tree's click-an-existing-marker flow already emits, so `MainWindow._on_standoff_orbit_target_requested` needs no changes at all.
- **Straight-Line Run**: the always-available part of the menu (not inside the marker-only block) gains a `"Straight-Line Run From Here"` submenu (New Airborne Emitter / Main Aircraft (SUT)). Choosing one calls `self.set_armed_straight_line_run(fly_with_sut)` **and** immediately sets `self._straight_line_run_first_point = (lat, lon)` (the right-click's own location becomes point A right away, rather than waiting for a first left-click) - the only new MapView code this needs, since the rest of the two-click mechanism is already built and unchanged.

### 4. Multi-point route builder

New state in `MapView.__init__`:

```python
self._route_builder_fly_with_sut: bool | None = None
self._route_builder_points: list[tuple[float, float]] = []
```

New signal (declared alongside `straight_line_run_requested`):

```python
multi_point_route_requested = Signal(list, bool)  # [(lat, lon), ...], fly_with_sut
```

New setter, following `set_armed_straight_line_run`'s exact mutual-exclusion pattern (and added as one more state every *other* `set_armed_*` setter clears when it arms something else, and one more check in `_any_armed()`):

```python
def set_armed_route_builder(self, fly_with_sut: bool | None) -> None:
    """Arms "click to add a point, right-click to finish" multi-point
    route mode - None disarms and discards any points captured so far.
    Mutually exclusive with every other armed state, same rule every
    other set_armed_* method already follows."""
    self._route_builder_fly_with_sut = fly_with_sut
    self._route_builder_points = []
    if fly_with_sut is not None:
        self._armed_emitter_kind = None
        self._armed_pattern = None
        self._armed_standoff_orbit = None
        self._straight_line_run_fly_with_sut = None
        self._straight_line_run_first_point = None
        self.setCursor(Qt.CrossCursor)
    elif not self._any_armed():
        self.setCursor(Qt.ArrowCursor)
```

`mousePressEvent`'s left-click branch, while route-builder armed, appends the clicked point and redraws (does **not** disarm or emit - unlike every existing armed mode, this one accepts an unbounded number of clicks until explicitly finished):

```python
if event.button() == Qt.LeftButton and self._route_builder_fly_with_sut is not None:
    lat, lon = self._to_latlon(event.pos())
    self._route_builder_points.append((lat, lon))
    self._invalidate_static()
    return
```

`contextMenuEvent` gains a new branch at its very top - the first time any armed state has ever changed what right-click itself does, rather than only what a fresh right-click's menu offers:

```python
if self._route_builder_fly_with_sut is not None:
    menu = QMenu(self)
    finish_action = None
    if len(self._route_builder_points) >= 2:
        finish_action = menu.addAction(f"Finish Route ({len(self._route_builder_points)} points)")
    cancel_action = menu.addAction("Cancel Route")
    chosen = menu.exec(event.globalPos())
    if chosen is finish_action:
        self.multi_point_route_requested.emit(list(self._route_builder_points), self._route_builder_fly_with_sut)
        self.set_armed_route_builder(None)
        self.armed_kind_consumed.emit()
    elif chosen is cancel_action:
        self.set_armed_route_builder(None)
        self.armed_kind_consumed.emit()
    return
```

(`Finish Route` only offered at 2+ points - a 1-point "route" is a plain waypoint, not what this feature is for; `Cancel Route` is always offered.)

The normal (unarmed) menu gains a `"Start Multi-Point Route Here"` submenu (New Airborne Emitter / Main Aircraft (SUT)), which calls `set_armed_route_builder(fly_with_sut)` **and** immediately appends `(lat, lon)` (this right-click's own location) as the first point - same "the click that starts it is already point 1" convention Straight-Line Run's new menu entry (section 3 above) also uses.

`keyPressEvent`'s Escape branch gains `self.set_armed_route_builder(None)` alongside the other four disarm calls it already makes.

A new paint method, called from `_rebuild_static_layer` right after `_paint_pattern_previews` (gated by the same `self._show_pattern_previews` toggle - a route being built is the same "planned, not yet live" category as a pattern preview):

```python
def _paint_route_builder_preview(self, painter: QPainter) -> None:
    """Dashed polyline + small numbered dots for the multi-point route
    currently being built (self._route_builder_points) - the live
    feedback this feature's whole point depends on, since the user is
    clicking several points before confirming anything."""
    if len(self._route_builder_points) < 1:
        return
    pen = QPen(QColor(255, 210, 90), 2, Qt.DashLine)
    painter.setPen(pen)
    points_px = [self._to_pixel(lat, lon) for lat, lon in self._route_builder_points]
    for a, b in zip(points_px, points_px[1:]):
        painter.drawLine(a, b)
    painter.setBrush(QBrush(QColor(255, 210, 90)))
    for i, pos in enumerate(points_px, start=1):
        painter.drawEllipse(pos, 4, 4)
        painter.drawText(pos + QPointF(6, -6), str(i))
```

`MapPanel` forwards the new signal exactly as it forwards every other `MapView` signal (`straight_line_run_requested`'s own forwarding line is the direct template):

```python
multi_point_route_requested = Signal(list, bool)
...
self.map_view.multi_point_route_requested.connect(self.multi_point_route_requested)
```

`MainWindow` connects it to a new handler, which is close to a direct copy of `_on_straight_line_run_requested` generalized from exactly 2 points to any number:

```python
def _on_multi_point_route_requested(self, points: list[tuple[float, float]], fly_with_sut: bool) -> None:
    """Multi-Point Route's click-to-build capture (MapView.multi_point_
    route_requested) - the same "custom" route _on_straight_line_run_
    requested already builds from exactly 2 clicks, generalized to any
    number >= 2 (enforced by MapView.contextMenuEvent's own route-
    builder branch, which only offers "Finish Route" at 2+ points)."""
    params = {
        "waypoints": points,
        "altitude_ft": DEFAULT_PATTERN_ALTITUDE_FT,
        "speed_kt": DEFAULT_PATTERN_SPEED_KT,
        "repeat": False,
    }
    if fly_with_sut:
        self._on_pattern_fly_with_sut_requested("custom", params)
    else:
        self._on_pattern_start_requested("custom", params)
```

No change needed to `_pattern_flight_path`'s existing `"custom"` branch, `waypoints_to_segments`, scenario save/load, or either of the two handlers this calls into - all of it already exists and already works for an arbitrary-length waypoint list (confirmed by reading `_pattern_flight_path`'s `"custom"` branch: `waypoints = params["waypoints"]` has no length assumption anywhere).

## Error handling

- Right-clicking "Finish Route" with fewer than 2 points is impossible by construction (the action isn't offered) - no error path needed.
- Right-clicking "Cancel Route" always works regardless of point count, including zero (the degenerate case of arming and immediately right-clicking without ever left-clicking) - `set_armed_route_builder(None)` handles an empty list the same as any other.
- Removing an emitter marker mid-route-build is unrelated and unaffected - the route builder only tracks raw lat/lon points, never a marker id, until Finish Route actually creates the new marker/route.

## Testing approach

No automated test suite - real, throwaway `QT_QPA_PLATFORM=offscreen` scripts, same convention as every other plan this project has shipped:

- `_center_for_click_as_start`: hand-verify for at least Circle (click should land exactly at the circle's own start point, which is always due north of center at the current radius - verifiable by re-deriving `circle_flight_path`'s own start formula) and Racetrack (a straight-leg start, not a curve) - assert the round-trip (`_pattern_flight_path(kind, {**params, "center_lat": fixed_center, "center_lon": fixed_center})`'s start) against the click point for a couple of concrete lat/lon/radius combinations.
- Clockwise/anticlockwise: assert `_pattern_flight_path`'s returned segments differ in turn direction (sign of `turn_deg`, or which of two segments comes first for figure8) between `clockwise=True` and `clockwise=False` for the same inputs, and that direction passed via `.get("clockwise", True)` with no key present reproduces today's exact existing segments bit-for-bit (the backward-compatibility guarantee).
- Right-click menu additions: offscreen `QTest`-style verification that the right menu items appear/are absent in the right conditions (marker vs. empty map, armed vs. unarmed) - matching how this project has verified `contextMenuEvent` additions before (see `docs/superpowers/plans/2026-11-02-scenario-setup-window.md`'s own Task 4/5 test style for the precedent).
- Multi-point route builder: simulate `mousePressEvent`-equivalent calls (append points directly, this project's established style for testing this class without a real event loop) through several points, then simulate the Finish Route branch and assert `multi_point_route_requested` fires with the exact accumulated list; assert Cancel Route clears state without emitting; assert `_any_armed()`/Escape correctly disarm it.
- The final whole-branch review must trace the full right-click-to-flying sequence for at least one of the newly-added patterns (confirm the aircraft/emitter really starts at the clicked point, facing the pattern's own first leg) and the full multi-point route sequence (arm, several left-clicks, Finish Route, confirm the resulting route matches exactly what was clicked) - individual task tests are expected to stub out real FlightGear/telnet timing the same way every prior plan's task tests have, so only the final review can catch an integration gap between them.

## Reuse (binding - the plan must not rebuild any of this)

- `circle_flight_path`/`racetrack_flight_path`/`figure8_flight_path`/`s_turn_flight_path`'s existing direction parameters - no new geometry, only new call-site plumbing.
- `MapPatternParamsDialog`/`DIMENSION_FIELD_SPECS`/`_DEFAULT_PATTERN_PARAMS` - the new `clockwise` field and S-Turn's direction toggle are new dict/field entries in existing dict-driven machinery, not a new dialog or a parallel system.
- `_on_pattern_start_requested`/`_on_pattern_fly_with_sut_requested`'s existing `"custom"` branch, `waypoints_to_segments`, and the entire route/pattern live-state machinery (`_airborne_emitter_state`, `_sut_pattern`) - the multi-point route builder produces exactly the same shape of params `_on_straight_line_run_requested` already does, reusing both handlers completely unchanged.
- `set_armed_straight_line_run`'s exact mutual-exclusion/disarm/cursor pattern, copied for `set_armed_route_builder` rather than inventing a different convention.
- `standoff_orbit_target_requested`'s existing signal and handler for the new "Standoff Orbit Around This" right-click entry - no new signal, no new handler.
