# Code Walkthrough: `fgcore/los/layered_terrain.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 377 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 4.2. Once the user has imports or elevation edits, every line-of-sight, horizon-table and detection check must read the changed ground. `LayeredTerrain` is the terrain object they read. It has `TerrainLibrary`'s methods (`has_coverage`, `height_m`, `heights_m`, `post_spacing_m`, `fingerprint_items`, `tiles`, `skipped`, `close`), so no caller needs to know which one it has. `MainWindow._get_elevation_grid()` still returns the plain `TerrainLibrary` while nothing is on, so the code path with no layers is unchanged (checked by `tests/e2_regression_probe.py`).

**Layers, bottom to top:** the base (a `TerrainLibrary`: DTED, then the bundled grid, else 0 m), the enabled imports in list order (top of the list wins), then the baked edit tiles. At a point the highest layer with a real height wins; a void (NaN) falls through to the layer below.

**Inputs and outputs.** `LayeredTerrain(base, imports, edit_tiles)`: `imports` is one list of `HeightRaster` per enabled import (top first), `edit_tiles` maps a tile key to the `HeightRaster` of a baked tile. Outputs are heights in metres, post spacings, a fingerprint list for the mask-cache key, and the edit-only reads the horizon table and the straight-line check use.

**The edit grid.** Baked posts lie on one worldwide grid of 1/3 arc-second (`POSTS_PER_DEG = 10800`, `STEP_DEG`, `STEP_M` about 10.3 m). A tile is `TILE_POSTS = 540` posts square. Post (ilat, ilon) = (rint(lat x 10800), rint(lon x 10800)) and its tile is (ilat // 540, ilon // 540). Tiles never share a post, so a lookup needs no seam rule.

## 2. Walkthrough

### 2.1 Tile helpers (lines 28-45)

`tile_key(lat, lon)` gives the tile holding the nearest post. `tile_axes(key)` gives the 540 latitudes (north to south) and 540 longitudes (west to east) of its posts. `tile_bounds(key)` gives (west, south, east, north) of the covered area: the outer posts plus half a step.

### 2.2 `LayeredTerrain` construction and plain terrain methods (lines 48-180)

- `__init__` (52) keeps the layers, builds each edit tile's covered box once (used by `edit_spans`) and the box around all tiles; `_union_bounds` (71) gives the box around a set of rasters.
- `tiles` (81) and `skipped` (86) pass through the base's DTED lists (the Terrain Status window lists them). `close` (90) closes the base, the imports and the edit tiles; only `MainWindow._reload_terrain` calls it.
- `heights_m` (100): vectorised. Edit tiles are asked first, then each import top-first, each only for the points still without a height; the base (which answers 0 m where it has nothing) fills the rest. A layer whose bounds miss the points' own box is skipped.
- `_top_height` (129), `has_coverage` (148), `height_m` (152), `post_spacing_m` (157): the scalar versions. An edit tile is read only when the point lies in its written box (see `written_info`). `has_coverage` is True where an import or an edit has a real height, else the base's answer.
- `fingerprint_items` (162): the base's items, then each import file's (path, size, mtime) tagged with its place in the list (order decides which wins), then each edit tile's name. Tile names are hashes of their content, so an undo gives back the same items and the mask cache finds the old tables.

### 2.3 What the bake and the line-of-sight code add (lines 181-305)

- `below_edits_grid(lats_1d, lons_1d)` (181): bilinear heights from the base and the imports only, what a bake starts from (spec 4.3 step 1).
- `edit_heights_m(lats, lons)` (194): heights from edit tiles only, NaN where no edit wrote a post. Tiles are found by `np.searchsorted` over sorted tile codes; only points inside the box around every written post and then inside their own tile's written box are read.
- `edit_spans(lat1, lon1, lat2, lon2)` (226): the parts (t0, t1) of a straight segment that lie in edited tiles, from one vectorised slab clip (`_slab`, 333) over all tile boxes. `crosses_written` (245) says whether a segment passes through any written box at all; `engine.first_edit_block` skips its 7 m pass when it does not.
- `written_boxes` (252) and `_written_all` (257): the written box of every tile (and of all of them), made on first need from `written_info`.
- `edit_block_maxima(key, block)` (269): one tile reduced to block x block post blocks, each giving its highest written post (block must divide 540); blocks with no written post are left out. Cached per (tile, block), because every horizon table asks for the same reductions. Used by `terrain_mask.edit_horizon_samples` for thin shapes far away (spec 4.4).

### 2.4 Module helpers (lines 306-377)

`written_info(raster)` (306) returns a tile's written box (widened by one post, so any point whose nearest post is written lies inside it) and its written row/column range, cached by file path; baked files are named by a hash of their content, so a reused file reuses the answer. The bake worker computes it, so the first touch of a new file (about 8 ms) stays off the GUI thread. `_slab` (333), `_tile_code` (353, `ti * 100000 + tj`), `_BoundsOf` (358), `_overlaps` (367) and `_inside` (372) are small vectorised helpers.

## 3. Error handling

None of the lookups raises for a point outside every layer: they fall to the base, which answers 0 m. A baked tile that cannot be read is the controller's concern (it keeps the previous terrain and reports the failure). `edit_block_maxima` assumes `block` divides 540; its only caller picks from the divisors.

## 4. Known limitations

- A tile's written box is one rectangle. A tile with edits in opposite corners gets a box covering most of it, so the short cuts help less there (results stay correct).
- The module-level `written_info` cache is never trimmed (entries are tiny).
- `LayeredTerrain` objects are never closed on replacement (that would close the shared base); their memory maps are freed when the last user lets go.

## 5. Verification

`tests/check_layered_terrain.py` (`LAYERED_TERRAIN_OK`): the `.flt` round trip, layer order (edits over imports over the base, the top import winning), voids falling through, scalar and vectorised reads agreeing, `post_spacing_m` naming the supplying layer, `fingerprint_items` carrying the import order, and `MainWindow._get_elevation_grid()` returning the plain `TerrainLibrary` with no layer on. `tests/check_terrain_edit_los.py` (`TERRAIN_EDIT_LOS_OK`): `edit_spans`, `edit_heights_m`, `edit_block_maxima` equal to the old whole-tile reduction, and a 600-path comparison of the fast straight-line check with a per-point reference. `tests/check_e2_timing.py` times the reads (see `PROGRESS_LOG.md`).

## 6. Pros and cons

The strengths of this layered-terrain design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `LayeredTerrain` has `TerrainLibrary`'s methods (`height_m`, `heights_m`, `post_spacing_m`, `fingerprint_items` and so on), so no caller needs to know which one it holds; and with no layers on, `MainWindow._get_elevation_grid()` still returns the plain library, so the old path is unchanged (checked by `tests/e2_regression_probe.py`).
- One layer rule everywhere: the highest layer with a real height wins and a void (NaN) falls through, so imports and edits cannot leave holes in the ground.
- `heights_m` (100) is vectorised and asks each layer only for the points still without a height, and a layer whose bounds miss the points' box is skipped, so a layered tick costs little more than a plain one when edits are far away.
- `edit_spans` and `crosses_written` (226, 245) let the straight-line check skip its 7 m pass when a path touches no written box, which is what keeps the layered detection tick cheap.
- Tiles are one worldwide 1/3 arc-second grid (540 posts square) and never share a post, so a lookup needs no seam rule.
- `fingerprint_items` tags each import with its place in the list and tile names are content hashes, so an undo gives back the same items and the mask cache finds the old tables.
- `edit_block_maxima` is cached per (tile, block), so every horizon table reuses the same reductions.

**Cons and limits**

- A tile's written box is one rectangle, so a tile with edits in opposite corners gets a box covering most of it and the short cuts help less there (results stay correct).
- The module-level `written_info` cache is never trimmed (its entries are tiny).
- `LayeredTerrain` objects are never closed on replacement, because that would close the shared base; their memory maps are freed when the last user lets go.
- `edit_block_maxima` assumes `block` divides 540 and has no check; its only caller picks from the divisors.
- Edits on a DTED-edge or void tile still pay osgEarth's first read in the viewer, about 0.2 to 0.9 s (E2 Task 11 deferred minor).
- `edit_block_maxima` reaches into `HeightRaster`'s private `_clean` and `_open`, and returns its cached arrays themselves, so a caller that changed one would change every later answer (E2 Task 1 deferred minor).
