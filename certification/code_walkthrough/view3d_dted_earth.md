# Code Walkthrough: DTED index and the osgEarth globe (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 25 (`viewer3d/src/dted_index.h`) + 91 (`dted_index.cpp`) + 28 (`earth.h`) + 108 (`earth.cpp`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

These two units build the ground the rest of the viewer sits on, with no network. `dted_index` finds FlightCore's DTED terrain files and joins them into one GDAL virtual mosaic (a VRT file). `earth` makes the osgEarth `Map` and `MapNode` (the globe): the VRT as one elevation layer, FlightCore's local XYZ tile folders as the imagery, and a height query that reads the elevation data directly. `dted_index` is in `fc3dcore` and is unit-tested; `earth` is in the `fc3d` program. See [view3d_overview.md](view3d_overview.md) for the offline guarantees.

## 2. Walkthrough

### 2.1 `dted_index.cpp`

**`dtedLevel(file)`** (file-local). Lower-cases the extension and returns 2 for `.dt2`, 1 for `.dt1`, 0 for `.dt0`, and -1 for anything else.

**`findDtedFiles(root)`.** Returns the DTED files under `root` at any depth, each laid out as `<lon folder>/<lat file>`: `terrain_data/dted/e077/n12.dt2` and also what File > Import DTED writes, `imported/e077/n12.dt2` (final review fix I2: the old scan read only `root/<dir>/<file>`, so imported tiles never appeared in 3D). If `root` is not a directory it returns an empty list. It walks the tree with a `recursive_directory_iterator` (`skip_permission_denied`), stepped by hand with `increment(ec)` so an unreadable folder stops the walk with a `spdlog::warn` instead of throwing; non-DTED and non-regular files are skipped. Candidates are sorted by path, then for each cell key `"<parent folder name>/<stem>"` (e.g. `e077/n12`) a file replaces the kept one only if its level is strictly finer (dt2 over dt1 over dt0). That matches `TerrainLibrary` exactly: it walks `sorted(folder.rglob("*"))` and replaces a tile only on a strictly smaller post spacing, so on an equal level the first path in sorted order stays. The result is sorted by path.

**`buildDtedVrt(files, vrt, error)`.** With no files it sets "no DTED files" and returns false. Otherwise: `GDALAllRegister()`, copies the paths to C strings, builds GDAL options `-resolution highest` (DTED levels can differ per cell; keep the finest), creates the output folder, calls `GDALBuildVRT` and frees the options. A null dataset or a usage error sets "GDALBuildVRT failed for <path>" and returns false. `GDALClose` writes the `.vrt` file. The VRT holds paths to the original `.dtN` files; it copies no elevation data.

### 2.2 `earth.cpp`

**Layer names** (`kBasemapLayer = "fc3d-basemap"`, `kLabelsLayer = "fc3d-labels"`). `setImagery` finds and replaces its layers by these names, and the self-test asserts on `fc3d-basemap`.

**`buildEarth(dtedDir, tempDir)`.** Makes an `osgEarth::Map` (geocentric by default) with no cache. If `findDtedFiles` is empty it logs "terrain is flat at sea level" and goes on. Otherwise it builds `<tempDir>/dted.vrt` and, on success, adds a `GDALElevationLayer` named `fc3d-dted` whose URL is that VRT, then checks the layer's `Status` and logs either the error or "DTED: N files ... via <vrt>". A failed VRT build is logged as an error and the globe is flat. It returns a new `MapNode` on the map. No network layer of any kind is added.

**`findLayer(map, name)`** (file-local). `map->getLayerByName(name)`.

**`makeTileLayer(name, dir, extension, minLevel)`** (file-local). A local `XYZImageLayer` reading `dir/{z}/{x}/{y}.<extension>`, with spherical-Mercator profile, `minLevel` as given and `maxDataLevel` 12. FlightCore's tile caches hold zoom 4 to 12, so deeper zoom levels are upsampled from level 12 rather than requested. The URL is a plain local path, so osgEarth reads files, not HTTP.

**`setImagery(mapNode, basemapDir, labelsDir)`.** Replaces the imagery layers. It normalises both paths with `lexically_normal().generic_string()` because `App::init` passes backslashes and scene messages pass forward slashes. If both match the last call (kept in function-level statics) and either the basemap layer exists, or the last call found no tiles on this same map (`lastHadNoTiles`, `lastMap`; final review fix M7: before, a missing tile folder redid the layer removal and logged "no map tiles" on every scene message), it returns at once. Otherwise it removes both named layers, stores the new folders, and: if `basemapDir` is empty or not a directory it logs "no map tiles ... plain globe" and stops (the globe stays grey with lit relief); else adds the basemap layer as `.jpg` tiles from zoom 4 and logs it. A non-empty, existing `labelsDir` adds a second layer of transparent `.png` tiles from zoom 8.

**`terrainHeight(mapNode, lat, lon, out)`.** Gets the map's `ElevationPool`, makes a working set and a `GeoPoint` (lon, lat, 0 m absolute), and calls `getSample`. If the sample has no data it returns false; otherwise `out` is the elevation in metres. It reads the elevation data, not drawn tiles, so it is exact (to the DTED post spacing) and does not depend on what has loaded on screen. The self-test uses it for the terrain check and to frame the scene.

## 3. Known limitations

- `setImagery` stores its last folders in function-level statics, so the memory is shared by every `MapNode` in the process. One `MapNode` exists per process today.
- `lexically_normal` keeps a trailing slash, so `"x/"` and `"x"` compare unequal and cause one extra layer reload. Harmless.
- `buildDtedVrt`'s success path is not covered by a Catch2 test (the test covers only the empty-list failure). It is covered end to end by the self-test's `terrain` line, which needs real DTED files.
- The VRT is rebuilt on every start into `<temp>/fc3d-<process id>/dted.vrt` (one folder per viewer, so two viewers never write the same file; final review fix M4); `exitProcess` deletes the folder as a best effort, and a file GDAL still holds open on Windows stays behind.
- Files not named like a DTED file (`.dt0`, `.dt1`, `.dt2`) are ignored silently; only a folder-read error is logged. The cell key is the file's parent folder name plus its stem, so two differently named folders both called `e077` in different parents share a cell, as they do in `TerrainLibrary` only if their tiles cover the same cell.
- If a DTED layer's `Status` is an error, it is logged and the layer stays in the map; the globe then has no usable elevation from that layer.

## 4. Verification

- `tests/test_dted_index.cpp`: "findDtedFiles keeps the finest level per cell" (a dt2 beats a dt1 in the same cell, `readme.txt` ignored, three files in sorted order), "findDtedFiles finds imported tiles one folder deeper" (an `imported/e077/n12.dt2` is found, a deeper dt2 beats the bundled dt1 of the same cell, and with equal levels `a/e078/n12.dt1` wins over `b/e078/n12.dt1` by sorted path), "findDtedFiles on a missing folder is empty", "buildDtedVrt with no files fails with a reason".
- Self-test `terrain` line: DTED must give Nandi Hills (13.3702, 77.6835) above 1,000 m and more than 200 m above Bengaluru (12.95, 77.67), and the Arabian Sea point (12.90, 74.50) below 50 m when it has data (Task 1 run: "Nandi 1441 m, Bengaluru 888 m, sea 0 m"). That proves the VRT and elevation layer.
- Self-test `imagery` line: asserts `getLayerByName("fc3d-basemap")` exists and its `Status` is not an error, and that the rendered frame is not one flat colour (brightness standard deviation above 10 of 255). Task 1's report shows `FAIL imagery layer fc3d-basemap missing` when `--data-root` has no tile cache.
- Offline evidence is in the overview (no firewall test was run).

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `findDtedFiles` walks the tree at any depth and keeps the finest level per cell with the same tie rule as `TerrainLibrary`, so the 3D globe and the line-of-sight checks pick the same terrain tile; imported tiles show up in 3D without extra wiring.
- The elevation layer is a GDAL VRT (`buildDtedVrt`) that holds only paths to the original `.dtN` files, so no elevation data is copied and the build is quick.
- No network layer of any kind is added in `buildEarth`; imagery is local XYZ folders read as plain paths, so the globe works fully offline.
- `terrainHeight` asks the elevation pool, which reads the DTED data itself, not the drawn tiles, so a height does not depend on how much detail has loaded on screen.
- `MosaicElevationLayer` fills a whole tile from one `RasterIO` call, which cut release-to-new-ground in 3D from about 950 ms to 56 and 88 ms (target 500 ms), and the self-test requires it to match osgEarth's own read within 1 mm.
- `setImagery` skips the work when the folders are unchanged (including the no-tiles case, fix M7), so repeated scene messages do not reload layers or flood the log.
- A missing DTED folder or a failed VRT build is logged and leaves a flat globe instead of stopping the viewer.

**Cons and limits**

- `setImagery` keeps its last folders in function-level statics shared by every `MapNode` in the process; that is safe only because one `MapNode` exists per process today.
- `buildDtedVrt`'s success path has no Catch2 test (only the empty-list failure does); it is covered only by the self-test `terrain` line, which needs real DTED files.
- The fast `MosaicElevationLayer` read covers only void-free interior tiles; edits on DTED-edge or void tiles still wait 0.2 to 0.9 s for osgEarth's own read (a `ponytail:` comment records this).
- The VRT is rebuilt on every start, and on Windows a file GDAL still holds open can stay behind after `exitProcess` deletes the temp folder.
- Files not named `.dt0`, `.dt1` or `.dt2` are skipped silently, and if the DTED layer reports an error status it stays in the map and the globe has no usable elevation from it.
- `lexically_normal` keeps a trailing slash, so `"x/"` and `"x"` compare unequal and cause one extra, harmless layer reload.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 task 11 fix round 2, in `viewer3d/src/earth.{h,cpp}` (about 170 lines added). **New class `MosaicElevationLayer`**, a subclass of `osgEarth::GDALElevationLayer` used for the DTED layer and for every import layer (`terrain_layer.cpp`).

- **Root cause it fixes.** osgEarth's GDAL elevation layer reads a 257 x 257 terrain tile post by post (four 1 x 1 `RasterIO` calls per post through the 39-file DTED VRT), about 0.9 s of CPU per tile. The elevation pool re-reads such a tile after every terrain change (its cache is keyed by the map's revision), so every edit's first height read waited that long (the "0.9 s first read" seen since Task 4). Thread CPU time equalled wall time, so it was computation, not lock waiting or disk; GDAL itself reads the same window in 3.8 to 8.8 ms.
- **What it does.** It overrides only `createHeightFieldImplementation`. A tile whose posts all lie strictly inside the raster, on a window of at most 2048 x 2048 pixels holding no void, is filled from one `RasterIO` with osgEarth's own arithmetic (pixel-centre positions, floor and ceil neighbours, the same two-step float blend). Every other tile (coarse levels, tiles crossing the raster edge, tiles over a void, keys beyond the finest level, non-geographic rasters) goes to osgEarth's own read unchanged. A mutex guards the one GDAL handle; `windowReads()` counts tiles served by the fast path; `createHeightFieldReference` is osgEarth's read for the self-test to compare with.
- **Result.** Release to new ground in 3D fell from about 950 ms to 56 and 88 ms (spec 10 target 500 ms); the self-test line `terrain_window_read` requires every post within 1 mm of osgEarth's read (measured 0.000122 m), the same posts without data, and both tiles served by the window read.
- **Failed first attempt (kept for the record).** osgEarth's `setUseVRT(true)` was also fast but rounded every height to the metre and blended the -32767 void value into valid posts at coverage edges (down to -255 m), turning the globe white; it was abandoned.
- **Also changed in `earth.cpp`.** The `MapNode` is built with `heightFieldSkirtRatio = 0.02` (task 4 fix) to close hairline cracks between neighbouring terrain tiles of different detail.
- **Limit.** Edits on DTED-edge or void tiles still pay osgEarth's 0.2 to 0.9 s first read (a `ponytail:` comment records it).

## Open-time changes (after E2: imagery loaded once)

- **`setImagery`** now keeps the basemap layer when its folder is the one already shown on this map (or the last call found no tiles there), and only swaps the labels layer when only the labels folder changed. When the basemap changes both layers are removed, the basemap is added and the labels are added after it (on top). Labels are still only added over a basemap.
- **Pros:** the default basemap `App::init` shows is no longer thrown away and reloaded when FlightCore's first scene names the same basemap with the labels folder (it was on every open). **Cons:** the labels layer is appended at the end of the map's layer list rather than re-inserted in place; it is still the last image layer, so the draw order is the same.
