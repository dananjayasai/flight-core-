# Code Walkthrough: `viewer3d/src/terrain_tiles.h`, `terrain_tiles.cpp` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 169 (`wc -l`: header 29, source 140)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 3.3 and 8. The viewer's reader for FlightCore's height files. A baked edit tile and an import are the same format (raw little-endian float32 rows north to south in a `.flt`, a GDAL EHdr `.hdr`, -32768 for a void). `HeightTile` holds one in memory and answers heights exactly as Python's `HeightRaster` does, so the viewer draws the ground the line-of-sight checks read. No window or GPU is needed, so the Catch2 tests link it directly (it is part of `fc3dcore`).

**Inputs and outputs.** `loadHeightTile(path, out, error)` takes the `.flt` path (the `.hdr` is found beside it) and fills a `HeightTile`: `rows`, `cols`, `west`/`north` (the centre of the upper-left post), `lonStep`/`latStep` and `heights` (NaN where the file has the NODATA value). `east()` and `south()` give the outer posts.

## 2. Walkthrough

- `HeightTile::nearest(lat, lon)`: the nearest-post height, with half a post of margin on every side so abutting files leave no gap (the rule `HeightRaster` uses); NaN outside or at a void.
- `HeightTile::bilinear(lat, lon)`: bilinear between the four posts around the point with `HeightRaster.grid_heights`' void rule: a void corner that carries weight makes the answer fall back to the nearest post (NaN if that is void too). The nearer corner on each axis is chosen with Python's rule (a tie goes to the later post), so C++ and Python agree at a post-centred point.
- `loadHeightTile`: checks the `.flt` first (so a missing file's error names the `.flt`), reads the `.hdr` as `KEY value` lines (key upper-cased, the same reading as `height_raster.read_header`), requires `NROWS`, `NCOLS`, `ULXMAP`, `ULYMAP`, `XDIM`, `YDIM`, 32-bit float and little-endian, checks that the file size is exactly rows x cols x 4, then reads the heights and turns the NODATA value into NaN.

## 3. Error handling

`loadHeightTile` returns false and an `error` string naming the file and the problem: "cannot open the height file", "cannot open the header", "header lacks <key>", "not 32-bit float heights", "not little-endian", "a header number is not a number", "bad rows, columns or post spacing", "file size N bytes, expected M" or "read failed". `TerrainLayers::apply` logs it and skips the file; the rest of the message still applies.

## 4. Known limitations

- The whole tile is read into memory (a baked edit tile is 540 x 540 posts, 1.2 MB; an import is read by GDAL, not through this class).
- Only the EHdr subset FlightCore writes is understood; this is not a general GDAL header reader.

## 5. Verification

`viewer3d/tests/test_terrain_tiles.cpp` (three Catch2 cases): a baked tile reads as Python reads it (200 samples from `tests/data/e2_fixture.json`, within 0.1 m), an import reads as Python reads it with its void square, and broken height files are refused with a reason. The fixture is made by `tests/make_e2_fixture.py`. The viewer self-test lines `terrain_heights` and `terrain_edges` check the drawn globe against the same data.
