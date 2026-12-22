# Code Walkthrough: `fgcore/los/terrain_edits.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 630 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 4.3. The edit model (one plain dict per edit), its validation, the outline each edit draws in both views, and the bake that turns the enabled edits into height tiles on the fixed 1/3 arc-second grid of `layered_terrain.py`. No Qt.

**Inputs and outputs.** An edit is a dict with `id`, `name`, `enabled`, `kind` and the kind's own fields; positions are `[lat, lon]` lists. Edits are treated as immutable (a change makes a new dict), which is what lets the controller's undo stack hold plain references. `bake_edits(edits, below_grid, below_fingerprint, folder)` returns tile key -> `.flt` path of every tile in use.

**Kinds** (`EDIT_KINDS`): hill and pit (a point), ridge and berm (a line of two or more points), pad (a rectangle with a heading), area (a polygon, operation set/raise/lower), brush (strokes: raise, lower, smooth, flatten) and point (one new height). For the shapes the change is `H x clamp(1 - d tan(slope) / H, 0, 1)` with d the distance from the top; brush and point use a cosine fall-off `0.5 x (1 + cos(pi d / R))`.

## 2. Walkthrough

### 2.1 Constants and `Field` (lines 42-100)

`MAX_EXTENT_M = 50 000`, `PAD_SIDE_LIMIT_M = 1 000`, `MAX_POINTS = 500`, `MAX_STROKES = 2 000`, `MAX_STROKE_POINTS = 2 000`, `FORMAT_VERSION = 1`. `Field` (56) is one number a kind carries: key, panel label, allowed range (low end exclusive with `lo_open`), starting value, unit and decimals. `FIELDS` holds each kind's fields in panel order; both validation and the panel's Settings form read it, so a limit lives in one place. `KIND_NAMES` gives the panel's names.

### 2.2 Validation (lines 100-205)

`validate_edit(edit, prefix="edit")` (136) returns every error (empty = safe): the common keys, the kind's fields (`_check_field`, 105), the geometry (`_check_latlon`, 117, which keeps |lat| <= 80 and |lon| <= 179.5; `_check_points`, 125), brush strokes (`_validate_strokes`, 177) and finally the extent (at most 50 km across). The scenario loader and `TerrainStore` both call it, so a hand-edited file cannot reach the bake unchecked.

### 2.3 Geometry helpers (lines 205-300)

`reach_m` (214) is how far the change reaches beyond the edit's points; `base_width_m` (231) is the foot width the panel shows; `edit_bounds` (236) is (west, south, east, north) of every post the edit can change; `move_edit` (247) shifts every point and stroke path; `edit_handle` (260) is the drag handle; `edit_outline` (266) gives the lines both views draw (foot circle of 48 points, centre line, rectangle, polygon, stroke paths); `new_edit_id` (295) gives 12 characters.

### 2.4 Applying one operation (lines 302-455)

`_local_xy`, `_segment_distance`, `_path_distance`, `_inside_polygon` (even-odd), `_falloff` and `_box_mean` (smoothing pulls towards a box mean over +/- radius/4 posts, between 1 and 64) are the numpy building blocks. `_Op` (362) is one operation (an edit, or one brush stroke) with its bounds and the posts of surrounding ground it reads; `_ops` (371) lists an edit's operations in order. `apply_op(op, cur, lats_1d, lons_1d)` (384) returns (new heights, covered) for one operation, where `covered` marks the posts it writes. Distance to a path, not mouse speed, sets a brush's effect.

### 2.5 The bake (lines 454-630)

- `_tiles_of` (454) lists the tiles an operation touches; `group_edits` (465) splits the enabled edits into groups whose tiles touch (union-find), each in list order.
- `group_hash` (491) names a group's files: SHA-1 of the format version, the terrain below and the group's edits (sorted-key JSON), 20 hex digits. Files are therefore never overwritten, an undo finds its old tiles on disk, and a mask's cache key changes exactly when the ground does.
- `_bake_group` (498) bakes one group in memory, starting from `below_grid` (bilinear) and applying each operation to the result of the ones before. Each operation computes every tile it touches from the state before it (smoothing reads neighbours through `_padded_window`, 550), then all its tiles are committed, so no seam appears at a tile edge. Only posts an operation covers are written; every other post is void, so ground outside every edit keeps its exact present height.
- `bake_edits` (568) bakes each group whose manifest and files are not already on disk, writing tiles first and the manifest last (`_read_manifest`, 594, treats a missing or wrong-size file as "bake again"), and returns the tile map. `open_tiles` (613) opens them as `HeightRaster`s. `prune_baked` (618) deletes every file belonging to no group in `keep`; mapped files are skipped (Windows) and go at a later prune.

## 3. Error handling

Validation returns messages and never raises. `bake_edits` raises `OSError` when a file cannot be written; the controller then keeps the previous terrain and shows the reason. A half-written group is invisible (no manifest) and simply baked again. `prune_baked` ignores files it cannot delete.

## 4. Known limitations

- Flatten (`level_inside`, in the controller) measures the natural ground under the polygon, so an area that overlaps another edit flattens to the ground below that edit.
- Edits never cross the antimeridian and stop at 80 degrees of latitude (plan ruling 8).

## 5. Verification

`tests/check_terrain_edits.py` (`TERRAIN_EDITS_OK`): validation, each shape's profile and the seams between tiles and berms, group and file naming, and the bake time (about 41 ms for a 5 km edit against the 150 ms target). `tests/check_terrain_edit_los.py` checks the edited ground through the horizon tables and the straight-line check. `tests/check_terrain_editor_ui.py` covers the controller's use of it.

## 6. Pros and cons

The strengths of the edit model and bake, and their costs and limits as the code stands at master d24a01a2.

**Pros**

- Edits are plain dicts treated as immutable (a change makes a new dict), so the controller's undo stack can hold plain references and there is no Qt in this module, which keeps it easy to test.
- Limits live in one place: `FIELDS` feeds both `validate_edit` and the panel's Settings form, and the scenario loader and `TerrainStore` both call `validate_edit`, so a hand-edited file cannot reach the bake unchecked.
- `group_hash` (491) names baked files by a SHA-1 of the format version, the terrain below and the group's edits, so files are never overwritten, an undo finds its old tiles on disk, and a mask's cache key changes exactly when the ground does.
- `_bake_group` computes each operation's tiles from the state before it and then commits them all, so no seam appears at a tile edge, and only posts an operation covers are written, so ground outside every edit keeps its exact present height.
- `bake_edits` writes tiles first and the manifest last, and `_read_manifest` treats a missing or wrong-size file as "bake again", so a crash leaves nothing half-written that is used.
- `group_edits` bakes only groups whose tiles touch (union-find) and skips groups already on disk, so a change re-bakes only what it affects; a 5 km edit bakes in about 41 ms (56 ms at the E2 final fix wave) against a 150 ms target.
- `bake_edits` starts from `below_grid` bilinear heights, so 30 m data leaves no stair steps in a 10 m tile.

**Cons and limits**

- Flatten (`level_inside`, in the controller) measures the natural ground under the polygon, so an area that overlaps another edit flattens to the ground below that edit.
- Edits never cross the antimeridian and stop at 80 degrees of latitude (plan ruling 8); an edit is also limited to 50 km across, and a line or area to 500 points (a brush to 2,000 strokes of up to 2,000 points each).
- Smoothing pulls towards a box mean over +/- radius/4 posts clamped to 1 to 64 posts, a fixed rule rather than a true filter.
- Baked tiles come from a hash of the terrain below, so any change to the base or imports re-bakes every group and leaves the old files until `prune_baked` runs; files still mapped on Windows are skipped and go at a later prune.
- `prune_baked` ignores files it cannot delete, so a locked file can stay on disk for a while.
- `bake_edits` raises `OSError` when a file cannot be written; the controller then keeps the previous terrain, so a full disk shows an error rather than partial edits.
- The inner `tile()` helper in `_bake_group` returns a 3-element list where its caller works with a 2-element shape, which is fragile if either side changes (E2 Task 2 deferred minor).
