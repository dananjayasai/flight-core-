# Stage 2: GPU Shader-Based Live Visibility Surface

Companion to `architecture.md`'s staged build plan. Stage 1a (panel/terrain),
1b (live entities), 1c (real glTF models + custom import), and 1d
(line-of-sight, extended to emitter-vs-emitter) are already built and live.
This spec covers **Stage 2**: a real-time, GPU-rendered terrain overlay
showing combined visibility coverage from every placed emitter at once,
going beyond Stage 1d's per-pair LOS lines (which stay as-is and remain
useful for "does A specifically see B").

## Goal

A toggleable ground-draped color overlay in the 3D view answering "which
parts of the terrain can ANY currently-placed emitter see right now" —
updated live, every rendered frame, as emitters and the SUT move. This is
the piece `architecture.md` originally flagged as the thing that "actually
exceeds STK's own report-based output by being a live, continuously-updating
visual surface instead of a static computed table."

## Scope decisions (from brainstorming)

- **Combined, multi-emitter coverage**, not a single selected observer's
  viewshed. Every placed emitter (static/marine/ship/airborne) contributes.
- **All emitter kinds included, including airborne** — airborne emitters'
  contribution is recomputed every frame along with everyone else's, since
  they move continuously.
- **True per-frame refresh**, not throttled like Stage 1d's once-a-second
  line-based check.
- **No artificial emitter-count cap.** The target development machine (i9
  14th-gen, RTX 4090, 32GB RAM) has substantial headroom for this; the
  mechanism itself is not hardware-specific and will simply run slower (not
  break) on lesser hardware. Performance is allowed to degrade naturally
  with emitter count rather than being artificially limited.
- **Stage 1d's per-pair LOS lines are untouched** — this is an additive
  overlay, not a replacement.

## Mechanism

The standard, actually-implementable technique for multi-observer viewshed
in CesiumJS is **shadow mapping from each observer's viewpoint**, not
per-pixel raymarching against a general height field (CesiumJS doesn't
expose a simple continuously-sampleable terrain height texture for
arbitrary points — this is the same reason real-time shadows in any 3D
engine are computed via a shadow map from the light's viewpoint, not by
raymarching the whole scene per shaded pixel).

Per frame:

1. **Per-emitter depth pass.** For every entity in `scene.js`'s existing
   `entities` Map except `"sut"`, render a depth-only pass of the terrain
   (and any 3D models, though terrain occlusion is what matters here) from
   that emitter's current world position, producing a small depth texture
   (its "shadow map"). Airborne emitters' passes use their current
   (moving) position every frame; ground emitters' passes technically
   could be cached between position updates, but per the scope decision
   above, no caching optimization is required for this stage — simplicity
   over micro-optimization, matching this project's YAGNI discipline.
2. **One combining pass.** A single `Cesium.PostProcessStage` fragment
   shader runs over the main view: for each screen pixel, reconstruct its
   real-world position from the main camera's own depth buffer (Cesium's
   standard technique — inverse-project screen space + depth into world
   space, the same math Cesium's own official post-processing examples
   use), then, for each emitter's shadow map, transform that world
   position into the emitter's clip space and compare its depth against
   the shadow map's stored depth at that location (standard shadow-mapping
   comparison, with a small bias to avoid self-shadowing artifacts). A
   pixel visible to more emitters accumulates a higher "coverage count".
3. **Color output.** The combining shader maps coverage count to a color:
   0 emitters = red or transparent (exact choice deferred to implementation
   — see Open Questions), 1+ = a green intensity that increases with
   coverage count, capped at a reasonable maximum shade so the gradient
   stays visually readable regardless of how many emitters overlap at one
   point.

This mirrors Stage 1c's own established pattern of reusing Cesium's actual
documented APIs and verifying assumptions empirically (the same
offscreen-browser-based method that caught and fixed the heading-offset bug
in Stage 1c) rather than inventing custom GPU techniques from scratch.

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
                -> per-emitter shadow-map passes (NEW)
                    -> one combining PostProcessStage (NEW)
                        -> ground-draped coverage overlay rendered (NEW)
```

## Module layout

```
fgcore/scene3d/web/
  viewshed.js      # NEW - shadow-map generation per emitter, the combining
                   #       PostProcessStage/shader, and the on/off toggle wiring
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
is a real, continuous GPU cost you'd turn on deliberately, the same
reasoning Stage 1c used for making the Models dialog opt-in rather than
automatic). When toggled off, `viewshed.js` stops rendering the
`PostProcessStage` and per-emitter shadow passes entirely (not just hides
the visual output) so there's zero GPU cost when the feature isn't in use.

## Testing approach

Same real constraint as Stage 1c's `scene.js` work, stated plainly rather
than glossed over: this project's offscreen `QWebEngineView` test harness
cannot render actual frames (confirmed multiple times this project's
history — `requestAnimationFrame` never fires there), so there is **no
automated way to verify the visual output of this feature**. Verification
is:

- Careful manual code review against Cesium's documented
  `PostProcessStage`/depth-reconstruction APIs.
- Where possible, the same technique Stage 1c used to verify the heading-
  offset math: loading the real Cesium 1.120 library in an offscreen
  browser page (via `QtWebEngine`/Chromium, no `requestAnimationFrame`
  needed for pure API/math checks) to confirm shader-uniform wiring and
  matrix math are constructed correctly, even though the actual rendered
  pixels can't be inspected that way.
- A manual verification checklist added to `progress/HOW_TO_USE.md`'s 3D
  Map section, to be confirmed by the user on real hardware: toggle
  Coverage on, place several emitters (including at least one airborne),
  confirm the terrain visibly colors green near line-of-sight-clear areas
  and red/uncolored behind terrain occlusion, confirm the overlay updates
  live as an airborne emitter moves, and confirm toggling off removes the
  overlay and its GPU cost (observable via a frame-rate/GPU-usage check if
  the user wants to confirm the "zero cost when off" claim empirically).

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
- Whether 3D models (Stage 1c) participate as *occluders* in each emitter's
  shadow-map pass (a model between two points blocking the view) or only
  the raw terrain does. Terrain occlusion is the primary, spec-mandated
  requirement; model occlusion is a nice-to-have the implementer can add
  if it falls out naturally from rendering the existing scene into the
  shadow-map pass, but isn't required for this stage to be considered
  complete.
