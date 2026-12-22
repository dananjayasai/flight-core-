# Code Walkthrough: objects and camera (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 150 (`viewer3d/src/objects.h`) + 369 (`objects.cpp`) + 41 (`camera.h`) + 93 (`camera.cpp`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`ObjectSet` (`objects.*`) draws the SUT and every emitter: one chain of OSG nodes per object, built and updated from `scene` messages and moved by `state` messages, plus a name label, a rotate handle in edit mode, and the picking and projection helpers the edit handler and the self-test use. `CameraControl` (`camera.*`) turns `camera` messages into osgEarth viewpoints and produces the `camera_pose` lines FlightCore saves. See [view3d_overview.md](view3d_overview.md) for the frame sequence.

## 2. Walkthrough

### 2.1 Node chain of one object (`objects.h`)

Parent first: `place` (an `osgEarth::GeoTransform`: where it is; local frame East-North-Up; ground kinds `facility`, `marine`, `ship` use `ALTMODE_RELATIVE` at `mast_height_m` so they sit on the drawn DTED, moving kinds `sut` and `aircraft` use `ALTMODE_ABSOLUTE`); `attitude` (`osg::MatrixTransform`, the body rotation, carries the user value `fc3d_id` that picking reads); `scaler` (a uniform scale chosen every frame); `offsets` (the model's XML `<offsets>` matrix); and the model itself, or a coloured sphere when the model is missing. The rotate handle is a second child of `place`, beside `attitude`, tagged `fc3d_rotate`. The `LabelNode` lives in a separate group. `ObjectNode` holds all of these as `ref_ptr`, the last scene entry (`info`), a `Smoother`, the drawn `pose`, `placed`, `markerOnly`, `scale`, and the handle radii.

**`pose.alt_m` means mast height above the ground for ground kinds and absolute altitude above sea level for moving kinds.** Constants: `kMinPixelsPerMetre = 2`, `kMaxScale = 5000`, `kHandleInner = 22` m, `kHandleWidthRatio = 1.35`.

### 2.2 Free functions (`objects.cpp`)

- **`toOsg(Mat3)`**: our matrices work on column vectors; OSG multiplies row vectors (`v * M`), so the same rotation is the transpose. The function copies `m[col][row]`.
- **`kindColour(kind)`**: sut yellow (1, .9, .2), facility red, aircraft orange, marine cyan, anything else (ship) blue; alpha 1.
- **`isMovingKind(kind)`**: true for `sut` and `aircraft`.
- **`labelStyle()`** (anonymous): white 14 px text with a black halo, centre-bottom aligned, 24 px above the position, decluttering off (never hidden by overlap).
- **`makeMarker(kind)`** (anonymous): an 8 m radius sphere in the kind's colour in a `Geode`, passed through `osgEarth::Registry::shaderGenerator()` so it is lit like the terrain. Drawn when a model is missing; the scaler keeps it visible at any range.
- **`makeHandle(id, inner, outer)`** (anonymous): a flat translucent white ring (alpha 0.55) in the East-North plane, 48 segments in one triangle strip between `inner` and `outer` metres, blend on, back-face culling off, depth writes off, in the transparent bin, tagged `fc3d_rotate = id`.
- **`pickAt(camera, root, x, y)`.** Builds a **world-space** line segment by hand and intersects it with `root`. The window matrix is `view * projection * viewport.computeWindowMatrix()`; its inverse maps the pixel at depth 0 and depth 1 to the near and far points. A `LineSegmentIntersector` created in window coordinates and started at a plain `Group` finds nothing: it is converted to world space only when the visitor meets a `Camera` or `Transform` above the geometry, otherwise it compares window coordinates with world-space bounds. Intersections come back nearest first; for each hit it walks the node path from the leaf up and returns the first node carrying `fc3d_rotate` (handle) or `fc3d_id` (object). `root` is `pickRoot()`, which holds only the objects, so terrain never blocks a pick.
- **`projectToWindow(camera, world, x, y)`**: false when the point is behind the camera (eye-space z of 0 or more, since OSG looks down -z); otherwise `world * view * projection * window` gives pixel x and y (origin bottom-left).

### 2.3 `ObjectSet`

- **`ObjectSet(mapNode)`**: stores the map node and its geographic SRS; creates the groups `fc3d-objects` and `fc3d-labels` and adds both under the `MapNode`. The `fc3d-` name prefix is what `terrainAt` uses to ignore overlays (see [view3d_edit.md](view3d_edit.md)).
- **`loadModel(ref, kind, marker)`**: if `ref` has a path, a cached node is returned; otherwise `osgDB::readRefNodeFile` loads it, `shaderGenerator().run` converts the model's fixed-function state (textures, materials) to osgEarth shaders so it draws and is lit like the terrain, and the node is cached by path and logged. A missing or unreadable file logs one warning per path (`warnedModels_`). With no model or a failed load it returns a marker sphere and sets `marker = true`. The cache is never emptied.
- **`setModel(node, info)`**: clears the `offsets` children, adds the loaded model, sets `markerOnly`. For a real model the offsets matrix is `toOsg(modelOffsets(h, p, r)) * translate(x, y, z)`, which rotates first, then moves; a marker gets the identity. It then clears the handle and, for an editable object, sizes it: inner radius `max(22 m, 1.3 x bounding radius of the offsets node)`, outer 1.35 x inner, and adds `makeHandle`.
- **`createNode(info)`**: builds the chain (`place` > `attitude` > `scaler` > `offsets`, handle under `place`), sets `fc3d_id` on `attitude`, the handle's node mask from the current `handlesVisible_`, and for ground kinds `place->setTerrain(mapNode->getTerrain())` so relative altitude is measured from the drawn terrain. It calls `setModel`, creates the `LabelNode` with the name, and hides moving kinds (node mask 0) until their first state arrives. Adds `place` to the objects group and the label to the labels group.
- **`placeGround(node)`**: for a ground object with a position, creates a `GeoPoint` (lon, lat, mast height, `ALTMODE_RELATIVE`), sets the `place`, sets `attitude` to `toOsg(bodyToEnu(facing, 0, 0))`, moves the label and records `pose` and `placed = true`.
- **`removeNode(node)`**: removes `place` and the label from their groups; the `ref_ptr`s release the rest when the map entry is erased.
- **`applyScene(scene)`**: for each scene object, a changed kind removes and rebuilds the object; a missing object is created; a changed model (`sameModel`) calls `setModel`. A changed name calls `label->setText`. It stores the new `info` and re-places ground kinds every time, so a position moved in FlightCore snaps the object to it. Objects absent from the scene are removed.
- **`applyState(state, now_s)`**: for each moving pose whose id is a known moving object, `smoother.push(now_s, pose)`; other ids are ignored.
- **`update(draw_t, camera)`**, once per frame. First it computes the metres one pixel covers per metre of distance: `2 tan(fovy/2) / viewport height`, and the eye position from the inverse view matrix. For each object: a moving kind takes `smoother.at(draw_t)` (skipped if empty), sets `pose`, `place` (absolute altitude), `attitude` (`bodyToEnu(heading, pitch, roll)`) and the label, and on the first sample un-hides itself. For every placed object: `distance` from the eye to `place`, `scale = clamp(2 x distance x metresPerPixelPerMetre, 1, 5000)`, so a model is never smaller than real size, never below 2 pixels per metre when far (a 19 m jet is at least 38 px long) and never more than 5000 times real size. The `scaler` gets that uniform scale. The handle matrix is the same scale then a translation of `-mast_height_m` in z, so the ring lies on the ground below a mast.
- **`setLabelsVisible(on)`**: node mask of the labels group. **`setHandlesVisible(on)`**: sets `handlesVisible_` (for objects created later) and every handle's node mask.
- **`find(id)`**: pointer into the map, or null. **`all()`**, **`pickRoot()`**, **`mapNode()`**: inline getters.
- **`frame(id, out)`**: the object's `place` matrix (local ENU to world); false for an unknown or unplaced object. Overlays place beams and rings with it.
- **`worldCenter(id, out)`**: the bounding-sphere centre of `attitude` (in `place`'s frame, since a transform's bound includes its own matrix), taken to world through the `place` matrix. The self-test projects this to a pixel.

### 2.4 `CameraControl` (`camera.cpp`)

- **`roundTo(value, perUnit)`** (anonymous): `round(value x perUnit) / perUnit`. Dividing by an exact integer scale, not multiplying by 1e-5, keeps 13.0 as 13.0.
- **`CameraControl(manipulator, mapNode)`**: stores both.
- **`apply(msg, objects)`**: builds an `osgEarth::Viewpoint` per mode. `follow_sut`: the SUT must exist and be placed (else logs and returns); the manipulator's tether mode is set to `TETHER_CENTER_AND_HEADING` (the camera follows the node's position and heading only, not pitch and roll; final review fix M2, before, the default tether mode left the camera behind in no defined direction), then the viewpoint is tethered to the SUT's `attitude` node with heading 0 (relative to the nose, so the camera sits behind the aircraft), range 3000 m and pitch -20 degrees, 1 s flight; panning breaks the tether (EarthManipulator default). `look_at`: the object must be drawn; the focal point is its `place` translation converted with `GeoPoint::fromWorld`, range 5000 m, pitch -30 degrees, 1 s flight. `pose`: focal point (lon, lat, alt absolute), heading, pitch and range as given, an instant jump (duration 0). It logs `camera: <mode>`.
- **`poseLine()`**: reads `manipulator->getViewpoint()`, transforms the focal point to geographic (a tethered viewpoint may hold it in the map SRS), rounds latitude and longitude to 1e-5 degrees, altitude and range to 1 m, angles to 0.1 degree, and returns `makeCameraPose(...)`.
- **`poseLineIfMoved(now_s)`**: returns `""` if less than 2 s has passed since the last check; otherwise it records the time of this check, formats the pose, and returns it only if it differs from the last line returned (final review fix M10: the time was recorded only on a send, so a still camera formatted a JSON line on every frame after 2 s).

## 3. Known limitations

- The handle ring is centred on the `place` origin, not on the model's offsets, so a model with a large XML x/y offset sits off-centre in its ring.
- Picks use only the objects group, so an object hidden behind a hill can still be picked through the terrain.
- The handle is rebuilt only when the model changes. A scene that changes only `editable` leaves the handle as it was.
- `bearingEnu(0, 0)` and similar degenerate inputs belong to the edit handler; see [view3d_edit.md](view3d_edit.md).
- A moving object that stops receiving states stays at its last pose; it is not removed until the scene drops it.
- The model cache is keyed by path and never invalidated: a model file edited while the viewer runs is not reloaded.
- `follow_sut` and `poseLine` while tethered were not checked live (no check drives a tethered camera), and the tether-mode change (behind the SUT) is likewise unverified on screen. A change in the pose is reported within about 2 s of the last check, not at once.
- `applyScene` re-places every ground object on each scene message (the scene is resent only when its text changes, or on an edit, so this is cheap).

## 4. Verification

- Self-test `objects`: three objects exist, the facility's model really loaded (`markerOnly` false), the SUT and aircraft are placed, and the aircraft (no model) is a marker.
- Self-test `pick`: projects the facility's bounding-centre to a pixel (searching a ring up to 12 px for a pixel that hits, since the model is a mast and a dish and its centre can fall in a gap) and requires `pickAt` to return id `"1"` as the object, not the handle. `pick_empty`: a corner pixel returns nothing (a weak probe, since the terrain is not in the pick root anyway).
- Self-test `edit move`, `edit rotate`, `select` use `pickAt`, `projectToWindow`, `frame`, `worldCenter` and the handle radii.
- Self-test camera: `lookAt` helpers in the test set viewpoints directly; `CameraControl::apply` and `poseLine` have no C++ check of their own.
- Unit tests do not cover this unit (it needs OSG and a GL context).

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- Each object is one fixed chain (`place` > `attitude` > `scaler` > `offsets`), with the rotate handle and label kept separate, so placing, turning, scaling and model offsets are independent and easy to follow.
- Ground kinds use `ALTMODE_RELATIVE` with `setTerrain`, so a mast sits on the drawn DTED, and moving kinds use absolute altitude.
- The per-frame scale is clamped to 1 to 5000 times real size and never below 2 pixels per metre, so a 19 m jet is still at least 38 px long when far away, and the 8 m marker sphere drawn for a missing model stays visible.
- `pickAt` builds the world-space ray by hand and intersects only the `pickRoot()` objects group; this avoids a WINDOW-frame intersector that finds nothing at a plain `Group`, and terrain never blocks a pick.
- A missing or unreadable model logs one warning per path and falls back to a coloured marker sphere, so the scene still draws.
- `loadModel` caches by path and runs `shaderGenerator` once, so adding many objects with the same model costs one load.
- `CameraControl::poseLineIfMoved` reads and formats the pose at most once every 2 s and sends it only when it changed (fix M10), so a still camera costs nothing between checks.
- `follow_sut` uses `TETHER_CENTER_AND_HEADING`, so the camera follows position and heading but not the aircraft's pitch and roll (fix M2).

**Cons and limits**

- The rotate handle is centred on the `place` origin, not the model's offsets, so a model with a large XML x or y offset sits off-centre in its ring.
- Picks use only the objects group, so an object hidden behind a hill can still be picked through the terrain.
- The handle is rebuilt only when the model changes, so a scene that changes only `editable` leaves the handle as it was.
- The model cache is keyed by path and never emptied, so a model file edited while the viewer runs is not reloaded.
- `follow_sut`, `poseLine` while tethered, and the tether-mode change were not checked live, `CameraControl::apply` and `poseLine` have no C++ check, and a pose change is reported up to about 2 s after it happens.
- A moving object that stops receiving states stays at its last pose until the scene drops it.
- `applyScene` re-places every ground object on each scene message, which is cheap only because the scene is resent just when its text changes or on an edit.
- No unit test covers this unit (it needs OSG and a GL context); it is covered only by the self-test lines `objects`, `pick` and the edit lines, and `pick_empty` is a weak probe.

## Open-time changes (after E2: background model reads)

- **`setAsyncModels(on)`** (off by default; `App::run` turns it on, the self-test leaves it off except in `models_async`). With it on, `loadModel` for a path not cached and not already being read starts one `std::async` read (`osgDB::readRefNodeFile`) per path in `pending_` and returns the kind's marker (`marker = true`, so `markerOnly` is true while loading).
- **`finishModel(path, node)`** runs `shaderGenerator().run` on the main thread (a few milliseconds even for the Jaguar), caches the node and logs "model loaded", or warns once for a missing file. The synchronous path uses it too.
- **`collectModels()`**, called at the top of `update` while `pending_` is not empty, takes every finished read and re-runs `setModel` on each object still showing a marker for a path that loaded (a failed read is warned once and its objects stay markers; a later model change retries the file, as before); `setModel` also resizes the rotate handle to the model. `modelsPending()` reports whether reads are still running.
- **Pros:** a large model (FlightGear's 9 MB Jaguar, 1.7 s to read) no longer freezes the window or holds back the imagery, labels and terrain messages behind the scene. **Cons:** the SUT is drawn as a marker for about 2 s after the 3D View opens; a model whose file changes on disk while being read is read once (as before, the cache is never emptied); the process exits with `TerminateProcess`, so a read still running at exit is simply dropped.
