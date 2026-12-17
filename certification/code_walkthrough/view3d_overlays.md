# Code Walkthrough: overlays (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 153 (`viewer3d/src/overlays.h`) + 487 (`overlays.cpp`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

Everything drawn on top of the terrain and the objects, in five groups under the `MapNode` (`fc3d-beams`, `fc3d-access`, `fc3d-rings`, `fc3d-trails`, `fc3d-routes`):

- **beams**: each radar or sensor volume from `state.beams`, a translucent cone or az/el sector from its owner's position, turned to the beam's azimuth and elevation. FlightCore computes them every tick; the viewer only draws.
- **access**: a line from each emitter to its target, green when detected, red when not, labelled `Pd 0.87`.
- **rings**: `ring` draws a circle of `range_m` draped on the terrain around a ground object, or a level circle at an aircraft's altitude; `dome` draws a translucent hemisphere of `range_m` with an outline at its base.
- **trails**: the last `trail_seconds` of each moving object's drawn path.
- **routes**: the SUT's and aircraft's routes as 3D lines with a dot at each waypoint.

Rings, domes and routes are rebuilt only when the scene changes them. Beams are replaced on every state. See [view3d_overview.md](view3d_overview.md).

## 2. Walkthrough

### 2.1 Constants and `stackedAlpha` (`overlays.h`)

`kBeamAlphaMax = 0.28` (a beam's fill opacity when only a few are drawn), `kFaintBeamAlphaMax = 0.12` (a scan's whole coverage, drawn lighter), `kDomeAlphaMax = 0.05`, `kDomeOutlineAlpha = 0.6`, `kStackBudget = 0.35`, `kTrailStepM = 20` m and `kTrailStepS = 1` s.

**`stackedAlpha(maxAlpha, count)`** = `min(maxAlpha, 0.35 / count)` (and `maxAlpha` for a count of 0). N stacked layers of opacity `a` blend to about `1 - (1 - a)^N`; for `a <= 0.35 / N` that stays at or below about 30%, so terrain, models and lines always show through. Both domes and beams use it, one layer per shape because each is drawn as a single shell. Before this, at 64 emitters, two-sided blending at alpha 0.12 to 0.28 turned the whole view into a uniform wash (confirmed by hiding beams, then domes, in Task 5); the measured median frame time with 64 emitters and every layer on went from 15.5 ms before the far-shell fix to about 12.9 ms after.

### 2.2 Helpers (`overlays.cpp`, anonymous namespace)

- **`roundTo(value, step)`**: nearest multiple of `step`.
- **`makeTranslucent(stateset)`**: blend on, back-face culling off, depth test `LEQUAL` with depth writes off, transparent bin, fixed-function lighting off (`GLUtils::setLighting`).
- **`makeLines(mode, perVertex, colour)`**: an empty dynamic line `Geometry` using vertex buffers, with one overall colour or a colour per vertex, and an empty `DrawArrays` that the caller fills.
- **`lineState(stateset)`**: 2 px wide lines, lighting off.
- **`worldOf(srs, lat, lon, alt)`**: the world position of a geographic point at an absolute altitude.
- **`accessLabelStyle()`**: 12 px white text with a black halo, centred, decluttering off.

### 2.3 `meshGeode(mesh, colour, farShellOnly)`

Copies a `Mesh` into a `Vec3Array`, a `DrawElementsUInt` and an overall colour (alpha in `colour.a()`), calls `makeTranslucent`, and runs the shader generator. With **`farShellOnly`** it also sets `CullFace::FRONT`: the shell that faces the camera is culled and the far one drawn, so a closed dome blends one layer per pixel, seen from outside or from inside, rather than two. Culling back faces instead would make a dome vanish when the camera is inside it, which happens often with 40 km domes. This depends on the meshes being wound outward (see [view3d_geometry_smoothing.md](view3d_geometry_smoothing.md)). The function's header comment still says "both faces" before it describes the far-shell case; the default (`false`) is two-sided.

### 2.4 `Overlays` set-up

**`Overlays(mapNode, objects)`.** Stores the map node, geographic SRS and the (const) `ObjectSet`. Makes the five named groups and adds them under the `MapNode`. For access, it builds one `MatrixTransform` anchor, one `GL_LINES` geometry with a colour per vertex, in a `Geode` with `lineState`, added to `fc3d-access`. The vertices are stored relative to a world-space anchor (the anchor's matrix carries the large coordinates), which keeps the single-precision vertex values small. The same pattern is used for trails and routes.

### 2.5 `Overlays::meshFor(beam, rotation)`

Returns the cached node for a beam's shape and size and sets `rotation`, the matrix that turns it from "pointing north, level" to the beam's direction. Alpha is `stackedAlpha(faint ? 0.12 : 0.28, beamCount_)`. Range is rounded to 100 m (minimum 100 m).

- **sector**: half azimuth rounded to 0.1 degree and clamped to 0.5..180; half elevation clamped 0.5..90; `el_min = max(-90, el - halfEl)`, `el_max = min(90, el + halfEl)`. Cache key `"S halfAz elMin elMax range r g b alpha"`. `rotation = toOsg(rotZ(-az))` (elevation is built into the mesh; only azimuth rotates). Steps: azimuth `ceil(2 halfAz / 5)` clamped 4..72, elevation `ceil((elMax - elMin) / 5)` clamped 2..36; `sectorMesh`.
- **cone**: both half angles rounded to 0.1 degree and clamped to 0.2..89.9 (a cone at or past 90 degrees is not a cone; FlightCore never sends one). Key `"C halfAz halfEl range r g b alpha"`. `rotation = toOsg(rotZ(-az) * rotX(el))`: raise to the elevation first, then turn to the azimuth. `coneMesh(..., 24)`.

On a cache miss it builds the mesh and stores `meshGeode(mesh, colour, true)`. The cache is emptied when it reaches 512 entries (a marked simplification; an LRU would keep hot shapes). Because alpha is part of the key, a change in the number of beams creates new meshes.

### 2.6 `Overlays::applyScene(scene)`

Sets each group's node mask from `scene.layers` (rings are on unless `"off"`), `trailSeconds_ = max(1, trail_seconds)`, calls `rebuildRings` and `rebuildRoutes`, then removes the trails of any id no longer a moving object in the scene.

### 2.7 `Overlays::applyState(state)`

Removes every beam child and clears `beams_`. `beamCount_` is the number of beams with `range_m > 0`, and `beamAlpha_` is `stackedAlpha(0.28, count)` (0 with none). For each beam with a positive range it creates a `MatrixTransform`, adds `meshFor`'s cached node under it, hides it (node mask 0, until `update` finds its owner placed) and stores it as a `BeamDraw` (owner id, rotation, transform). It then copies `state.access`.

### 2.8 `Overlays::rebuildRings(scene)`

Builds a key from the rings mode and, for each object with a positive range: id, kind, lat, lon, range, mast height. An equal key returns at once (rings are not rebuilt for an unchanged scene). Otherwise it clears the ring group and the `draped_` and `following_` lists, and `domeAlpha_ = 0`. If rings are `off` it stops. For `dome` it counts the domes and sets `domeAlpha_ = stackedAlpha(0.05, domes)`. For each object with a range, three cases:

- **dome** (any kind, ground or moving): a `Follower` (owner id plus a `MatrixTransform`) holding `meshGeode(sectorMesh(180, 0, 90, range, 36, 9), colour with alpha = domeAlpha_, farShellOnly = true)` and an outline, a 72-point `GL_LINE_LOOP` circle at the base at alpha 0.6, so the extent stays readable at the very low fill alpha. Hidden until its owner is placed.
- **ring on a moving object**: a 72-point level `GL_LINE_LOOP` of radius `range_m` in the aircraft's ENU frame, a `Follower`.
- **ring on a ground object**: an `osgEarth::CircleNode` at lat/lon (relative altitude 0), radius `range_m`, 72 segments, a 2 px stroke in the kind's colour, `CLAMP_TO_TERRAIN` with `TECHNIQUE_DRAPE`, so osgEarth drapes it over every hill. Ground objects with no lat/lon are skipped.

### 2.9 `Overlays::rebuildRoutes(scene)`

Key: for each route the owner id and each point's lat, lon, alt. An equal key returns. Otherwise it clears the routes group and builds, per route with points, a line strip in the owner's kind colour (white if the owner is unknown), with vertices stored relative to the first point's world position, the same strip as 6 px `GL_POINTS` dots, in a `Geode` under a `MatrixTransform` translated to that anchor.

### 2.10 `Overlays::updateAccess()`

Clears the line vertex and colour arrays. For each access entry whose emitter and target both have a placed frame (`ObjectSet::frame`), it adds a line between the two `place` origins (relative to an anchor set from the first line's start) in green (0.2, 0.9, 0.3) when detected and red (0.95, 0.25, 0.2) otherwise. If a Pd is present it uses a pooled `LabelNode` (created on demand, dynamic) at the line's midpoint with text `Pd %.2f`, setting the text only when it changed. Unused pooled labels are hidden. Then it sets the draw count and dirties the arrays and the bound.

### 2.11 `Overlays::trailFor(id, colour)` and `updateTrails(draw_t)`

`trailFor` returns the id's `Trail`, creating it on first use: an anchor transform, a dynamic line-strip geometry in the kind's colour at alpha 0.9, blend on, in the trails group. `updateTrails` visits every placed moving object. The first point sets the trail's anchor (a world position). Later points are appended only when the object moved at least 20 m or at least 1 s passed since the last point. Points older than `trail_seconds` are not drawn: it advances the first drawn index (`DrawArrays::setFirst`) and drops their times rather than rebuilding the array. When more than 500 skipped points have piled up it erases them and resets the index. Each append updates the count and dirties the array and bound.

### 2.12 `Overlays::update(draw_t)`

Per frame, after `ObjectSet::update`. For each beam: if its owner has a placed frame, `transform = rotation * frame` (rotate in the owner's ENU, then to world) and show it, else hide it. The same for each follower with just `frame`. Then `updateAccess()` and `updateTrails(draw_t)`.

### 2.13 Counters

`beamCount()`, `accessCount()`, `ringCount()` (draped plus following), `routeCount()` (children of the routes group), `domeAlpha()`, `beamAlpha()` are inline and used by the self-test. **`routeVertexCount()`** adds the vertex counts of every geometry in the routes group. **`trailPoints(id)`** is the number of drawn trail points (0 if none).

(Final review fix M5: the `meshGeode` comment in `overlays.h` now says the default draws both faces and the domes and beams use `farShellOnly`.)

## 3. Known limitations

- `applyState` removes and recreates every beam `MatrixTransform` on each state (up to 66 per 100 ms in the performance scene). It is cheap enough today; reuse keyed by owner and attachment would cut allocations.
- At 64 emitters each beam's alpha is about 0.005, so beams read only in aggregate. Typical scenes of 2 to 10 emitters give 0.035 to 0.175. A beam-only budget or outlines would help big scenes.
- Dome and beam budgets are separate, so the worst combined opacity is about 0.7 (both at their 0.35 budget).
- The trail geometry turns `GL_BLEND` on but is not in the transparent bin, so its blending order against other transparent objects is not controlled.
- Access labels call `setPosition` every frame even when the midpoint did not change.
- A cone's far cap and side wall both draw when viewed along the axis (two layers over a small area).
- Beam alpha is in the cache key, so a change in the beam count creates new meshes, and the cache is emptied wholesale at 512 entries.
- `rebuildRoutes`'s key holds the owner id but not the owner's kind, so if an owner's kind changed with the same route the colour would not update until the points change.
- The stale "both faces" wording in `meshGeode`'s header comment (see 2.3).

## 4. Verification

- Self-test `overlays` (test scene): `beamCount() == 2`, `accessCount() == 2`, `ringCount() == 2` (the facility's draped ring and the aircraft's level ring), the SUT trail has at least 20 points after 5 s of flight, `routeCount() == 2` and `routeVertexCount() == 5` (the routes' 3 plus 2 points).
- Self-test `perf_overlays` (64 emitters plus 2 aircraft, rings as domes): `ringCount() == 66`, 2 routes with 5 vertices, and `0 < domeAlpha() <= 0.35 / 66`.
- Self-test `perf_trails`: the SUT and both aircraft have at least 20 trail points, 66 beams, 66 access entries, and `0 < beamAlpha() <= 0.35 / 66`.
- The Task 5 report's confirmation runs (beams hidden: clean terrain; domes hidden: wash still there; both hidden: clean) are how the wash was traced to the beams, then fixed.
- Visual correctness (colours, shells) was checked from the self-test's PNG output; there is no automatic image comparison.
