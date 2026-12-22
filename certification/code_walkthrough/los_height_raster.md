# Code Walkthrough: `fgcore/los/height_raster.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 157 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 3.3. One file format carries every height that is not DTED: an import (the converter's output) and a baked edit tile are both a raw little-endian float32 `.flt` (rows north to south), a GDAL EHdr `.hdr` and a WGS84 `.prj`. Python (`HeightRaster`), GDAL (the viewer's import layers) and the viewer's own C++ reader (`terrain_tiles.cpp`) all read these same files, so the line-of-sight checks and the picture see the same ground. Void is -32768; heights are metres above mean sea level.

**Inputs and outputs.** `write_height_raster` takes a 2-D height array (NaN = void) plus the longitude/latitude of post (0, 0) and the step in degrees, and writes three files. `HeightRaster` takes a `.flt` path and answers heights for latitude/longitude arrays (NaN for a void or an uncovered point).

Post convention: post (row, col) sits at lon = west + col x step, lat = north - row x step, the centre of GDAL's pixel (EHdr's `ULXMAP`/`ULYMAP` name the centre of the upper-left pixel). A point counts as covered within half a step of the outer posts, so files that abut leave no gap.

## 2. Walkthrough

### 2.1 `VOID` (line 19) and `read_header(hdr_path)` (line 25)

`VOID = -32768.0`. `read_header` parses the `.hdr` text into an upper-cased dict and raises `ValueError` when `NROWS`, `NCOLS`, `ULXMAP`, `ULYMAP`, `XDIM` or `YDIM` is missing or the pixel type is not 32-bit little-endian float.

### 2.2 `write_height_raster(path, heights, west, north, step)` (line 43)

Writes the `.hdr` and `.prj` and the raw rows through temporary names and `os.replace`; the `.flt` is renamed last, so a reader that finds the `.flt` always finds its header too. NaN is stored as -32768.

### 2.3 `HeightRaster` (line 61)

- `__init__` reads the header, works out the bounds (west, east, south, north of the outer posts) and the steps, and raises `ValueError` when the `.flt` is not exactly rows x cols x 4 bytes long.
- `_open` (80) opens a `numpy.memmap` on first read, so a big import costs memory only for the pages it touches. `close` (86) drops the map (Windows refuses to delete a mapped file); the next read reopens it.
- `post_spacing_m` (91, a property): the coarser step in metres (degrees x 111,320), as `DtedTile` reports it.
- `covers_many` (95): True when `west - h <= lon < east + h` and `south - h < lat <= north + h` (h = half a step), so two files that abut share no point.
- `_clean` (101): float64 copy with the void value and any non-finite value as NaN.
- `heights_m` (107): nearest-post heights, as DTED answers; NaN for voids and uncovered points.
- `grid_heights` (119): bilinear heights on a latitude x longitude grid, reading one contiguous block of posts. A void corner post is replaced by the nearest post's value (NaN if that is void too) so a void never bleeds into its neighbours. The bake uses it so 30 m data leaves no stair steps in a 10 m tile.

## 3. Error handling

A bad or missing header raises `ValueError` (naming the missing key or the wrong pixel type); a missing `.flt` surfaces as `OSError` from the size check, a wrong size as `ValueError`. A write that fails part-way leaves the old files untouched and raises `OSError`; callers (`bake_edits`, `finish_import`) treat that as a failed bake or import.

## 4. Known limitations

- Only 32-bit little-endian float is read; there is no other pixel type.
- `heights_m` is nearest-post: between two posts it does not interpolate (only `grid_heights` does).
- The memory map stays open until `close`; on Windows a mapped file cannot be deleted, which is why the controller has a `delete_later` list.

## 5. Verification

`tests/check_layered_terrain.py` (`LAYERED_TERRAIN_OK`) writes and reads rasters, voids and the half-step edge; `tests/check_terrain_import.py` (`TERRAIN_IMPORT_OK`) reads converter output through it; `viewer3d/tests/test_terrain_tiles.cpp` checks the C++ reader against the same fixture files (`tests/data/e2_fixture/*`, made by `tests/make_e2_fixture.py`).
