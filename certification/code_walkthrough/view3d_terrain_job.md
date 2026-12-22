# Code Walkthrough: `viewer3d/src/terrain_job.h`, `terrain_job.cpp` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 859 (`wc -l`: header 50, source 809)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 5.1. The window-free terrain converter, run as `fc3d.exe --terrain-job JOB.json [--log PATH]` (`main.cpp` runs it before any `App` exists, so no window or GL context is made). It uses the GDAL the viewer already ships to inspect, convert and grid terrain files, in its own process so a bad file can never crash FlightCore. `fgcore/los/terrain_import.py` is its only caller.

**Inputs and outputs.** The job file is JSON with an `action`: `inspect` (files, sample count), `convert` (files `{src, dst}`, `unit`, `offset_m`, optional `srs`), `grid` (a binary file of float64 lon/lat/height triples, the target grid) or `translate` (test only: write an EHdr file as another GDAL format). The outcome is written to the job's `result` path as JSON; progress goes to stdout as `PROGRESS <0..1> <text>` lines. Exit code 0 means finished (the result says `ok` or not), 2 an unreadable job or no `result` path, 1 an exception was caught (the result says `ok: false`).

## 2. Walkthrough

### 2.1 Public functions (terrain_job.h)

- `configureGdalPaths()` (cpp 539): points GDAL and PROJ at the data bundled beside the program, sets `GDAL_DRIVER_PATH` empty (no plug-ins) and the 1 s `GDAL_HTTP_TIMEOUT`, and sets `GDAL_DISABLE_READDIR_ON_OPEN` to `TRUE`. It is shared by `App::configureOffline` and `runTerrainJob`. **This changed the viewer's global setting from `EMPTY_DIR` to `TRUE`** (Task 4): with `EMPTY_DIR` GDAL's EHdr driver could not find `import.hdr`, so every import failed to open; `TRUE` still avoids directory listings but lets GDAL probe for the named sidecar. DTED is unaffected.
- `configureJobGdal()` (cpp 552): the converter-process lockdown, called on entry by `inspectFile`, `convertFile` and `gridPoints` (idempotent). It registers drivers if none are, then deregisters and destroys every driver except the 14 in `kAllowedDrivers` (GTiff, SRTMHGT, AAIGrid, GRASSASCIIGrid, HFA, EHdr, ENVI, DTED, USGSDEM, XYZ, BT, GSAG, GSBG, GS7BG) and MEM. With no VRT, MRF, GTI, NITF, netCDF or network driver registered, a planted sidecar can only be read as a plain raster by a driver that never follows a stored path. `/vsicurl/` is limited to an extension no real file has, and `GDAL_PAM_ENABLED` is off (no `.aux.xml` sidecars). GDAL's `GDAL_SKIP` cannot do this because it is read only at the first registration, and any later `GDALAllRegister()` brings the drivers back; hence the re-assertion on every entry. The viewer's own GDAL setup is untouched (it needs VRT for its DTED mosaic).
- `runTerrainJob(jobPath)`: reads the job, calls `configureGdalPaths`, runs `doJob`, writes the result and returns the exit code above.
- `inspectFile(path, samples, out)`: fills the inspect entry (file, format, cols, rows, bands, bounds in WGS84, spacing, SRS, `geographic`, `unit`, `vertical`, `min`, `max`, `samples`, `refused`). True when usable; false when `refused` holds one of five reasons: "not readable", "no heights", "more than one band without a clear height band" (a single band, or one whose name or description holds height, elev, dem or dtm), "no coordinate system" (the entry then also carries `looks_geographic`: a real geotransform, bounds within +/-180/+/-90 and posts under 1 degree), and "heights outside -12000 to 9000 m". `unit` (m or ft) and `vertical` (msl or ellipsoid) are read from the file's own metadata and only suggest the dialog's defaults.
- `convertFile(src, dst, scale, offset, srs, error)`: warps the file to WGS84 Float32 EHdr (`-32768` void) at its own degree spacing but never finer than 1/10800 degree (averaging when it reduces resolution), then maps every height h to h x scale + offset.
- `gridPoints(lonLatH, west, north, step, cols, rows, dst, error)`: linear interpolation of scattered points onto a regular EHdr file (GDAL's linear gridder, which needs qhull); posts outside the points' convex hull stay void. Blocks of at most 1024 posts and 250,000 points are gridded one at a time, in block-local coordinates (a measured fix: with raw degree coordinates GDAL's triangulation tolerance silently returned nearest-neighbour values), and posts outside the block's own hull are masked void by the code because `dfRadius = 0` returns nodata everywhere.

### 2.2 Path and sidecar safety (the Task 5 fix rounds)

`isRemotePath` (line 76): a UNC share (`\\host`, `//host`; on Windows also an NTLM credential leak), any `/vsi...` path or anything containing `://`. `absoluteLocalPath` (89): only an absolute local path is accepted (made absolute and normalised, with the remote test applied before and after). `kCompanionExts` (102) and `siblingList` (113): GDAL gets an explicit sibling list of the file plus its same-stem `.hdr .prj .tfw .tifw .tiffw .wld .ige .stx .clr` companions, so GTiff and AAIGrid never look for overview, mask or `.aux` sidecars; an external `.msk` mask file next to an import is therefore ignored. `openRaster` (148) opens read-only with only `kAllowedDrivers` and that sibling list. `describeGeo` (189) takes a typed coordinate system through `SetFromUserInput` with the limitations list only (EPSG codes, WKT and PROJ strings; a URL or a file path is refused, so no definition is fetched or read). `chooseBand` (166), `verticalOf` (251), `gridBlock` (368), `translateFile` (443; test only), `readPoints` and `doJob` are the helpers.

## 3. Error handling

Every refusal is a reason string in the result, never a crash: a file that cannot be opened by an allowed driver is "not readable". A batch with some refused files still lists every file, with `ok` false and a `refused` array; the Python side reads each entry's own `refused` and treats a missing result file as a failure. `convertFile` and `gridPoints` return false with an error text, which `doJob` puts in the result. Exceptions end in exit code 1 with `ok: false`.

## 4. Known limitations

- An unusual format outside the 14 drivers (MRF, netCDF, NITF, a VRT) must be saved as GeoTIFF first.
- HFA (Erdas `.img`) can name `.ige` and `.rrd` files inside itself; with only plain drivers registered nothing nested can be followed beyond a plain raster, but the HFA, SRTMHGT, EHdr and ENVI drivers still stat `.ovr`, `.msk` and `.aux` names on disk (a measured finding; harmless with the lockdown).
- `inspectFile`, `convertFile` and `gridPoints` change process-wide GDAL state on entry; the viewer must never call them, or it would lose the VRT driver its DTED mosaic needs.
- A file with no vertical-unit or datum metadata reports empty `unit` and `vertical`; the user then picks the unit in the dialog.

## 5. Verification

`viewer3d/tests/test_terrain_job.cpp` (18 Catch2 cases): UTM inspect, the five refusals, unit and offset, the spacing floor and averaging, a given coordinate system, linear gridding inside the hull (qhull present), exit codes, remote and network-reaching inputs refused fast with no network attempt, a planted VRT sidecar never opened, a URL or file path as a coordinate system refused, the driver allow-list, nested sidecars never touched (a recorder of GDAL's file access), companion files still opening, relative paths made absolute, the registry holding only the 15 kept drivers, and a UNC trap that sees a registered VRT follow a planted sidecar while the converter does not. `installer/selfcheck.py::check_terrain_import` runs inspect, convert and a 200-point grid on an installation; `tests/check_terrain_import.py` runs every accepted format through the real converter.

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The converter runs in its own process (`fc3d.exe --terrain-job`) with no window or GL context, so a bad terrain file can never crash FlightCore.
- `configureJobGdal` deregisters every GDAL driver except the 14 in `kAllowedDrivers` and MEM, so no VRT, MRF, GTI, NITF, netCDF or network driver can follow a planted sidecar path.
- `isRemotePath` and `absoluteLocalPath` refuse UNC shares, `/vsi` paths and `://` URLs (a UNC path can leak an NTLM credential on Windows), and remote inputs are tested to be refused fast with no network attempt.
- `inspectFile` refuses a file with a stated reason (not readable, no heights, ambiguous bands, no coordinate system, heights outside -12000 to 9000 m), and a batch lists every file with its own `refused` entry.
- `gridPoints` grids scattered points in blocks of at most 1024 posts in block-local coordinates; this was measured to fix GDAL silently returning nearest-neighbour values with raw degree coordinates.
- Failures return as result JSON (`ok: false` with a reason) and an exit code, never as a crash, and progress is reported on stdout as `PROGRESS` lines.
- The Catch2 file has 18 cases and `check_terrain_import.py` runs every accepted format through the real converter.

**Cons and limits**

- A format outside the 14 allowed drivers (MRF, netCDF, NITF, a VRT) must be saved as GeoTIFF first.
- `inspectFile`, `convertFile` and `gridPoints` change process-wide GDAL state; the viewer itself must never call them, or it would lose the VRT driver its DTED mosaic needs.
- `configureGdalPaths` changed the viewer's global `GDAL_DISABLE_READDIR_ON_OPEN` from `EMPTY_DIR` to `TRUE`, which still avoids directory listings but lets GDAL probe for named sidecars; HFA, SRTMHGT, EHdr and ENVI still stat `.ovr`, `.msk` and `.aux` names on disk (harmless with the lockdown).
- For GTiff and AAIGrid imports an external `.msk` mask file is ignored, because GDAL gets only an explicit sibling list, so a mask kept that way is lost.
- A file with no vertical-unit or datum metadata reports empty `unit` and `vertical`, so the user must pick the unit in the dialog.
- `convertFile` never makes spacing finer than 1/10800 degree, so very fine source data is averaged down.
- Linear gridding needs qhull, and posts outside the points' convex hull stay void.
