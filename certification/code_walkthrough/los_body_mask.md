# Code Walkthrough: `fgcore/los/body_mask.py`, `read_ac_triangles` in `fgcore/platform_models/ac3d.py`, and the body-mask storage (sub-project E3)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 383 (`body_mask.py`) + 83 added in `fgcore/platform_models/ac3d.py` (`read_ac_triangles`, lines 179-259 of 259) + 24 added in `fgcore/attachments/model.py` = 490, counted with `wc -l` and `git diff --numstat`. The database, marker store, scenario and `MapMarker` additions in 2.11 are counted in `property_pages.md`.
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E3 spec section 4. A **body mask** says which directions an attachment cannot see or radiate in because its own platform (a wing, the fuselage, a mast) is in the way. It is a 1-degree grid in the platform's body frame: `[181, 360]` booleans, row = `round(el) + 90`, column = `round(az) mod 360`, `True` = blocked. Body frame: x forward (nose), y right (starboard), z up; azimuth clockwise from the nose seen from above; elevation above the body x-y plane. A mask comes from a preset, an STK `.bmsk` file, a CSV of boxes, the platform's 3D model, or painting.

## 2. Walkthrough

### 2.1 Grid constants and `BodyMask` (lines 20-33)

`N_EL = 181`, `N_AZ = 360`; `_AZ` (1 x 360) and `_EL` (181 x 1) are the axis arrays every mask builder broadcasts against. `BodyMask(source, mount_m, blocked)`: `source` is `"preset:<id>"`, `"file:<name>"`, `"model"` or `"custom"`; `mount_m` is the antenna's (x, y, z) in metres (used by model generation); `blocked` defaults to all clear.

### 2.2 `_wrap180`, `body_blocked` (lines 36, 41)

`_wrap180` folds degrees into [-180, 180) (array-safe). `body_blocked(mask, az, el)` looks up the nearest grid point (elevation clamped to the grid) and is `False` for no mask.

### 2.3 `body_direction(heading, pitch, roll, az, el)` (line 50)

Turns a world direction (compass azimuth, elevation above the local horizontal) into the body frame. In East-North-Up: `v = (sin a cos e, cos a cos e, sin e)`; forward `f = (sin h cos p, cos h cos p, sin p)`; level right wing `r0 = (cos h, -sin h, 0)`; perpendicular up `u0 = (-sin h sin p, -cos h sin p, cos p)`. Roll turns `r0` and `u0` about `f` (right wing down positive): `right = r0 cos r - u0 sin r`, `up = u0 cos r + r0 sin r`. The components `x = v.f`, `y = v.right`, `z = v.up` give body azimuth `atan2(y, x) mod 360` and elevation `asin(z)`. The C++ `bodyDirection` is a line-for-line port and a Catch2 test holds both to the same cases.

### 2.4 Presets (lines 71-102)

`PRESETS` names six presets; `presets_for_kind(kind)` returns the ids offered for `sut`/`aircraft` (none, top, belly, nose, tail), `ship` (none, ship_mast) and `facility`/`marine` (none only). `preset_mask(id)` builds one from a single boolean expression: top blocks elevation below -5; belly blocks above +5; nose blocks azimuth within 30 degrees of 180 (the rear is hidden when mounted in the nose); tail blocks within 30 of 0; ship_mast blocks within 20 of 180 and below +10.

### 2.5 `paint(mask, az, el, radius, blocked)` (line 104)

Sets or clears every grid point within `radius` degrees on the az/el plane (azimuth wrapped), and marks the mask `"custom"`.

### 2.6 Storage dicts (lines 114-149)

`body_mask_to_dict` gives `{"source", "mount_m": [x,y,z], "bits": base64(numpy.packbits(blocked, row-major))}` (65,160 cells = 8,145 bytes). `body_mask_from_dict` is the inverse; `body_mask_dict_errors(data, prefix)` returns every problem (not an object; source not text; mount not three finite numbers, booleans refused; bits not valid base64 or not 8,145 bytes) with the caller's prefix, `[]` when valid.

### 2.7 `parse_csv_mask(text, source)` (line 156)

Boxes, one per line: `az_min, az_max, el_min, el_max` in the body frame. `#` starts a comment; blank lines are ignored. Azimuth runs clockwise from `az_min` to `az_max`, so `350,10,...` wraps through the nose: a point is inside when `(az - az_min) mod 360 <= (az_max - az_min) mod 360`. Every grid point inside any box is blocked. Errors raise `BodyMaskImportError` naming the line: not 4 numbers, azimuth outside 0..360, elevation outside -90..90, `el_min > el_max`.

### 2.8 `parse_bmsk(text, source)` (line 204) with `_grid_vectors`, `_inside_polygon`

STK body mask: `Begin Exclusion` / `Begin Inclusion` blocks, each with `LocalZ`, `LocalX`, `NumAzElPairs` and a `Begin AzElPairs ... End` polygon in the block's local azimuth/elevation. In STK's body frame z points down, so each grid vector is flipped (`z -> -z`). A block's frame is `z = LocalZ` (unit), `x = LocalX` made perpendicular to `z`, `y = z x x`; local azimuth is `atan2(v.y, v.x)`, local elevation `asin(v.z)`. The polygon's azimuths are unwrapped across 360 (`np.unwrap`) and the test is done at `az` and `az +/- 360` so a polygon straddling 0 works. `_inside_polygon` is even-odd ray casting over arrays. Blocks apply in file order: Exclusion sets points, Inclusion clears them. Errors name the line: no `End`, a block without LocalZ/LocalX, fewer than 3 pairs, a pair that is not two numbers, `LocalX` parallel to `LocalZ`. The two training files in `tests/data` (`BodyMask_hga.bmsk`, `hga_Example.bmsk`) are byte-identical copies of the STK originals.

### 2.9 `_rot`, `model_triangles_body(model)` (lines 276, 285)

Reads the model's `.ac` triangles in FlightGear's frame (x aft, y right, z up) with `read_ac_triangles`, applies the wrapper `<offsets>` the way the viewer does (rotation `rotZ(heading) . rotX(roll) . rotY(pitch)`, then the x/y/z translation; the order matches `viewer3d/src/geometry.h modelOffsets`), then multiplies x by -1 to turn aft into forward (the body frame).

### 2.10 `generate_from_triangles(triangles, mount_m, ignore_within_m=0.5, progress=None)` (line 299) and `_rays_hit` (line 370)

Casts rays from the mount point through the grid and marks every grid point whose ray hits a triangle. The plan's per-triangle Python loop took 18.3 s for 50,000 triangles against the spec's 5 s target, so the shipped code is **vectorised (ruling)**; it measures about 0.70 s for 50,000 triangles.
1. Triangles are shifted to the mount; any triangle with a vertex closer than `ignore_within_m` is skipped (the antenna's own housing) and counted as done.
2. For the rest, each corner's azimuth/elevation gives a grid bounding box: elevation `min-1` to `max+1` degrees; azimuth from the end of the largest empty gap between the three corner azimuths, spanning `360 - largest gap` plus slack. If the span is over 180 degrees, or a ray straight up or straight down hits the triangle (then the elevation runs to that pole), all azimuths are used.
3. All (triangle, grid point) candidate pairs in those boxes are built as flat arrays, in batches of up to 1,000,000 pairs (groups of 500 triangles, split further), and tested with a vectorised **Moller-Trumbore** test: with edges `e1 = b - a`, `e2 = c - a`, `p = d x e2`, `det = p.e1` (skipped when `|det| <= 1e-12`), `s = -a`, `u = (p.s)/det`, `q = s x e1`, `v = (d.q)/det`, `t = (q.e2)/det`; the ray hits when `u >= 0`, `v >= 0`, `u + v <= 1`, `t > 0`.
4. `progress(done, total)` is called after every group and once at the end.
The result is `BodyMask("model", mount, blocked)`.

### 2.11 Storage in the attachment, database and scenario files

- `fgcore/attachments/model.py`: `Attachment.body_mask` (line 612, default `None`); `attachment_to_dict` (624) writes `"body_mask"` only when set (line 646); `attachment_from_dict` (682) reads it when present; `validate_attachment_dict` (958) adds `body_mask_dict_errors` for an optional object (absent or null is valid, so pre-E3 files load unchanged).
- `fgcore/flightlog/database.py`: migration adds `attachments.body_mask TEXT` (line 343) and `map_markers.viewshed TEXT` (282); `insert_attachment`, `update_attachment`, `update_attachments` and the select carry the new column (lines 642-694). `connect()` (144) runs the pragmas, schema and migrations (`_set_up`, 159) under one module-level lock and closes the connection if they fail, because the flight logger's thread and the main window open the database at the same moment at start-up: unguarded, a pre-E3 database failed with "duplicate column name" in 56 of 150 trial rounds and a new one with "database is locked" in about 135 (fix wave A1). Two FlightCore processes starting at once are not covered. `fgcore/mapping/marker_store.py`: `_body_mask_json` (117) turns the dict into JSON text, `None` for no mask; attachment rows read it back at line 103; marker `viewshed` is stored and loaded as JSON text (lines 49-78).
- `fgcore/mapping/models.py` line 82: `MapMarker.viewshed` (dict or `None`); `fgcore/mapping/scenario.py` (line 199): the optional `viewshed` object is validated (`on` bool, `mode` one of sut/msl/agl, `height_m` 0..30000) in scenario files.

### 2.12 `read_ac_triangles(path)` in `fgcore/platform_models/ac3d.py` (line 179)

Walks the AC3D `OBJECT` tree: each object's vertices are placed by its own `rot` (3x3, row-major) and `loc`, then by every parent's (`world_rot = parent_rot @ rot`, `world_loc = parent_rot @ loc + parent_loc`), as AC3D defines. Polygon surfaces (SURF flags low nibble 0) are fanned into triangles from their first corner; line surfaces are skipped. AC3D is Y-up, so each point is turned back with `fg = (ac_x, -ac_z, ac_y)`, the inverse of the file writer's `_fg_to_ac`. Raises `AcFormatError` for an unreadable file, a missing `AC3D` header, or a truncated or malformed file (the line number is in the message); an empty model returns a `(0, 3, 3)` array.

## 3. Known limitations

- The grid is 1 degree: a feature narrower than 1 degree is rounded to the nearest cell.
- Generation uses one mount point and a ray per grid point; thin or open structures can be missed between grid rays, and the model's own `.ac` is only an approximation of the real airframe. A model with no 3D file cannot be generated (the button is disabled).
- `progress` is not called when every triangle is skipped by the ignore radius until the final call, and it counts per 500 kept triangles; both cosmetic (deferred).
- The vectorised code and the plan's per-triangle code were compared once by the reviewer (0 differences); no test locks that equivalence.
- `parse_bmsk` reads only the keywords it needs and ignores the rest of an STK file.

## 4. Verification

- `tests/check_body_mask.py` (`BODY_MASK_OK`): `check_direction` (heading/pitch/roll cases), `check_presets_and_lookup`, `check_csv` (wrap, errors), `check_bmsk` (both STK training files), `check_paint_and_dict` (dict round trip and validation), `check_database` (a mask stored through the database and marker store comes back equal), `check_migration` (a database with the pre-E3 `map_markers` and `attachments` tables opens, gains the `viewshed` and `body_mask` columns, and its old rows read as `None`), `check_two_threads_open` (two threads released together open a new and a pre-E3 database, 15 rounds each, with no error and both columns present).
- `tests/check_body_mask_model.py` (`BODY_MASK_MODEL_OK`): an `.ac` written with `write_ac` reads back to the same triangles; a square plate in front of the mount blocks the expected solid angle and nothing else; the ignore radius skips the housing; wrapper offsets move the model; 50,000 triangles in under 5 s (about 0.70 s).
- `viewer3d/tests/test_masks.cpp` holds the C++ decode, lookup and `bodyDirection` equal to Python's.

## 5. Pros and cons

The strengths of the body-mask design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `generate_from_triangles` (299) is vectorised: the plan's per-triangle Python loop took 18.3 s for 50,000 triangles against a 5 s target, and the shipped code takes about 0.70 s, so generating a mask from a platform model is quick enough to do on a button click.
- A mask can come from five sources (a preset, an STK `.bmsk` file, a CSV of boxes, the platform's 3D model, or painting), and all end in the same `[181, 360]` grid, so `body_blocked` is a single table lookup whatever the source.
- `parse_bmsk` is run on the two real STK training files (byte-identical copies in `tests/data`), so real STK files are known to load. The check asserts only that each parses and blocks some but not all cells, not that every cell matches STK's own result.
- `parse_csv_mask` and `parse_bmsk` raise `BodyMaskImportError` naming the offending line, so a user can fix a bad file without guessing.
- A mask is stored as base64 packed bits (8,145 bytes) and `validate_attachment_dict` treats an absent or null mask as valid, so pre-E3 scenario and database files load unchanged.
- `connect()` (144) runs the schema and migrations under one lock; without it a pre-E3 database failed with "duplicate column name" in 56 of 150 trial rounds when the logger and main window opened it together.
- `body_direction` is one explicit formula, and the C++ `bodyDirection` is a line-for-line port held equal by a Catch2 test, so the viewer and Python cannot drift apart.

**Cons and limits**

- The grid is 1 degree, so a feature narrower than 1 degree is rounded to the nearest cell.
- Generation casts one ray per grid point from a single mount point, so thin or open structures can be missed between rays, and the model's `.ac` is only an approximation of the real airframe; a platform with no 3D file cannot be generated (the button is disabled).
- The vectorised code and the plan's per-triangle code were compared once by the reviewer (0 differences) and no test locks that equivalence.
- The presets are fixed single-expression shapes (for example top blocks elevation below -5 degrees); they are not tuned to any particular airframe.
- `parse_bmsk` reads only the keywords it needs and ignores the rest of an STK file.
- `connect()`'s lock covers threads in one process only; two FlightCore processes starting at once are not covered.
- The `progress` callback is cosmetic: it counts per 500 kept triangles and is not called until the final call when every triangle is skipped by the ignore radius.
