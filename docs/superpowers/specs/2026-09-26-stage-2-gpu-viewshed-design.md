# Stage 2: Live Combined Visibility Surface

> **Revision note (2026-09-27):** this spec's original title/mechanism
> ("GPU shader-based... shadow mapping") was written before empirical
> testing. Direct probing of Cesium 1.120's real API (loading the actual
> library in an offscreen browser page, the same verification method
> Stage 1c used for its heading-offset fix) found that `Cesium.ShadowMap`
> has no public way to extract its depth texture for use in a custom
> combining shader — it's designed as Cesium's own single internal
> shadow-casting slot, not a general multi-observer utility. Achieving the
> original per-emitter-shadow-map design would require either undocumented
> private internals (version-fragile) or a much larger hand-built
> multi-pass renderer. The same probing found a safer, fully public-API
> path instead — see **Mechanism** below, revised accordingly. The Goal
> and most Scope Decisions are unchanged; only the technical mechanism and
> the "true per-frame" framing changed.

Companion to `architecture.md`'s staged build plan. Stage 1a (panel/terrain),
1b (live entities), 1c (real glTF models + custom import), and 1d
(line-of-sight, extended to emitter-vs-emitter) are already built and live.
This spec covers **Stage 2**: a real-time terrain overlay showing combined
visibility coverage from every placed emitter at once, going beyond Stage
1d's per-pair LOS lines (which stay as-is and remain useful for "does A
specifically see B").

## Goal

A toggleable ground-draped color overlay in the 3D view answering "which
parts of the terrain can ANY currently-placed emitter see right now" —
updated continuously and live as emitters and the SUT move (the full
coverage area refreshing several times per second, not frame-locked — see
Mechanism). This is the piece `architecture.md` originally flagged as the
thing that "actually exceeds STK's own report-based output by being a
live, continuously-updating visual surface instead of a static computed
table."

## Scope decisions (from brainstorming)

- **Combined, multi-emitter coverage**, not a single selected observer's
  viewshed. Every placed emitter (static/marine/ship/airborne) contributes.
- **All emitter kinds included, including airborne** — airborne emitters'
  contribution uses their current (moving) position whenever a cell
  touching them is recomputed.
- **Continuously live refresh**, not throttled to once-a-second like Stage
  1d's line-based check — revised from the original "true per-frame"
  framing (see Mechanism: the whole grid cycles through in a few frames'
  time rather than being fully recomputed every single frame, which is
  what actually keeps this from stalling anything while still reading as
  live and continuous).
- **No artificial emitter-count cap.** Performance is allowed to degrade
  naturally with emitter count (and grid resolution) rather than being
  artificially limited, matching the user's explicit preference.
- **Stage 1d's per-pair LOS lines are untouched** — this is an additive
  overlay, not a replacement.

## Mechanism (revised 2026-09-27 after empirical API testing)

**CPU-side grid LOS, computed in JavaScript, reusing the already-proven
algorithm** — not a GPU shader technique. This was chosen after directly
testing Cesium 1.120's real capabilities (see the revision note above):
`viewer.scene.globe.getHeight(cartographic)` is confirmed (via the same
offscreen-browser probing method) to be a genuine, **synchronous**, public,
documented Cesium API that returns real terrain height at any lon/lat from
already-loaded tiles — no async round trip, no private internals, no GPU
shader work at all. This makes a straight-line LOS raymarch (exactly
`fgcore/los/engine.py`'s `check_access_straight_line` algorithm, ported to
JavaScript) directly usable client-side.

1. **A lat/lon grid over the area around currently-placed emitters** (a
   bounding box around all emitter positions plus a fixed padding margin —
   not the whole camera view, so the computational cost doesn't balloon
   just because the user zoomed out to see all of India; not a fixed
   region either, so it follows emitters as they're added/moved). Grid
   resolution is an implementation-tuned constant (start around 60×60–
   80×80 cells; see Testing/Performance below for how this gets tuned for
   real).
2. **Spread the recomputation across frames, not all at once.** Each
   frame, only a slice of the grid's cells (e.g. 1/10th, cycling through
   in order) gets recomputed against every current emitter — using the
   same straight-line-raymarch-via-`getHeight()` check for every emitter
   kind uniformly (ground emitters don't need Python's Az-El-mask
   precomputation optimization here, since `getHeight()` calls ARE the
   terrain sampling primitive either way — a straight-line check for every
   pair is simpler and consistent, matching YAGNI). This is what makes
   "continuously live" achievable without a single frame ever paying the
   full (grid cells × emitters × raymarch steps) cost — the full grid
   still refreshes several times per second, just not literally every
   frame cell-by-cell.
3. **Color output**, per cell: 0 emitters see it = red or transparent
   (exact choice deferred to implementation — see Open Questions), 1+ = a
   green intensity that increases with coverage count, capped at a
   reasonable maximum shade so the gradient stays visually readable
   regardless of how many emitters overlap at one point.
4. **Rendering the grid as a ground overlay** is an implementation-level
   choice between individual `Cesium.Entity` rectangles (simpler code,
   likely worse performance at higher cell counts — Cesium's entity system
   has real per-entity overhead) and a single canvas-generated texture
   applied via an imagery layer (more code, scales far better to thousands
   of cells). Recommended default: the canvas/texture approach, redrawn
   whenever a meaningful fraction of cells have changed since the last
   redraw — but this is implementation-tunable, not a hard requirement.

This mirrors Stage 1c's own established pattern of verifying assumptions
empirically before committing to a technique (the same offscreen-browser-
based method that caught and fixed the heading-offset bug in Stage 1c, and
this time caught a mechanism that wouldn't have worked at all before any
implementation time was spent on it) — and reuses already-proven LOS logic
rather than inventing new rendering-pipeline code from scratch, which is
both lower-risk and less code than the original shadow-map design.

**Real, load-bearing performance constraint to verify during
implementation:** the per-call cost of `globe.getHeight()` is not yet
measured. The (cells-per-frame-slice × emitters × raymarch-steps) budget
must be tuned against that real, measured cost — this is exactly the kind
of "verify, don't assume" measurement this project's own discipline
requires before calling the feature done, and is called out explicitly as
Task 1 of the implementation plan rather than left implicit.

## Data flow

No new Python↔JS channel is required. Every emitter's live position
already flows into `scene.js`'s `entities` Map via the existing
`entity_updated`/`emitter_style_updated` `Scene3DBridge` signals (Stage
1b/1c). `viewshed.js` reads directly from the same `entities` Map
`scene.js` already maintains — it does not duplicate position tracking or
add a second source of truth.

```
FlightGear -> existing telemetry/emitter-tick code (unchanged)
    -> MainWindow -> Scene3DBridge.entity_updated / emitter_style_updated (unchanged, Stage 1b/1c)
        -> scene.js's `entities` Map (unchanged, Stage 1b/1c)
            -> viewshed.js reads entities Map every frame (NEW)
                -> grid rebuilt/repositioned when emitters move enough to matter (NEW)
                    -> a slice of grid cells re-checked against every emitter via globe.getHeight() raymarch (NEW, every frame)
                        -> ground-draped coverage overlay redrawn (NEW)
```

## Module layout

```
fgcore/scene3d/web/
  viewshed.js      # NEW - the lat/lon grid, the ported straight-line LOS
                   #       raymarch (mirrors fgcore/los/engine.py's
                   #       check_access_straight_line), the per-frame
                   #       cell-slice update loop, the ground overlay
                   #       rendering, and the on/off toggle wiring
  index.html       # gains a "Coverage" toggle button (#viewshedControls div,
                   #       same visual treatment as #zoomControls/#axisControls)
  scene.js         # unchanged except: viewshed.js is loaded as an additional
                   #       <script> tag after it in index.html, and reads
                   #       scene.js's module-level `entities`/`viewer` (both
                   #       already effectively global within this page's single
                   #       script-tag execution context - no export/import
                   #       machinery needed, matching how axis-triad/LOS code
                   #       already reads `viewer`/`entities` today)
```

No new Python files. No changes to `Scene3DBridge`, `MainWindow`, or any
other Python module — this stage is entirely client-side, reusing data
already pushed by earlier stages.

## UI

A new `#viewshedControls` div in `index.html`, positioned distinctly from
the existing zoom/axis controls (exact placement is an implementation
detail, not a design decision worth locking down here), holding one toggle
button ("Coverage" / already-on state indicated by a pressed/highlighted
style, matching the existing button visual language). Off by default (this
is a real, continuous CPU cost you'd turn on deliberately, the same
reasoning Stage 1c used for making the Models dialog opt-in rather than
automatic). When toggled off, `viewshed.js` stops the per-frame grid-cell
update loop entirely (not just hides the visual output) so there's zero
ongoing cost when the feature isn't in use.

## Testing approach

Unlike the original GPU-shader design, this revised mechanism is genuinely
testable without a real render loop: `globe.getHeight()`, the grid-building
math, and the ported straight-line LOS raymarch are all plain,
synchronously-callable JavaScript functions with real inputs/outputs — no
`requestAnimationFrame` dependency. The same offscreen-`QWebEngineView`
harness this project already uses elsewhere (Stage 1c's Task 8 probing,
and this spec's own revision above) CAN exercise this logic directly:
construct the real Cesium viewer + load the real terrain tiles, call the
ported LOS function against known emitter/point pairs with hand-computed
expected visible/occluded answers (mirroring exactly how
`fgcore/los/engine.py`'s own Python tests already validate the same
algorithm), and assert on the results. This is a real, automatable
verification path — a meaningful improvement over the original design's
"no automated way to verify" limitation.

Still not automatable: the actual visual appearance of the rendered
overlay (does it draw in the right place, does the color gradient read
clearly) and true frame-rate/performance behavior under load — both need
a manual checklist added to `progress/HOW_TO_USE.md`'s 3D Map section:
toggle Coverage on, place several emitters (including at least one
airborne), confirm the terrain visibly colors green near line-of-sight-
clear areas and red/uncolored behind terrain occlusion, confirm the
overlay keeps updating as an airborne emitter moves, confirm toggling off
removes the overlay, and check real frame rate with Coverage on at a
realistic emitter count on the user's own hardware — this last check is
what actually validates or invalidates the grid-resolution/cells-per-frame
constants chosen during implementation (see Mechanism's performance note).

## Explicitly out of scope for this spec

- Any change to Stage 1d's existing per-pair LOS lines — they remain the
  tool for "does this specific pair see each other."
- An emitter-count cap or performance-degradation safeguard — explicitly
  declined per the scope decision above.
- Persisting the Coverage toggle's on/off state across app restarts (starts
  off every launch, matching how most other 3D-view UI state already
  resets on restart).
- Any Python-side configuration or control surface for this feature — it's
  a pure client-side toggle.

## Open questions (deferred to implementation)

- Exact color/alpha mapping for the 0-coverage case (fully transparent vs.
  a visible red tint) — an implementation-level visual choice, not
  something worth blocking spec approval on.
- Exact grid resolution and cells-per-frame slice size — these are tuning
  constants that depend on `globe.getHeight()`'s real measured per-call
  cost (unknown until implementation measures it), not design decisions to
  lock in ahead of time.
- Terrain-only occlusion is the spec-mandated requirement. 3D models
  (Stage 1c) do NOT participate as occluders under this mechanism (a
  height-field raymarch has no way to know about arbitrary glTF model
  geometry sitting above the terrain) — this is a real, accepted
  limitation of the revised approach, not an oversight. Worth noting
  explicitly in the implementation's own code comments so a future reader
  doesn't assume model occlusion was silently forgotten.
