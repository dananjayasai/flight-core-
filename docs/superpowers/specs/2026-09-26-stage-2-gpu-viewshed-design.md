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

## Mechanism (revised 2026-09-27, twice, after empirical API testing)

**CPU-side grid LOS, computed in JavaScript, reusing the already-proven
algorithm** — not a GPU shader technique. Two rounds of directly testing
Cesium 1.120's real capabilities (see the revision note above) shaped this:

- Round 1 found `viewer.scene.globe.getHeight(cartographic)` is
  synchronous and public, but in practice its correctness depends on
  Cesium's internal render loop having actually loaded/selected the right
  terrain tiles for the current camera view — in direct empirical testing
  it returned a nonsense height (-6964m at a point known to be ~212m)
  when tiles for that area weren't currently rendered, and never
  populated `globe.tilesLoaded` at all in an offscreen test context. It's
  tied to *what's currently being rendered*, not a reliable general-purpose
  terrain query.
- Round 2 found the fix: **`Cesium.sampleTerrainMostDetailed(terrainProvider, positions)`**
  (or its sibling `Cesium.sampleTerrain`) is a top-level, promise-based,
  public, documented Cesium API that fetches real height data directly
  from the terrain *provider*, independent of the render loop or camera
  view entirely. Confirmed empirically: sampling three points around the
  Delhi validation center returned 212.07-212.09m — correct, consistent,
  real SRTM-derived elevation, matching known Delhi elevation.

This changes the architecture for the better, not just the algorithm's
data source:

1. **A lat/lon grid over the area around currently-placed emitters** (a
   bounding box around all emitter positions plus a fixed padding margin —
   not the whole camera view, so the computational cost doesn't balloon
   just because the user zoomed out to see all of India; not a fixed
   region either, so it follows emitters as they're added/moved). Grid
   resolution is an implementation-tuned constant (start around 60×60–
   80×80 cells).
2. **Batch-fetch the grid's terrain heights once via `sampleTerrainMostDetailed`**,
   whenever the grid is first built or its bounding box shifts enough to
   matter (emitters added/moved past some threshold) — NOT on every frame,
   and NOT interleaved with the LOS math. Cache the results in a plain 2D
   JS array. This is the only place Cesium's terrain API is called at all.
3. **Per-frame cell-slice LOS update runs entirely against the cached
   array** — pure JavaScript arithmetic (the same straight-line-raymarch
   logic as `fgcore/los/engine.py`'s `check_access_straight_line`, ported
   to read from the cached height array instead of an `ElevationGrid`),
   with zero Cesium API calls in this hot path. Each frame, only a slice
   of the grid's cells (e.g. 1/10th, cycling through in order) gets
   recomputed against every current emitter — ground emitters don't need
   Python's Az-El-mask precomputation optimization here (a straight-line
   check for every pair is simpler and consistent, matching YAGNI, and
   the underlying data access is now array-fast either way). This is what
   makes "continuously live" achievable without a single frame paying the
   full (grid cells × emitters × raymarch steps) cost — the full grid
   still refreshes several times per second, just not literally every
   frame cell-by-cell. Because this hot path is now pure array lookups
   and arithmetic rather than Cesium API calls, its performance ceiling is
   far higher and far more predictable than the original `getHeight()`-
   per-step design.
4. **Color output**, per cell: 0 emitters see it = red or transparent
   (exact choice deferred to implementation — see Open Questions), 1+ = a
   green intensity that increases with coverage count, capped at a
   reasonable maximum shade so the gradient stays visually readable
   regardless of how many emitters overlap at one point.
5. **Rendering the grid as a ground overlay** is an implementation-level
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
this time caught first a mechanism that wouldn't have worked at all, then
a data-source choice that would have been unreliable, before any
implementation time was spent on either) — and reuses already-proven LOS
logic rather than inventing new rendering-pipeline code from scratch,
which is both lower-risk and less code than the original shadow-map
design.

**Performance note (no longer a major open risk):** because the hot,
per-frame path is now pure array/arithmetic work rather than a Cesium API
call per raymarch step, the (cells-per-frame-slice × emitters ×
raymarch-steps) budget is much less likely to be a real bottleneck than
originally worried. The genuinely async, potentially-slower operation
(the batch terrain fetch) happens rarely, not per-frame, so it's fine for
it to take a real moment when the grid actually needs to move. Exact grid/
slice-size tuning is still deferred to implementation (see Open
Questions), but this is now a minor tuning pass, not a load-bearing
feasibility question.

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
                -> grid rebuilt/repositioned when emitters move enough to matter (NEW, rare)
                    -> Cesium.sampleTerrainMostDetailed batch-fetches the grid's real heights once (NEW, async, rare)
                        -> heights cached in a plain array (NEW)
                            -> a slice of grid cells re-checked against every emitter via the cached-array LOS raymarch (NEW, every frame, pure JS)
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
testable without a real render loop, confirmed two ways during this spec's
own investigation: (1) the LOS raymarch itself, once heights are cached in
a plain array, is pure synchronous JavaScript with real inputs/outputs — no
Cesium dependency at all, testable against a hand-built fake height array
with a known visible/occluded answer, exactly mirroring how
`fgcore/los/engine.py`'s own tests already validate the identical
algorithm; (2) `Cesium.sampleTerrainMostDetailed` itself was confirmed,
empirically, to work correctly in this project's offscreen test harness
(returned real, correct Delhi-area elevations in direct testing) — so even
the real terrain-fetching step can be exercised against the actual
terrain data this project already ships, not just a mock. This is a real,
automatable verification path — a meaningful improvement over the
original shadow-map design's "no automated way to verify" limitation.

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
- Exact grid resolution and cells-per-frame slice size — ordinary tuning
  constants to pick during implementation and adjust after real on-screen
  testing, not a load-bearing feasibility question anymore now that the
  hot path is pure array/arithmetic work (see Mechanism's performance
  note).
- Terrain-only occlusion is the spec-mandated requirement. 3D models
  (Stage 1c) do NOT participate as occluders under this mechanism (a
  height-field raymarch has no way to know about arbitrary glTF model
  geometry sitting above the terrain) — this is a real, accepted
  limitation of the revised approach, not an oversight. Worth noting
  explicitly in the implementation's own code comments so a future reader
  doesn't assume model occlusion was silently forgotten.
