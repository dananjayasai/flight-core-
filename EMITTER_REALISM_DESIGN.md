# Emitter Realism — Design

Companion to `architecture.md`'s "Emitter realism fork — decided" section.
Covers the concrete mechanism for making airborne emitters real FlightGear
AI aircraft instead of the current bespoke Nasal puppet, while keeping
FlightCore's own pattern/route system (circle, racetrack, figure-8,
custom waypoint routes, live-edit dialogs, turn-radius physics) as the
single source of truth for where an emitter actually is — none of that
existing, already-tested logic changes.

## Why this needs its own document

`architecture.md` covers the 3D map. This is a separate, independent
piece of work: it changes how an emitter is *represented and driven
inside FlightGear itself* (today: a plain model puppeted by
`flightcore_emitters.nas`), not how it's rendered in the new 3D view.
Per this project's design process, a change to a core subsystem this
size gets its own spec and approval before implementation - this is
that spec.

## The key research finding that shapes this design

FlightGear's AI-object framework (the same one behind `FGAIAircraft`,
and behind AI-controlled weapons like the AIM-9 example in FlightGear's
own "Scripted AI Objects" documentation) supports **two genuinely
different modes**:

1. **Autonomous flight**: the AI object flies itself via a flight plan
   (named waypoints/airports) and FlightGear's own performance-class
   model (realistic but airline-traffic-shaped: climb/cruise/descend
   between waypoints).
2. **Direct control**: external code sets the object's position/
   orientation every frame (the documented `set_pos()`-style interface),
   with FlightGear's own AI-object machinery only responsible for
   hosting the model, its animations, and its presence in the AI system
   - not for deciding where it goes.

FlightCore's entire value in this area - circle/racetrack/figure-8/
custom-route pattern generation, coordinated-turn bank physics, live
mid-flight edits via the Emitters tab's dialog - lives in mode 2's
"external code," which is **already exactly what FlightCore does today**
via its own Python kinematics + `AutopilotController` + the Nasal easing
script. Switching to FlightGear's own flight-plan/waypoint autopilot
(mode 1) would mean giving that up entirely in exchange for realism -
not an acceptable trade, since the custom patterns are core to how this
app simulates a threat picture.

**The design below therefore keeps FlightCore as the position/
orientation authority (mode 2) and only changes what kind of object
receives those writes** - a real `FGAIAircraft`-family object instead of
today's plain model - to gain:

- A real aircraft type/model registered in FlightGear's own AI-traffic
  system, instead of a bespoke multiplayer-style puppet.
- Whatever richer telemetry properties a real AI aircraft object
  naturally exposes under `/ai/models/aircraft[n]/...` (velocities,
  radar-relevant fields) that FlightCore's own logger can additionally
  record, moving toward the "identical telemetry to SUT" goal wherever
  the object genuinely provides it for free - clearly distinguished in
  the data model below from fields FlightCore still fabricates itself.

## What does NOT change

- `fgcore/mapping/emitters.py` - all pattern/turn-radius/bank/pitch
  kinematics stay exactly as they are today.
- The Emitters tab, its live-edit dialog, Active Routes, Cross-Reference
  table - all unchanged; they already just read/write
  `_airborne_emitter_state`.
- The 2D map and the new 3D view - both already consume
  `_airborne_emitter_state`/`MarkerStore`, not the FlightGear-side
  representation directly, per the one-way dependency boundary in
  `architecture.md`.

## What changes

- `flightcore_emitters.nas` is replaced by a new Nasal module that, on
  first registration of a slot, creates a real AI-aircraft object (via
  FlightGear's documented AI-object creation interface) instead of
  relying on a pre-declared static model in `flightcore_emitter_view.xml`
  - then, every tick, applies FlightCore's already-computed lat/lon/alt/
    heading/bank/pitch directly to that object (the same "external code
    sets position every frame" mode already described), keeping the
    existing 0.03s cosmetic easing window for visual smoothness between
    FlightCore's own 20Hz updates.
- `AutopilotController.set_airborne_emitter_position` - property paths
  it writes to change (new AI-object property tree shape instead of the
  current `/ai/models/flightcore-emitter[n]/...` puppet paths); its own
  change-detection/memoization behavior (and this session's new lock
  around it) does not need to change.
- `ModelAssignment` (from `architecture.md`) extends naturally to this
  path too: assigning a custom glTF/Blender model per kind applies
  equally whether the object is the old puppet or the new AI-aircraft
  host.
- New, additive telemetry fields where the AI-aircraft object provides
  them for free - added to `emitter_samples` the same way
  `vertical_speed_fps` was added this project, not a schema rewrite.

## What does NOT change (yet) - explicitly deferred

- Realistic engine/systems telemetry (throttle %, RPM, fuel flow) that
  the AI-aircraft object does *not* expose on its own: still fabricated
  by FlightCore as plausible functions of speed/climb-rate, exactly like
  today, just now labeled clearly in code/docs as "derived, not
  measured" wherever a real value isn't available - never silently
  presented as equivalent to SUT's own real JSBSim-derived values.
- Per-individual-emitter aircraft type selection (which real aircraft
  model backs a given emitter) - Stage 1 assigns one type per marker
  kind, same granularity as the 3D view's own `ModelAssignment`.

## Open questions before implementation starts

1. Exact FG-Command/Nasal call to create an AI-aircraft object at
   runtime with a chosen aircraft type, confirmed against a real running
   FlightGear session (not assumed from documentation, which the
   research for this doc found to be explicitly marked out-of-date in
   places) - first implementation step is a live diagnostic probe, not
   code.
2. Whether an AI-aircraft object under direct position control still
   needs (or can disable) its own internal performance-class stepping,
   so it doesn't fight FlightCore's own writes every frame.
3. Which telemetry properties such an object actually populates when
   driven this way (vs. only when flying its own flight plan) - only
   answerable by inspecting a real instance's property tree live.

These get resolved via the same read-only telnet diagnosis technique
already established and approved for this project, against the user's
own running FlightGear session, before any Nasal/Python code changes.

## Testing approach

Same discipline as everything else in this codebase: no "should work."
The open questions above are answered by live diagnosis first. Once the
real property-tree shape is confirmed, `AutopilotController`'s changed
paths get the same closed-loop-simulation unit tests every other change
in this file already has, and the Nasal side gets the same "verify the
math independently, mark EXPERIMENTAL until a live render confirms it"
treatment already used for every other Nasal change this session.
