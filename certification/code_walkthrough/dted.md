# Code Walkthrough: `fgcore/los/dted.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 297 (215 when first written; E3 added 82, see section 4)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note, which applies to this file as to the rest of `fgcore/los/`.

## 1. Purpose and Role

Since session 111 this module is the terrain source for every line-of-sight calculation (`engine.py`'s `AzElMask` and `check_access_straight_line`, and through them detection, RWR, EO/IR, Coverage and Chains). It reads DTED Level 0/1/2 files (MIL-PRF-89020B) with plain numpy, and `TerrainLibrary` combines any number of them, plus the older `ElevationGrid` `.npz` patch, behind the same two calls `ElevationGrid` already had: `has_coverage(lat, lon)` and `height_m(lat, lon)`. No caller changed; `MainWindow._get_elevation_grid()` now builds a `TerrainLibrary` instead of an `ElevationGrid`.

## 2. Walkthrough

### 2.1 Module constants

- **What they do:** `DTED_SUFFIXES` lists the accepted extensions. `DEFAULT_DTED_FOLDER` is `<project root>/terrain_data/dted`, a git-ignored folder (a state of Level 2 tiles is about 1 GB). `_DATA_OFFSET = 3428` is where data records start (80-byte UHL + 648-byte DSI + 2700-byte ACC). `_VOID = -32767` is DTED's no-data value.
- **Observations:** `DEFAULT_DTED_FOLDER` is derived from the source file's location, so the data must sit beside the code it ships with; a deployment that installs code and data separately would need a setting. Not needed today (one machine, one project folder).

### 2.2 `_parse_dms()`

- **What it does:** Converts a UHL `DDDMMSSH` field to signed degrees; `S`/`W` hemispheres give negative values.
- **Observations:** Correct for the fixed-width UHL format. A malformed field raises `ValueError`, which `TerrainLibrary` catches per file.

### 2.3 `DtedTile.__init__()`

- **What it does:** Reads the 80-byte UHL, rejects files not starting `UHL1`, and takes origin (south-west corner), post spacing (tenths of an arc-second) and column/row counts from the fixed byte offsets the format defines (4-11, 12-19, 20-23, 24-27, 47-50, 51-54). Derives the north-east post position. Does not open the data.
- **Observations:** Offsets checked against MIL-PRF-89020B's UHL layout. Verified independently: 2,400 random points across 8 real Karnataka tiles read identically to GDAL's DTED driver (`verify_dted_reader_b1.py`).

### 2.4 `DtedTile._open()` / `close()`

- **What it does:** Memory-maps the data records as a `(cols, 6 + rows)` array of big-endian `uint16`: four header words, the posts, two checksum words, i.e. exactly one 12 + 2·rows byte record per column. `close()` drops the map.
- **Why:** A Level 2 tile is 26 MB; mapping means only touched pages are read, so 39 open tiles cost little memory. `close()` exists because Windows refuses to replace a mapped file, which Import DTED does.
- **Observations:** Record checksums are not verified. A corrupted post would read as a wrong height rather than raising. Acceptable for a simulation input, but a finding if this terrain path ever becomes certification-relevant.

### 2.5 `DtedTile.height_m()`

- **What it does:** Nearest post by rounding the fractional column/row, clamped to the tile; decodes signed-magnitude (top bit sign, 15-bit magnitude); a void post returns 0.0 m.
- **Observations:** Nearest-post matches `ElevationGrid`'s existing behaviour. Void-as-sea-level is consistent with FlightCore's no-terrain convention, but it means a void inland reads as 0 m rather than "no data". Copernicus-derived tiles contain no voids, so this only matters for imported data.

### 2.6 `TerrainLibrary`

- **What it does:** Recursively scans folders for DTED files, indexing each valid tile by the whole-degree cell of its origin; on a collision the finer spacing wins. Invalid files go to `skipped` with a reason instead of raising. `has_coverage`/`height_m` ask the tile for `floor(lat), floor(lon)` first, then the fallback grids, then answer False / 0.0.
- **Observations:** A point exactly on a whole-degree line is served by the tile to its north/east, whose edge row/column holds the same post as the neighbour's (DTED tiles share edges), so the answer doesn't depend on which tile serves it. Performance: building an `AzElMask` at Udupi took 0.21 s, the same as the old Delhi grid (`verify_los_karnataka_b3.py`).

### 2.7 `level_name()` and `import_dted_files()`

- **What they do:** `level_name` maps 1"/3"/30" latitude spacing to Level 2/1/0. `import_dted_files` validates each file by parsing its header, copies it to `imported/<lon>/<lat>.<ext>` named from the header (not the source name), via a `.part` file and `os.replace`, and returns written and skipped lists.
- **Observations:** Renaming from the header means two different files for the same tile and level overwrite each other; the last import wins. That's the intended "replace" behaviour, stated in the docstring.

## 3. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2.

**Pros**

- `DtedTile` reads DTED Level 0, 1 and 2 with plain numpy and no GDAL or rasterio, so it works offline and needs no extra install. 2,400 random points across 8 real Karnataka tiles read identically to GDAL's DTED driver (`verify_dted_reader_b1.py`).
- Tiles are memory-mapped (`DtedTile._open`), so only the pages touched are read and 39 open Level 2 tiles (26 MB each) cost little memory.
- `TerrainLibrary` hides any number of tiles and the older `.npz` patch behind the same `has_coverage` and `height_m` calls, so no caller had to change. When tiles overlap, the finer spacing wins.
- An invalid file goes to `skipped` with a reason instead of raising, so one bad tile does not stop the library loading.
- `import_dted_files` validates the header, names the copy from the header, and writes through a `.part` file and `os.replace`, so an interrupted import does not leave a half-written tile. `close()` releases the map first because Windows will not replace a mapped file.
- The vectorised `heights_m` (E3) groups points by tile cell with one stable `argsort` so each tile's map is read once per call, and it is held equal to the scalar `height_m` by `tests/check_terrain_mask.py`. `fingerprint_items()` is read once per library, so a mask request every tick does not re-stat the files.
- Building an `AzElMask` at Udupi took 0.21 s, the same as the old Delhi grid (`verify_los_karnataka_b3.py`).

**Cons and limits**

- Record checksums are not verified, so a corrupted post reads as a wrong height instead of raising an error. This is fine for a simulation input, but would matter if the terrain path became certification-relevant.
- A void post reads as 0 m (sea level), not "no data", so a void inland is flat sea level. Copernicus-derived tiles have no voids, so this only affects imported data. It also applies to the horizon tables.
- `height_m` and `heights_m` take the nearest post with no interpolation, so the height used can come from a point up to half a post spacing away. Only `grid_heights`, which the E2 bake uses, is bilinear.
- `DEFAULT_DTED_FOLDER` is derived from the source file's location, so the data folder must sit beside the code, and a deployment that installs code and data separately needs a setting.
- Two different files for the same tile and level overwrite each other on import, and the last import wins. This is intended, but a user can lose the earlier file without a warning.
- A Level 2 state is about 1 GB of git-ignored data under `terrain_data/dted`, so the terrain must be copied across machines separately from the code.
- There are no requirement IDs for `fgcore/los/` (the INDEX scope gap).

## 4. Summary of findings

1. No record checksum verification (§2.4).
2. Void posts read as sea level, not "no data" (§2.5).
3. No requirement IDs, as for all of `fgcore/los/` (INDEX scope gap).

## 5. E3 update (terrain and body masking): vectorised reads for the horizon tables

A horizon table needs 720 bearings x several hundred ranges of heights, so E3 added vectorised access (all new code is in `dted.py` lines 109-251):

- **`DtedTile.heights_m(lats, lons)`** (line 109): the same nearest post as `height_m` (numpy `rint` rounds halves to even like Python's `round`), the same edge clamp and sign/void decoding (`-(raw & 0x7FFF)` when the top bit is set, void to 0.0), read from the memory map with fancy indexing, for points already known to be inside this tile.
- **`DtedTile.post_spacing_m`** (line 120): `spacing_deg x 111,320` m, the step a horizon table uses near an emitter on this tile.
- **`TerrainLibrary.heights_m(lats, lons)`** (line 191): the same rule per point as `height_m` (finest tile by whole-degree cell, then the fallback grids, then 0 m). Points are grouped by cell with one stable `argsort` of the key `(floor lat + 90) * 400 + floor lon + 180`, so each tile's map is read once per call; a point must also lie inside the tile's own bounds; points no tile serves go to each grid in turn (`covers_many`, `heights_m`). Returns an array of the input's shape.
- **`TerrainLibrary.post_spacing_m(lat, lon)`** (line 229): the covering tile's spacing, else the first grid's, else `None` (the table builder then uses 90 m).
- **`TerrainLibrary.fingerprint_items()`** (line 240): `(path, size, mtime_ns)` of every tile and grid file, sorted (a file that cannot be read gives `(path, -1, -1)`); what `mask_cache.terrain_fingerprint` hashes so imported or replaced terrain rebuilds every table. Read once per library and kept (`_fingerprint`), because a mask request can come every tick; `MainWindow._reload_terrain` makes a new library after an import, so a changed file is seen then.
- **Observations:** the vectorised result is held equal to the scalar `height_m` by `tests/check_terrain_mask.py` (`check_vectorised_heights_match_scalar`). The earlier findings (no record checksum check, voids read as sea level) are unchanged and now also apply to the tables.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 task 1. `TerrainLibrary.grid_heights(lats_1d, lons_1d)` and `DtedTile.grid_heights` give bilinear heights on a latitude x longitude grid; the bake starts from them (`LayeredTerrain.below_edits_grid`).

- `DtedTile.grid_heights` reads one contiguous block of the memory map, decodes sign and voids as `height_m` does (a void reads 0 m), and blends separably: the two rows around each latitude, then the two columns around each longitude.
- `TerrainLibrary.grid_heights` follows `height_m`'s rule: the DTED tile of each whole-degree cell, else the first grid that covers the point, else 0 m. `ElevationGrid.grid_heights` (`elevation_grid.py`, 6 lines) uses nearest pixel through `heights_m`, since the bundled grid is a small validation patch.
- **Checks.** `tests/check_layered_terrain.py::check_library_grid` compares `grid_heights` with `height_m` at DTED posts.
