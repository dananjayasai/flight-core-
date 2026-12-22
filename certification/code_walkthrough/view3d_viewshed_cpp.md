# Code Walkthrough: the terrain-draped viewshed (`viewer3d/src/viewshed.h`, `viewshed.cpp`, and its hooks in `app.cpp`) (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 80 (`viewshed.h`) + 232 (`viewshed.cpp`), counted with `wc -l`; the `app.h`/`app.cpp` additions (17 + 73 lines) are listed in `view3d_main_app.md`.
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E3 spec section 7.4. A shader on osgEarth's terrain surface that tints every ground fragment inside an emitter's display range by how many of the chosen emitters (up to 16) could see a target over it: **dark red for none, green for one, yellow for two, cyan for three or more**, blended into the terrain colour at 35%. The target is the SUT's altitude (mode `sut`), a fixed height above sea level (`msl`) or a fixed height above the ground under each fragment (`agl`). The shader reads the same horizon tables the fence and the beam cuts use.

## 2. Walkthrough

### 2.1 `ViewshedEmitter` (`viewshed.h`, line 36)

`table` (a pointer the App keeps alive until the next `setEmitters`), `agl`, `sutMode`, `height_m`, `range_m` (the display range: fragments beyond it are not covered). `Viewshed::kMaxEmitters = 16`.

### 2.2 `Viewshed::Viewshed(mapNode)` (`viewshed.cpp`, line 125)

Opens the map (the terrain engine only exists once it is open), reserves two texture image units from the engine's resources, loads the two shader functions into a `VirtualProgram` on the engine's surface state set, and adds the uniforms (count 0 = off; per-emitter arrays of 16). It then builds placeholder 1-layer textures so the samplers always have a texture of their type. **Ruling P3's spike** found the VirtualProgram plus `GL_R32F` texture-array hook works, so no fallback program was needed.

### 2.3 The vertex stage (line 22)

`fc3d_vs_vertex` (vertex_view) copies the view-space position to `fc3d_vs_view`.

### 2.4 The fragment stage (line 28), per emitter `i`, per fragment

1. `p = view - origin[i]`; `d = (p.east[i], p.north[i], p.up[i])` is the fragment in the antenna's East-North-Up frame (axes uniforms, recomputed every frame from the camera).
2. `r = length(d.xy)`. Skip when `r > maxrange[i]` or `r < 1` metre. Otherwise the fragment is "inside" at least one emitter.
3. Bearing `az = degrees(atan(d.x, d.y))` folded into 0..360.
4. Fragment height above MSL: `hfrag = hant + d.z + r^2 / (2 R)` (the curvature drop of the view-space plane undone with the real radius). Target height `ht = hfrag + target` in `agl` mode, else `target`.
5. Target elevation from the antenna on the 4/3 Earth: `e = degrees(atan(ht - r^2 / (2 R_eff) - hant, r))`.
6. `k = fc3d_vs_closer(i, nrange, r)`, a binary search in the ranges texture for the samples strictly closer than `r - 0.001`.
7. Required elevation `need`: -90 when `k == 0`, else the angles texel `(k - 1, bearing, layer)` of the two neighbouring bearings (`i0 = floor(az / 0.5) mod 720`, `i1 = i0 + 1`) blended with `mix(a0, a1, fract(az / 0.5))`.
8. Seen when `e >= need`. After the loop, a fragment inside no emitter's range keeps its colour; else `color.rgb = mix(color.rgb, tint, 0.35)` with tint chosen by the count.
Unlike Python's `required_elevation_deg`, the shader leaves out the sea-level horizon term for targets past the table's last sample. That is negligible because the table already runs to the radio horizon for a 20 km target and `range_m` is capped at the table's reach (`MainWindow.view3d_masks`), so no tinted fragment lies past it.

### 2.5 Texture helpers (lines 92-122)

`floatArray(w, h, layers)`: an empty `GL_R32F` 2D array, nearest filtering, clamped, no mipmaps. `floatImage(w, h, fill)`: a one-channel float image. `arrayUniform(type, name)`: a 16-element uniform array.

### 2.6 `setEmitters(emitters)` and `rebuildTextures()` (lines 154, 175)

`setEmitters` keeps the first 16, compares the list of table pointers with the last uploaded list and **rebuilds the textures only when it changed**; per-emitter numbers (antenna height, agl flag, sample count, range, target height) are uniforms set at once. `rebuildTextures` makes the angles array (width the widest table, height 720, one layer per table, padded with +90 degrees past a table's own samples) and the ranges array (same width, height 1, padded with 1e9 m); with no tables, 1 x 1 layers.

### 2.7 `setEnabled(on)`, `applyCount()`, `layerCount()` (lines 199, 204)

Off sets the shader's count to 0, which leaves every fragment unchanged.

### 2.8 `update(camera, sutAltM)` (line 209)

Once per frame with the camera whose view matrix this frame is really drawn with: for each emitter the antenna's local frame (`GeoPoint::createLocalToWorld`, double precision, absolute altitude) times the view matrix; the origin is its translation, and the three axes are the unit East, North and Up vectors turned by the 3x3 part and normalised, cast to float for the uniforms. `target[i]` is `sutAltM` in SUT mode.

### 2.9 Hooks in `app.cpp`

- `ViewshedUpdater` (line 93) is a camera pre-draw callback that calls `update` with the camera of the frame being drawn; running it from `App::updateScene` (before `viewer.frame()`) would use the matrix the camera held last frame, which made the tint slide over the ground while the view moved.
- `App::applyMasks(masks)` (line 268): loads each entry's `.fcmask` only when its file changed (a failure is logged and the entry skipped), drops tables whose id is gone, and calls `chooseViewsheds()` (line 306), which hands the viewshed the entries with `on` true, **the first 16 in message order**; with more it logs once ("the 3D view draws the first 16"). An entry in SUT-altitude mode is left out until the SUT has a position: its altitude would be 0, so the tint would be for a target at sea level (final review fix M3). A table reloaded in place can keep its address, which `setEmitters` compares to decide on a re-upload, so `setEmitters({})` is called first when any table changed. It then re-hands the tables to the overlays (fences rebuild if anything changed).
- Each frame `App::updateScene` sets `sutAltM_` from the SUT's drawn altitude (line 329) and calls `chooseViewsheds()` again when the SUT gains or loses its position.
- `viewshed_->setEnabled(layers_.viewshed)` (line 249) follows the scene's `viewshed` layer.

## 3. Known limitations

- 16 emitters at most; a 17th chosen emitter is not drawn (logged once, and the page says so in HOW_TO_USE).
- Texture width is the widest table; with a very uneven set (a 90 m-post table beside a 10 m one) the padding wastes memory.
- The shader uses `texelFetch` on `GL_R32F` arrays: needs OpenGL 3.3, which the viewer already requires.
- No sea-level term past the table (2.4); no atmosphere other than 4/3 Earth.
- The tint is applied to the terrain surface only; models and water are not tinted.

## 4. Verification

- Self-test `viewshed`: the Python fixture table loaded for the test scene's facility, the camera 60 km above the antenna looking straight down; the viewshed-off and -on frames must differ in at least 5% of pixels (a shader that failed to compile changes nothing), and at least half the central 200 x 200 pixels must be tinted. **Orientation check:** the fixture's ridge is a straight north-south line 5 km east of the antenna, so ground 10 km west must be mostly green and ground 10 km east dark red; a swapped east/north axis or mirrored bearing would put the red elsewhere.
- Self-test `viewshed_perf`: 16 emitters, median +1.2 to +1.7 ms with the viewshed on (limit +3 ms).
- The self-test must be launched from PowerShell or a clean `PATH`: from Git Bash its GL environment differs and the perf checks fail.

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The tint is a shader on osgEarth's terrain surface (a `VirtualProgram` on the engine's state set), so it follows the real drawn terrain at every level of detail with no extra mesh, and Ruling P3's spike showed the `GL_R32F` texture-array hook works, so no fallback program was needed.
- The shader reads the same horizon tables as the fence and the beam cuts, and follows the same rules as Python except one small, explained term, so the three views agree.
- The result is easy to read: dark red for no emitter, green for one, yellow for two, cyan for three or more, blended into the terrain colour at 35%.
- The textures are rebuilt only when the list of table pointers changes (`setEmitters`), and `setEnabled(false)` sets the count to 0 so every fragment is left unchanged.
- `ViewshedUpdater` runs `update` as a camera pre-draw callback with the matrix the frame is drawn with, which stopped the tint sliding over the ground while the view moved.
- Antenna frames are computed in double precision (`GeoPoint::createLocalToWorld`) and cast to float only for the uniforms.
- The viewshed has an orientation check in the self-test, and its cost with 16 emitters stayed under the +3 ms target: +1.2 to +1.7 ms in PROGRESS_LOG and in section 4 of this record.

**Cons and limits**

- At most 16 emitters are drawn; a 17th chosen emitter is not drawn (logged once, and HOW_TO_USE says so).
- The shader leaves out Python's sea-level horizon term for targets past the table's last sample, and uses only a 4/3 Earth with no other atmosphere; it is negligible only because `range_m` is capped at the table's reach.
- Both texture arrays are as wide as the table with the most range samples, and shorter tables are padded, so a set with very different sample counts wastes texture memory.
- It needs OpenGL 3.3 (`texelFetch` on `GL_R32F` arrays), which the viewer already requires, and the tint covers the terrain surface only, not models or water.
- The shader blends between two neighbouring bearings only for the required elevation; the table has 0.5 degree steps, so detail finer than that is not shown.
- `loadFcmask` runs on the main thread, so a changed table is a one-off frame stall (deferred), and SUT-altitude entries are left out until the SUT has a position.
- The perf self-test fails or is distorted when launched from Git Bash (a different GL environment); it must be run from PowerShell or a clean `PATH`.
