# Code Walkthrough: 3D editing (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 78 (`viewer3d/src/edit.h`) + 238 (`edit.cpp`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`EditHandler` is the mouse and keyboard editing of a ground, marine or ship emitter in the 3D view. With the toolbar's Edit toggle on, dragging an editable object moves it, dragging its ring (the rotate handle) turns it, and a click selects it. While a drag runs, a translucent white arrow (the ghost) with a yellow heading label shows where the object would end up; the real object moves only after FlightCore applies the edit and resends the scene. The handler is added to the viewer before the camera manipulator, and marks the events it uses as handled, so a drag that moves an object never also orbits the camera. See [view3d_overview.md](view3d_overview.md) trace 2 for the whole path.

## 2. Walkthrough

### 2.1 Free functions

- **`kClickTolerancePx = 4`**: a press and release closer than 4 pixels is a click, not a drag.
- **`arrowMesh()`** (anonymous): the ghost arrow in the East-North plane, 0.5 m above the ground, pointing north: a head from (0, 30) to (+-12, 6) and a shaft 8 m wide down to y = -24, three triangles. Metres before scaling.
- **`ghostLabelStyle()`** (anonymous): 14 px yellow text with a black halo, centre-bottom, 30 px above the position, UTF-8 (for the degree sign), decluttering off.
- **`isOverlayPath(path)`** (anonymous): true when any node on a path has a name starting `fc3d-`, i.e. belongs to something the viewer draws (objects, beams, rings, ghost) rather than the terrain.
- **`windowPixel(ea, camera, x, y)`**: converts the event's normalised coordinates (which already account for the event's input range and y direction) to window pixels with the origin bottom-left: `x = vp.x + (xn + 1) / 2 x vp.width`, same for y.
- **`terrainAt(camera, mapNode, x, y, world)`.** Builds a world-space ray through the pixel with the inverse of `view * projection * window`, exactly like `pickAt` (a WINDOW-frame intersector started at a plain `Group` finds nothing), and intersects it with the whole `MapNode`. It skips hits whose node path passes through an `fc3d-` group, and returns the first (nearest) remaining hit's world point. False when the ray hits no terrain (the sky).

### 2.2 `EditHandler`

**`EditHandler(objects, mapNode, send)`.** Builds the ghost under a group named `fc3d-ghost`: a `GeoTransform` (with the map's terrain set, so altitude is relative to the drawn ground) holding a `MatrixTransform` with the arrow mesh (white, alpha 0.5, via `meshGeode`), and a dynamic `LabelNode`. The group is hidden (node mask 0) and added under the `MapNode`.

**`setEnabled(on)`.** Turning edit off while a gesture is in progress calls `cancel("edit mode turned off")`. Then stores the flag. `dragging()` (inline) is true while the mode is not `None`.

**`showGhost(scale)`.** Places the ghost at the target lat/lon, 2 m above the ground (`ALTMODE_RELATIVE`), sets its matrix to `scale(scale) * rotZ(-facing)` (the arrow turned clockwise by the facing, at the object's current display scale), sets the label to the facing rounded to a whole degree, three digits plus a degree sign (`wrap360(round(facing)) % 360`), puts the label at the same point and shows the group.

**`hideGhost()`.** Node mask 0.

**`cancel(why)`.** Logs, sets the mode to `None`, clears `haveTarget_`, sets `swallowing_ = pressed_` (a cancel while the left button is still down means its DRAGs and its RELEASE must still be swallowed), hides the ghost.

### 2.3 `EditHandler::handle(ea, aa)`

Returns false unless the action adapter is an `osgViewer::View`. A `switch` on the event type:

**`DOUBLECLICK` and `PUSH`** (treated exactly alike, because OSG's Win32 window reports a quick second press as `DOUBLECLICK`):

1. While a gesture is active or being swallowed, a press of any button other than left is swallowed (return true) and must not reset the gesture's state.
2. Otherwise `swallowing_ = false`, `pressed_` = (this is the left button), `moved_ = false`, the press position is stored.
3. If it is not the left button, or edit is off, return false (the camera gets it).
4. Pick at the pixel with `pickAt` over `objects_.pickRoot()`. If it hit nothing, or the object is not `editable`, return false.
5. Start the gesture: `id_` = the object, mode `Rotate` when the hit was the handle and `Move` otherwise, `haveTarget_ = false`, the target lat/lon from the object's drawn pose, the target facing from its scene `facing_deg`. Return true, so the camera does not start orbiting.

**`DRAG`:**

1. If the left button is down and the pointer has moved at least 4 px from the press, `moved_` becomes true.
2. If swallowing, return true (a cancelled gesture's drag is kept from the camera).
3. With no gesture, return false. Before the click tolerance is passed, return true without doing anything.
4. If the object has left the scene, `cancel("object left the scene")`.
5. `terrainAt` at the cursor. If the ray hits the sky, hide the ghost, leave `haveTarget_` false and return true: releasing here cancels.
6. Otherwise convert the world point to a geographic point. `Move`: the target lat/lon is the hit point. `Rotate`: the target facing is `bearingEnu` of `enuOffset(object lat/lon, hit lat/lon)`. `showGhost(object scale)`, return true.

**`RELEASE`:**

1. If a gesture is active or swallowed and the released button is not left, ignore it (return true).
2. If swallowing: clear `swallowing_` and `pressed_`, send nothing, return true.
3. `wasClick` = left press that never moved past the tolerance. Clear `pressed_`.
4. If a gesture is active: end it and hide the ghost. A click sends `selected` for the object (even in edit mode); otherwise, with no terrain target, log "released over the sky" and send nothing; for `Move` send `makeEditPosition(id, lat, lon)`; for `Rotate` send `makeEditFacing(id, wrap360(round(facing)))`. Return true.
5. With no gesture: if it was a click (this is how selection works with edit off, and for a non-editable object such as an aircraft), `pickAt` and send `selected` for whatever was hit. Return false so the camera still sees the release.

**`KEYDOWN`:** Esc with a gesture in progress calls `cancel("Esc")` and returns true, so `KeyForwarder` does not also send an Esc key line to FlightCore. All other keys return false. Other event types return false.

**Event rules in short.** A non-left button is ignored during a gesture. After a cancel, input is swallowed until the left button is released. `DOUBLECLICK` is treated as `PUSH`.

## 3. Known limitations

- Moving snaps the object's centre to the cursor, with no offset for where on the object the press landed.
- `bearingEnu(0, 0)` gives 0, so dragging the handle exactly over the object's centre sets facing 0 and the ghost can flicker to 0 when the cursor passes the centre.
- A RELEASE after the object was removed from the scene (without a DRAG in between) still sends the old id; FlightCore's `validate_edit` refuses an unknown id.
- `hideGhost` over the sky does not reset `targetLat_` or `targetFacing_`; `haveTarget_ == false` is what blocks the send, so the stale values are never used.
- If the left RELEASE is lost while swallowing, right-button events stay swallowed until the next left press. It heals itself.
- The `edit` self-test lines do not assert the direction or the exact position of a move, only that one edit line arrives with a distance between 10 m and 2 km.
- The released position is sent unrounded; an open Properties form holding it rounds it to 6 decimal places on the next Apply.

## 4. Verification

Self-test checks (`checkEdits`, with the test scene's editable facility `1`, non-editable aircraft `2`, edit mode on):

- `edit move`: press on the facility, three drags 20 px apart, release: exactly one `edit` line with `lat`, 10 m to 2 km from the start.
- `edit rotate`: press on the handle's east side, drag to well north, release: one edit line with a `facing_deg` within 20 degrees of 0.
- `select`: press and release on the aircraft sends exactly `{"id":"2","type":"selected"}`.
- `key`: an F11 key-down sends the `F11` key line.
- `edit esc cancel`: Esc during a drag sends nothing, and Esc is not forwarded as a key line.
- `edit sky cancel`: releasing over the sky sends nothing.
- `edit right button`: a right-button press and release during a left drag are swallowed, the drag continues and the left release sends one `lat` edit.
- `edit cancel swallows`: after an Esc cancel with the button held, the next DRAG and the RELEASE are still handled and nothing is sent.

The events are built as `osgGA::GUIEventAdapter` objects and fed straight to `EditHandler::handle`. The Python side of an edit (`validate_edit`, `view3d_edit`) is covered by the Python checks of Tasks 8 and 9 (see the Python records).

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The viewer only proposes an edit: the real object moves after FlightCore validates it and resends the scene, so a refused or bad edit can never leave the 3D view out of step with the saved data.
- A translucent ghost arrow with a heading label shows where the object would end up during a drag, and `terrainAt` places it on the drawn ground, so the preview matches what the user sees.
- The handler is added before the camera manipulator and marks events handled, so a drag that moves an object never also orbits the camera.
- `DOUBLECLICK` is treated as `PUSH` (Win32 reports a quick second press that way), and a gesture cancelled with the button down swallows its remaining drags and release, so Esc, a right-click or release over the sky cannot send a stray edit.
- Esc during a drag is consumed here, so `KeyForwarder` does not also send an Esc key line to FlightCore.
- The self-test feeds real `GUIEventAdapter` events through `EditHandler::handle` and checks move, rotate, select, key, Esc cancel, sky cancel, right button and cancel-swallow cases.
- With the Terrain Editor closed E1 behaves exactly as before; `setSelectSuppressed` only takes effect while a terrain drawing tool is live, and `terrain_tools_inactive` checks that.

**Cons and limits**

- Moving snaps the object's centre to the cursor with no offset for where on the object the press landed, so the object can jump at the start of a drag.
- `bearingEnu(0, 0)` is 0, so dragging the rotate handle exactly over the object's centre sets facing 0 and the ghost can flicker as the cursor passes it.
- A RELEASE that comes after the object left the scene, with no DRAG in between, still sends a line with the old id (an `edit` if the drag had already moved, otherwise a `selected`); it relies on FlightCore to refuse an unknown id (`validate_edit` does so for an edit).
- The `edit` self-test lines do not check the direction or exact position of a move, only that one edit line arrives 10 m to 2 km from the start.
- If the left RELEASE is lost while swallowing, right-button events stay swallowed until the next left press (it heals itself).
- The released position is sent unrounded; an open Properties form holding it rounds it to 6 decimal places on the next Apply.
- Editing covers ground, marine and ship emitters only; an aircraft can be selected by click but not moved or turned.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 task 10, in `viewer3d/src/edit.{h,cpp}` (12 lines). `EditHandler::setSelectSuppressed(bool)` is called by `App::updateEditEnabled` while a terrain drawing tool is live, so a plain click is the tool's and does not also select the emitter under the pointer. `handle` now ignores a PUSH that an earlier handler already used (`ea.getHandled()`), clearing `pressed_`, so a terrain click can never start an E1 move or turn. With the Terrain Editor closed, E1 behaves exactly as before; the self-test line `terrain_tools_inactive` checks that. The new handler is `terrain_edit.*` (`view3d_terrain_edit.md`).
