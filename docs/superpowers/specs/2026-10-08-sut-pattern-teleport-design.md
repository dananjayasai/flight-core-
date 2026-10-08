# SUT Pattern Teleport + Start Marker — Design Spec

## Goal

Today, "Fly Pattern Here" for the main aircraft (the SUT) already centers
the pattern's own geometry exactly on the right-click point
(`_pattern_flight_path`'s `start_lat`/`start_lon`/`start_heading_deg`
already come straight from the dialog's params) — but the *real*
aircraft still has to physically fly there and get intercepted by the
existing pursuit-guidance capture phase from wherever it currently is.
For iterative testing, that means taking off and flying over every
single time before the pattern itself even begins. This spec adds an
explicit **Teleport** option that instead places the real aircraft
directly on the pattern's own start state, and a **distinctive, persistent
map marker** showing where any SUT pattern (teleported or not) began,
visible for as long as the pattern keeps running — including through
every lap of a repeating loop.

## Non-goals

- **Not a general "move the aircraft anywhere" feature.** This is
  scoped specifically to "Fly Pattern Here" for the SUT — there's no
  standalone teleport button independent of starting a pattern.
- **Not applied to airborne emitters.** Emitters are synthetic
  Nasal-driven entities with no real flight dynamics — their position
  already gets written directly and immediately (see
  `AutopilotController.set_airborne_emitter_position`). This spec is
  about the real, JSBSim-simulated main aircraft specifically, which
  is a materially different and riskier operation.
- **Not always-on.** Per the approved design choice, today's existing
  "fly over and intercept" behavior for the SUT remains the default;
  Teleport is an explicit, separate opt-in checkbox in the dialog that
  already pops up for every "Fly Pattern Here" click.

## Architecture

### Reposition mechanism (`fgcore/autopilot/controller.py`)

A new `AutopilotController.reposition_aircraft(lat: float, lon: float,
altitude_ft: float, heading_deg: float, speed_kt: float) -> None`
method, following the EXACT existing pattern
`set_airborne_emitter_position` already uses (`_submit(action, label)`
wrapping a closure that calls `client.set(path, value)` in a plain
loop) — `AutopilotController._run`'s own dispatch loop already drains
and batches every currently-queued action into one shared
`TelnetPropertyClient.batch()` burst (see that class's own docstring),
so this method needs no new batching code of its own; it gets the
same "collapse N round trips into ~1" benefit for free just by
following the established shape.

**Why this needs a freeze, unlike emitter position writes**: an
airborne emitter has no real flight dynamics computing its own
position each frame, so writing to its position properties always
"sticks" immediately. The real aircraft's position/orientation/
velocity properties are continuously recomputed by the running JSBSim
integration — writing to them while unfrozen risks the FDM overwriting
the write on its very next frame (anywhere from a silent no-op to a
visible snap-back). FlightGear's own standard, documented mechanism
for a safe live reposition is to briefly freeze position integration,
write the full new state in one burst, then unfreeze — the action
closure does exactly this:

```python
def action(client: TelnetPropertyClient):
    with client.batch():
        client.set("/sim/freeze/position", True)
        client.set("/position/latitude-deg", lat)
        client.set("/position/longitude-deg", lon)
        client.set("/position/altitude-ft", altitude_ft)
        client.set("/orientation/heading-deg", heading_deg)
        client.set("/orientation/pitch-deg", 0.0)
        client.set("/orientation/roll-deg", 0.0)
        client.set("/velocities/uBody-fps", speed_kt * 1.68781)  # kt -> ft/s
        client.set("/velocities/vBody-fps", 0.0)
        client.set("/velocities/wBody-fps", 0.0)
        client.set("/velocities/vertical-speed-fps", 0.0)
        client.set("/sim/freeze/position", False)
```

(Exact property paths/order to be double-checked against a running
FlightGear session during implementation — see Known Limitations.
`/sim/freeze/position` specifically, not `/sim/freeze/master`, since a
full-master freeze would also pause time-of-day/AI traffic/instruments
for the duration — overkill for what should be a sub-100ms position
injection.)

### Wiring into the SUT pattern flow

`MapPatternParamsDialog` (`fgcore/gui/widgets/...`, wherever it's
defined — see Integration points) gains one new checkbox, **"Teleport
aircraft to start"**, unchecked by default, alongside the existing
size/altitude/speed/repeat fields. `dialog.dimensions()`'s returned
dict gains a `"teleport": bool` key.

`_on_pattern_context_requested` (`fgcore/gui/main_window.py`) passes
this through unchanged — `params["teleport"]` simply rides along with
every other param already flowing to `_on_pattern_fly_with_sut_requested`.

`_on_pattern_fly_with_sut_requested`: **one real wrinkle, caught while
working out the exact wiring** — the telnet write `reposition_aircraft`
queues is asynchronous (runs on `AutopilotController`'s own worker
thread); it has not reached FlightGear yet, let alone been reflected
back in a telemetry sample, at the moment `self._sut_pattern` gets
built. `self._last_aircraft_position` at that instant is still the
**pre-teleport** position — so the dict's existing default
(`(self._last_aircraft_position or (start_lat, start_lon))`) would
seed `"last_lat"`/`"last_lon"` with stale, wrong-side-of-the-map data
for a teleport specifically, not "fall out for free" as originally
assumed here. The fix is a one-line override, not a new code path:
when `params.get("teleport")` is true, seed `"last_lat"`/`"last_lon"`
directly from `start_lat`/`start_lon` instead of consulting
`self._last_aircraft_position` at all — since the aircraft is *about*
to be placed exactly there, this is simply the correct value to assume
up front, matching what the real position will shortly become anyway.
Concretely:
```python
if params.get("teleport"):
    last_lat, last_lon = start_lat, start_lon
else:
    last_lat, last_lon = self._last_aircraft_position or (start_lat, start_lon)
```
used for the dict's `"last_lat"`/`"last_lon"` entries in both cases
(the non-teleport branch is exactly today's existing expression,
unchanged in behavior — just refactored so both branches share one
shape). Then, after the dict is built:
- If `params.get("teleport")`: call `self._autopilot.reposition_aircraft
  (start_lat, start_lon, params["altitude_ft"], start_heading_deg,
  params["speed_kt"])`. With the `last_lat`/`last_lon` fix above, the
  aircraft is already assumed to be exactly on the pattern's own start
  state — there is no gap for the existing capture-phase logic to
  close, and nothing else in `_update_sut_pattern_guidance` needs
  special-casing beyond that one seed value.
- Not called at all when the checkbox is unchecked — today's exact
  fly-over-and-intercept behavior, including its own existing
  `last_lat`/`last_lon` seeding, is completely unchanged in that case.

**A second, analogous wrinkle in the same function, further down**:
the existing Speed Hold engagement gate (`engaging_speed_hold =
current_groundspeed_kt is None or current_groundspeed_kt <
_SUT_PATTERN_STATIONARY_SPEED_KT`, where `current_groundspeed_kt =
self._last_aircraft_groundspeed_kt`) exists specifically to avoid
yanking the throttle on an aircraft that's already stably flying at
some other real speed. That reasoning doesn't apply after a teleport
— `self._last_aircraft_groundspeed_kt` there is still the **pre-teleport**
speed (same staleness source as the position above), and the real
velocity has just been set directly to `params["speed_kt"]` via
`reposition_aircraft`'s own velocity write. If the pre-teleport speed
happened to be above `_SUT_PATTERN_STATIONARY_SPEED_KT` (e.g. the
aircraft was cruising fast before the teleport), `engaging_speed_hold`
would evaluate `False` and leave the throttle unmanaged — at whatever
power setting it had *before* the teleport, which would then fight to
re-accelerate the aircraft away from the speed the teleport just set.
Fix: when `params.get("teleport")` is true, `engaging_speed_hold` is
unconditionally `True` — a teleport is exactly the "this aircraft is
not already stably flying something else" case the existing gate's
own reasoning describes, just arrived at a different way than genuinely
sitting stationary. The line just below it,
`feasibility_speed_kt = params["speed_kt"] if engaging_speed_hold else
current_groundspeed_kt`, needs no separate change — it already reads
correctly (`params["speed_kt"]`) once `engaging_speed_hold` is `True`.

### The pattern-start marker

`MapView` (`fgcore/gui/widgets/map_view.py`) gains `set_sut_pattern_start
(lat: float, lon: float) -> None` / `clear_sut_pattern_start() -> None`,
mirroring the existing `set_sut_pattern_preview`/`clear_sut_pattern_preview`
pair exactly (same file, same storage-field-plus-dirty-flag shape,
same paint-layer the amber pattern-outline polyline already uses).
`MapPanel` (`fgcore/gui/widgets/map_panel.py`) gets the matching thin
passthroughs (`set_sut_pattern_start`/`clear_sut_pattern_start`, each
just forwarding to `self.map_view.<same name>`), mirroring its own
existing `set_sut_pattern_preview`/`clear_sut_pattern_preview`
passthroughs exactly (`map_panel.py:364-368`) — `main_window.py` calls
through `self._map_panel.<name>(...)`, never `self._map_panel.map_view.
<name>(...)` directly, matching how the preview pair is already called.
Drawn as a small, visually distinct marker (a flag or star icon — NOT
reusing the amber polyline color, so it's distinguishable from the
path itself at a glance) fixed at the pattern's own `start_lat`/
`start_lon`, independent of where the aircraft currently is on the
loop.

Per the approved scope, this applies to **every** SUT pattern flight,
teleported or not: `_on_pattern_fly_with_sut_requested` calls
`self._map_panel.set_sut_pattern_start(start_lat, start_lon)`
unconditionally, right alongside its existing
`set_sut_pattern_preview(...)` call. Per the approved lifetime,
`clear_sut_pattern_start()` is added at the exact same call site that
already calls `clear_sut_pattern_preview()` when a SUT pattern stops —
`_on_clear_sut_pattern` (`fgcore/gui/main_window.py:3925`, the real
"Stop SUT Pattern" handler — also reached from `_on_clear_target`/
`_set_active_target` for mutual exclusivity, so clearing it there
covers every path that ends a SUT pattern, not just the explicit Stop
button).

## Data model

No new persisted data model. `params["teleport"]` is an ordinary,
transient dict key living only as long as the one `_on_pattern_context_
requested` call that builds it — nothing is saved to settings or the
database.

**Correction (added during the final whole-branch review):** the
original text above also claimed nothing needed to remember whether a
teleport happened, "once the aircraft is on the path, it's on the path,
same as if it got there by flying" — this turned out to be false. The
telnet reposition write is asynchronous, so several telemetry samples
still carrying the aircraft's PRE-teleport position reliably arrive
before the real teleport lands, and `_update_sut_pattern_guidance` has
no other way to tell those apart from genuine route-tracking data. The
shipped code DOES remember this: `self._sut_pattern` carries a
`"teleport_pending"` flag (plus a `"teleport_deadline"` timeout) so the
guidance tick can ignore stale samples entirely until the real arrival
is confirmed. See `fgcore/gui/main_window.py`'s `_update_sut_pattern_
guidance` for the actual shipped mechanism, and `params["teleport"]`
itself also ends up riding inside `self._sut_pattern["pattern_params"]`
(via `dict(params)`) alongside everything else — harmless, since
nothing reads it back out from there, but the original claim that
nothing teleport-related would be stored was incomplete.

## Integration points (UI)

- **`MapPatternParamsDialog`** (`fgcore/gui/widgets/patterns_panel.py:324`
  — the dialog that collects size/altitude/speed/repeat for "Fly
  Pattern Here", used by `_on_pattern_context_requested` for both the
  SUT and new-emitter branches): gains the new checkbox. Only relevant
  when `fly_with_sut` is true for this invocation — shown/enabled only
  on that branch (a new airborne emitter has no real flight dynamics
  to teleport in the first place; its position is just wherever the
  dialog's own center point says).
- **`fgcore/autopilot/controller.py`**: new `reposition_aircraft` method
  as above.
- **`fgcore/gui/main_window.py`**: `_on_pattern_fly_with_sut_requested`
  extended to call `reposition_aircraft` (conditionally) and
  `self._map_panel.set_sut_pattern_start` (unconditionally);
  `_on_clear_sut_pattern` extended to also call
  `self._map_panel.clear_sut_pattern_start`.
- **`fgcore/gui/widgets/map_view.py`**: new `set_sut_pattern_start`/
  `clear_sut_pattern_start` + the new marker's own paint code.
- **`fgcore/gui/widgets/map_panel.py`**: new thin passthroughs for both,
  mirroring `set_sut_pattern_preview`/`clear_sut_pattern_preview`'s own
  existing passthroughs exactly.

## Known limitations (flagged now, not discovered live and patched later)

- **This cannot be fully verified by a throwaway Python script, unlike
  almost everything else built this session.** The property names,
  the freeze/unfreeze sequence, and the unit conversion (knots to
  ft/s for `uBody-fps`) are based on FlightGear's well-documented,
  standard property tree — not invented — but nothing about "does the
  real aircraft actually settle smoothly, or does it visibly snap/
  tumble/stutter" can be confirmed without a real running FlightGear
  session. This needs your own live test before being trusted, more so
  than any other feature built this session — please specifically watch
  the aircraft's behavior at the moment of teleport, not just whether
  the pattern subsequently flies correctly.
- **Body-axis velocity vs. true airspeed**: setting `uBody-fps` alone
  assumes the aircraft is repositioned wings-level with zero sideslip/
  climb (matching pitch=0, roll=0 above) — a reasonable assumption for
  "start of a level pattern," but worth confirming against a real
  session rather than assumed correct from the property names alone.
- **No altitude/terrain sanity check.** If the dialog's altitude field
  is set below actual terrain elevation at the clicked point, this
  will reposition the aircraft into the ground. Matches this project's
  existing "trust the user's own input, don't second-guess it" posture
  elsewhere (e.g. the Manual lat/lon/altitude/heading/speed Apply
  dialog for emitters has no terrain check either) — not treated as a
  gap unique to this feature.

## Testing approach

No automated test suite in this project — throwaway Python scripts for
everything that doesn't require live FlightGear:

- `reposition_aircraft`: verify it calls `client.set` with the exact
  expected path/value pairs (including the freeze-true/freeze-false
  bookending and the kt->ft/s conversion), inside a single `batch()`
  context — using a fake/mock `TelnetPropertyClient` the same way
  existing `AutopilotController` tests in this project already stub
  the telnet layer (if such a pattern already exists; otherwise a
  minimal fake recording calls in order).
- The dialog: the new checkbox exists, defaults unchecked, and
  `dimensions()`'s returned dict includes `"teleport"` matching its
  checked state.
- `_on_pattern_fly_with_sut_requested`: with `teleport=True`, confirm
  `reposition_aircraft` is called with the pattern's own start state
  (not the aircraft's pre-teleport position); with `teleport=False`,
  confirm it is NOT called at all (today's behavior stays identical).
  Confirm `set_sut_pattern_start`/`clear_sut_pattern_start` are called
  at the right points regardless of the teleport flag.
- **Must be confirmed live, not just via these scripts**: the actual
  reposition itself (see Known Limitations above).
