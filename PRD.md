# FlightCore 3D — Product Requirements Document

> **REMOVED (session 95):** the Cesium-based 3D battlespace view this
> document specifies was deleted from the app - it depended on live
> internet access (a CDN-loaded CesiumJS library plus live satellite
> imagery), which conflicted with this project's offline-first
> requirement. Kept as historical context for the design rationale; see
> `architecture.md`'s own removal notice for the full story.

## What this is

An addition to FlightCore (the existing PySide6 FlightGear companion app) that
adds a **3D battlespace visualization view**, alongside the existing 2D map,
capable of the kind of analysis STK (Systems Tool Kit) is known for:
line-of-sight between aircraft and emitters, terrain-aware visibility, and a
real, high-quality 3D scene — not a report table, a picture of the battlespace
that updates live as things move.

It reads the exact same live data FlightCore already tracks (SUT telemetry,
every placed emitter's position/heading/speed/bank/pitch). It does not
replace FlightGear's own 3D window, and it does not require FlightGear's
own rendering engine to change.

## Who it's for

The same user this whole app already serves: someone running live or
simulated flight sessions against FlightGear, placing airborne/ground/
marine/ship emitters to represent a threat picture, and needing to reason
about what can see what — now with an actual visual answer instead of only
numeric range/AOA readouts in a table.

## Why STK isn't good enough to just use directly

STK is a real, mature analytical tool, but its own 3D view is utilitarian —
line-of-sight comes back as an interval table or a static line, not a live
picture, and its rendering predates modern PBR/real-time lighting. The goal
here isn't to reimplement STK; it's to answer the same *analytical* question
(who can see what, accounting for terrain and curvature) with a
*better-looking, live-updating* answer than STK's own report-first approach
gives you.

## Core capabilities (in scope)

1. **A 3D globe view**, terrain-accurate for the India region initially
   (matching the existing 2D map's own regional scope), with real satellite
   imagery draped over it.
2. **Every SUT/emitter shown as a real 3D model** at its live position,
   heading, bank, and pitch — not a dot or an icon.
3. **Custom models**: default models are provided out of the box, but any
   model can be swapped for a custom Blender-exported (glTF) one — this
   applies per kind initially (all airborne emitters, all ground emitters,
   etc.), with per-individual-emitter model assignment as a near-term
   follow-up once the model-loading pipeline exists.
4. **Line-of-sight, Stage 1**: a straight-line indicator between any two
   selected points (an emitter, the SUT, or a picked ground point),
   colored by whether terrain occludes it — computed from real elevation
   data, accounting for Earth's curvature.
5. **Line-of-sight, Stage 2** (after Stage 1 ships and is solid): a
   real-time, terrain-draped visibility surface — not a single line, a
   live-updating colored overlay showing everywhere a given emitter (or the
   overlapping coverage of several) can currently see, updating as things
   move. This is the actual "better than STK" capability - STK doesn't do
   this live, in the open-source ecosystem this exact technique (a GPU
   shader comparing terrain height to a sensor's line of sight per pixel)
   is documented, real, and used exactly for this kind of live coverage
   visualization.

## Explicitly out of scope for this phase

- A generic third-party plugin-loading system (this 3D view is being built
  as one clean, well-bounded module so it COULD become a plugin later
  without a rewrite, but the actual generic plugin loader isn't being built
  yet).
- Packaging/installer, auto-update ("full-scale application" distribution
  concerns) - noted as a real future need, not blocking this work.
- Global (non-India) terrain coverage - the pipeline generalizes to any
  region without a redesign, but isn't being pre-loaded for the whole
  world on day one (multi-GB+ download, no reason to pay that cost before
  the regional version is proven).

## Success criteria

- Stage 1: with FlightCore connected to a real FlightGear session, the 3D
  view shows the SUT and every placed emitter as real 3D models at their
  correct live positions, and a line-of-sight check between two points
  gives the same visible/occluded answer a human would get looking at the
  actual terrain profile between them.
- The 2D map, Emitters tab, telemetry, autopilot, and every existing
  feature keep working completely unchanged - this is additive, not a
  rewrite of anything that currently works.
- No regression in the existing regression suite (currently 80+ scripts,
  all green) - the 3D module gets its own tests to the same standard.

## Open questions / near-term follow-ups (tracked, not yet decided)

- **Emitter telemetry realism**: should an airborne emitter eventually carry
  the SAME full telemetry set SUT does (throttle, RPM, fuel, airspeed vs.
  groundspeed, on-ground state) - and if so, is that a richer *kinematic*
  model (FlightCore continues computing it, just more of it) or should
  emitters actually become real FlightGear AI aircraft with genuine flight
  dynamics (JSBSim/YASim) instead of property-driven puppets? These are two
  very different amounts of work and this PRD doesn't commit to either yet
  - see architecture.md's own "Open architectural fork" section.
- Per-individual-emitter (not just per-kind) custom model assignment.
- Whichever of packaging/plugin-system/global-terrain the user prioritizes
  next once Stage 1 ships.

This document is living - update it whenever the plan changes, the same way
`progress/PROGRESS_LOG.md` is already kept current for the rest of the app.
