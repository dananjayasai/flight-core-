# Code Walkthrough: `fgcore/los/elevation_grid.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 91 (71 when first written; E3 added 20, see the end of this record)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`ElevationGrid` is the runtime terrain-height data source every other LOS module (`engine.py` most directly) depends on to answer "what's the ground height here" and "is this point inside real data at all." Its own header docstring explains a real, load-bearing environment constraint behind its design: it loads a plain NumPy `.npz` grid exported *offline* by a separate tool (`fgcore/los/terrain_prep/export_elevation_grid.py`), specifically so the main application never needs `rasterio` as a runtime dependency — `rasterio` has no Windows wheel for FlightCore's own Python version, so it can only ever be a dependency of the separate, offline terrain-prep environment, never of the shipped app. This module exists to let the main app consume an already-exported grid using "ordinary numpy, no GDAL/rasterio required," while the heavier GIS tooling stays confined to a build-time step.

## 2. Walkthrough

### 2.1 `DEFAULT_ELEVATION_GRID_PATH`

- **What it does:** Points at `fgcore/los/data/delhi_elevation.npz` — described as "the only elevation data that exists today - the small Delhi validation patch."
- **Why it's built this way:** The comment is explicit that a future full-India build would add more grids (or one larger one) "rather than changing how any of this module works" — i.e., this module's design is already meant to scale to more/larger coverage without modification, and the current single-small-patch state is a data-availability limitation, not an architectural one.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns with the module's own design; the very real, very narrow current data coverage (one small validation patch) is a significant practical limitation on everything built on top of this module (every LOS check outside that patch falls back to whatever no-coverage behavior the calling module implements — reviewed per-caller in `engine.md`), but that limitation is correctly attributed to data availability, not to a defect in this loader.

### 2.2 `ElevationGrid.__init__()`

- **What it does:** Loads the `.npz` file, extracting a `heights` 2D array and a 6-element affine `transform` (`a,b,c,d,e,f`) mapping `(col, row) -> (lon, lat)` via `lon = a*col + b*row + c`, `lat = d*col + e*row + f`. Computes and stores the transform's determinant (`a*e - b*d`), raising `ValueError` immediately if it's exactly zero (a degenerate transform). Computes the grid's real-data bounding box in lon/lat by transforming all **four** corner pixels `(0,0), (0,cols), (rows,0), (rows,cols)` and taking the min/max of each axis — not just two opposite corners.
- **Why it's built this way:** The module's own header comment explains the forward transform direction (`(col,row) -> (lon,lat)`) is what's stored in the file, but this module actually needs the *inverse* (`(lat,lon) -> (row,col)`, used in `_row_col`, §2.4) — requiring a 2×2 linear system inversion, "ordinary numpy, no GDAL/rasterio required to use an already-exported grid, only to build one." The four-corner bounding-box computation is explicitly justified as being "correct even for a transform with a rotation/shear term, not just the common north-up case" — i.e., it is deliberately more general than the common-case shortcut (taking just two diagonal corners) would be, at negligible extra cost.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The degenerate-transform check (`det == 0`, raising `ValueError`) is appropriate — a zero-determinant affine transform genuinely cannot be inverted, and raising immediately at load time (rather than failing later, less clearly, inside `_row_col`'s own division) surfaces a malformed input file as early and clearly as possible, consistent with `CODING_STANDARD.md` §6's general principle that exceptions belong at real failure boundaries (a malformed input file is a legitimate "this data is unusable" condition, distinct from an in-band computational result). The four-corner bounding box computation is correct general-case geometry; no defect found.

### 2.3 `has_coverage()`

- **What it does:** Returns `True` if `(lat, lon)` falls within the grid's precomputed min/max lon/lat bounding box.
- **Why it's built this way:** The docstring is explicit that "callers must check this before trusting `height_m`'s result for anything beyond a rough edge-clamped guess" — i.e., this function exists specifically to let a caller distinguish "this is real data" from "this is a clamped fallback," a distinction every caller of `height_m` reviewed elsewhere in this pass (`engine.py`'s `AzElMask`, `check_access_straight_line`) does in fact check first, consistent with this documented contract.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** A rectangular bounding-box check is a coarse approximation of "real data exists here" for a transform with any rotation/shear component (the true data footprint for a rotated grid is a parallelogram, not an axis-aligned rectangle, so a point inside the rectangle's bounding box but outside the actual rotated data region would incorrectly report `has_coverage() == True`) — for the Delhi patch, which is presumably a conventional north-up grid with no meaningful rotation, this is not a practical issue, but it is a latent simplification worth noting if a future, differently-projected grid were ever used (see §5).

### 2.4 `_row_col()`

- **What it does:** Inverts the affine transform to go from `(lat, lon)` to `(row, col)`, solving the 2×2 linear system via Cramer's-rule-style division by the precomputed determinant, then clamps the result to `[0, shape-1]` on each axis via `np.clip(round(...), ...)`.
- **Why it's built this way:** This is the actual matrix inversion the module's header comment refers to — implemented directly with the precomputed `a,b,c,d,e,f,det` rather than via a general-purpose linear-algebra library call, since a 2×2 system has a simple, direct closed-form solution not worth a heavier dependency for.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The clamping to `[0, shape-1]` here is what produces `height_m`'s own documented "silently clamps to the grid's own edge" behavior for an out-of-coverage point (§2.5) — this function is where that clamping actually happens, and it is unconditional (it runs regardless of whether `has_coverage()` would return `True` or `False` for the same point), which is exactly why `has_coverage()` must be checked independently by any caller that needs to distinguish a real sample from a clamped guess.

### 2.5 `height_m()`

- **What it does:** Converts `(lat, lon)` to `(row, col)` via §2.4 and returns `float(self._heights[row_i, col_i])` — nearest-neighbor height lookup, no interpolation.
- **Why it's built this way:** The docstring is explicit that this "silently clamps to the grid's own edge for a point outside `has_coverage()`... rather than raising," and explicitly cross-references `build_quantized_mesh.py`'s own terrain-tile mesh as already using the identical edge-clamp convention "for the same reason" — i.e., this is a deliberately consistent choice across the project's terrain-handling code, not an isolated one.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** Nearest-neighbor (rather than bilinear) interpolation is a reasonable, simple choice for a terrain grid used in a line-of-sight obstruction check, where a coarse height estimate along a sampled ray is generally sufficient and a stepped (rather than smoothly-varying) height profile is a minor, bounded source of error relative to the grid's own native resolution — not flagged as a concern by this reviewer given the application. The silent-edge-clamp behavior, combined with `has_coverage()` being a *separate* call a caller must remember to make, is a real, if well-documented, sharp edge: a caller that forgets to check `has_coverage()` first will get a plausible-looking but potentially badly wrong height value with no error or warning at all. This walkthrough found that every current caller (`engine.py`'s functions) does check `has_coverage()` correctly before trusting `height_m`, but the API itself provides no structural protection against a future caller skipping that check (see §5).

## 3. Standards Conformance

`CODING_STANDARD.md`'s explicit scope is the three originally-named files; this module is part of the un-tabled `fgcore/los/` directory (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed, including the `str | Path` constructor parameter type.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** The class itself is stateful by necessity (it holds a loaded array and derived transform parameters as instance state, set once at construction and never mutated afterward) — this is immutable-after-construction state, not the kind of ongoing mutable state §4 is concerned with; `has_coverage`/`height_m`/`_row_col` are all effectively pure functions of their own parameters plus this fixed, load-time-only instance state.
- **§5 (No non-deterministic ordering / no clock reads):** Followed — no ordering dependence, no clock reads.
- **§6 (Exceptions for I/O failure only):** Followed — the one exception in the file (`ValueError` for a degenerate transform) is a genuine data-validity failure at load time, not an in-band computational-result signal.
- **§7 (Bounded complexity):** Followed — every method is short.
- **§8 (Named constants, cited source):** Not directly applicable — the module has no bare numeric magic constants; the affine-transform coefficients are data loaded from the `.npz` file, not hardcoded.
- **§9 (External property paths):** Not applicable (no FlightGear property interface).

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- The loader reads an exported `.npz` with plain numpy, so the app needs no `rasterio` or GDAL at runtime (`rasterio` has no Windows wheel for this project's Python). The heavy GIS work stays in the offline terrain-prep step.
- The affine transform is inverted directly with a precomputed determinant (`_row_col`), so there is no linear-algebra dependency, and a zero determinant raises `ValueError` at load time, so a bad file fails early and clearly.
- The bounding box comes from all four corner pixels, so it always encloses the whole grid, even one with rotation or shear (though it can then over-report coverage, see the cons).
- The module keeps the same two calls (`has_coverage`, `height_m`) that `TerrainLibrary` also offers, so `engine.py` works with either source. The E3 `covers_many` and `heights_m` do the same job for whole arrays, in one numpy pass for the horizon tables.
- An instance is read-only after construction, so it is safe to share between the tick and the mask builders.

**Cons and limits**

- `height_m` silently clamps an out-of-coverage point to the grid edge and returns a plausible but wrong height. Correctness depends on the caller checking `has_coverage()` first. Every current caller does, but the API does not enforce it.
- `has_coverage` is an axis-aligned rectangle, so for a rotated or sheared grid it would report coverage in corners that hold no data. The Delhi patch is presumably north-up, so this has no effect today.
- Height is the nearest pixel with no interpolation, also in `grid_heights` (used by the E2 bake), so a ray sees stepped terrain at the grid's own resolution.
- The only bundled data is the small Delhi validation patch (`DEFAULT_ELEVATION_GRID_PATH`), so most real LOS checks outside it depend on the DTED `TerrainLibrary` or fall back to the caller's no-coverage behaviour.
- `np.load` reads the whole grid into memory, so a very large export would cost memory (the DTED path memory-maps instead). The bundled patch is small, so this has no effect today.
- There are no `PSAC.md` entries or requirement IDs for this module.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** No `PSAC.md` §1.1 entry and no requirement IDs exist for this module.
- **API sharp edge (disclosed in comments, not structurally enforced):** `height_m()` silently returns a clamped, potentially misleading value for any point outside real coverage, with no way for a caller to detect this from the return value alone — correctness depends entirely on the caller remembering to call `has_coverage()` first, which every current caller in this codebase does correctly, but which the API itself does not enforce (e.g., via an optional strict mode that raises, or a return type that distinguishes real-vs-clamped).
- **Minor latent simplification:** `has_coverage()`'s rectangular bounding-box check is only exactly correct for an axis-aligned (non-rotated) grid; the current Delhi patch is presumably axis-aligned, so this is not a practical issue today, but would need re-examination if a rotated/sheared grid were ever introduced.
- No arithmetic defects were found in the affine-transform inversion; the 2×2 linear-system solution and the four-corner bounding-box computation were both independently checked and found correct.

## E3 update (terrain and body masking)

`ElevationGrid` gained what `TerrainLibrary.heights_m` and the horizon-table builder need (`elevation_grid.py` lines 30-91):

- `self.path` (line 30): the `.npz` path, used by `fingerprint_items`.
- **`covers_many(lats, lons)`** (line 75): vectorised `has_coverage`, a bounds test on the four edges.
- **`heights_m(lats, lons)`** (line 79): vectorised `height_m`: the same affine inverse (`col = (e (lon - c) - b (lat - f)) / det`, `row = (a (lat - f) - d (lon - c)) / det`), nearest pixel by `rint`, clipped to the grid, so out-of-coverage points still clamp (callers use `covers_many` first, as with the scalar function).
- **`post_spacing_m(lat, lon)`** (line 89): the larger of the two axis step lengths (`hypot(a, d)`, `hypot(b, e)`) times 111,320 m.
