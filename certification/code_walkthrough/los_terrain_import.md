# Code Walkthrough: `fgcore/los/terrain_import.py` (sub-project E2)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (same convention as the rest of this folder).
**Lines of code (at time of writing):** 389 (`wc -l`)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

E2 spec 5.2 to 5.4, with no Qt. It runs the `fc3d.exe --terrain-job` converter (`viewer3d/src/terrain_job.cpp`), checks the height reference, and turns picked files (or text points) into one import folder `terrain_user/imports/<id>/` for `TerrainEditController.add_import`. The converter is a separate process, so a damaged file can never crash FlightCore; a converter that dies leaves no result file, which is reported as a failure.

**How an import goes.** (1) `inspect_files` asks the converter what each file is. (2) The dialog shows that, and `reference_check` compares the file's sample heights with the terrain already loaded; the suggestion is only ever offered to the user. (3) `finish_import` converts every file (or grids the text points) into `imports/.tmp-<id>/` as Float32 EHdr files `0.flt`, `1.flt`... in WGS84 metres above sea level, with the unit and offset applied, then renames the folder to `imports/<id>`. A failure or cancel removes the temporary folder, so `imports/` never holds half an import. The source files are only read; the import keeps its own copy.

**Inputs and outputs.** File paths, a unit (`m`/`ft`), an offset in metres, an optional coordinate system, or `(xs, ys, heights)` text points; output is the import entry dict (`id`, `name`, `enabled`, `files`, `sources`, `unit`, `offset_m`) plus the files on disk.

## 2. Walkthrough

- `ConverterMissing` (44) and `ImportCancelled` (48): the two exceptions callers tell apart.
- `converter_path()` (52): the `FC3D_EXE` environment variable, else the 3D viewer's `VIEWER_EXE`, whichever is a file; `None` when neither is.
- `run_job(job, work, progress, cancelled)` (63): writes `work/job.json` (with a `result` path added), starts `fc3d --terrain-job` with no window, forwards each `PROGRESS <0..1> <text>` stdout line to `progress(fraction, text)`, and polls `cancelled()` about ten times a second; when it turns True the process is killed (by its own PID) and `ImportCancelled` is raised. A missing or unreadable result file, or an exit code other than 0, raises `RuntimeError` with the converter's own error text when it left one.
- `inspect_files(paths, work, progress, cancelled)` (133): one entry per file in order, with format, size, bounds, spacing, SRS, `geographic`, `unit` (`m`, `ft` or empty), `vertical` (`msl`, `ellipsoid` or empty), `min`, `max`, `samples` and `refused` (`None` or the reason). The top-level `ok` is false when any file is refused, but every file is still listed, so only each entry's own `refused` is read (a Task 5 ruling).
- `normalize_srs(text)` (145): `43N` / `43 s` becomes `EPSG:32643` / `EPSG:32743`; anything else (EPSG code, WKT, PROJ string) passes through; blank gives `None`; a zone outside 1 to 60 is a `ValueError`.
- `reference_check(samples, terrain)` (161): the median of (sample height - loaded terrain height) over the samples the terrain covers. When its size exceeds 30 m (spec 5.3) it also returns the suggested offset (minus the median, rounded to 0.1 m); otherwise `(median, None)`; `(None, None)` when the terrain covers none. `reference_for(entries, unit, terrain)` (180) does this over every usable entry's samples after converting from the chosen unit.
- Disk space: `_output_posts` (187), `needed_bytes` (197) (columns x rows x 4 bytes at the output spacing plus 10%), `_check_space` (202) (an `OSError` naming both numbers, asked of the nearest existing folder).
- Post-processing: `_scale_in_place` (214) rewrites every non-void post as h x scale + offset, 256 rows at a time; `_void_far_from_points` (226) makes void every post whose 3 x 3 neighbourhood of 3-post cells holds no point (spec 5.1); `_scatter_step` (248) is 0.7 x the median nearest-neighbour distance of a 2,000-point sample, never finer than 1/10800 degree.
- Text points: `_grid_text_points` (268) writes `grid.flt`: a full regular grid is written as it is, scattered points go through the converter's `grid` action (linear interpolation inside the convex hull) and are then voided away from points; `_text_grid_size` (296) sizes it for the disk check. Projected points (easting/northing) are gridded in their own coordinates and then given to the `convert` action with the coordinate system.
- `finish_import(user_folder, name, entries, unit, offset_m, srs, text_points, progress, cancelled)` (307): refuses any entry refused for a reason other than "no coordinate system" (that one is fine when the numbers fit latitude/longitude or an SRS is given); checks disk space; converts into the temporary folder; validates each output; renames the folder. `_require_ok` (384) turns a failed job result into `RuntimeError`.

## 3. Error handling

Unusable input is a `ValueError` (a refused file, a bad zone); a converter failure is a `RuntimeError` with its text; no disk space is an `OSError` that names the bytes needed and free; a cancel is `ImportCancelled`. In every case the temporary folder is removed before the exception leaves, and `imports/.inspect` (the inspect work folder) is removed by the caller in a `finally`.

## 4. Known limitations

- The height-reference suggestion is advisory: only a median over 30 m triggers it, and a file that sits on the ellipsoid by less than that is imported as it is.
- The converter never writes finer than 1/10800 degree, so a 1 m LiDAR grid is averaged to about 10 m posts.
- The text gridder is linear interpolation inside the convex hull; points far from any neighbour become voids rather than guesses.

## 5. Verification

`tests/check_terrain_import.py` (`TERRAIN_IMPORT_OK`): every accepted format (a small file of each, made with the test-only `translate` action), a 3601 x 3601 `.hgt` import (1.30 s against the 10 s target), units and coordinate systems, a mixed batch, each refusal, cancel and leftover folders, text import, the reference check and the dialog. `viewer3d/tests/test_terrain_job.cpp` checks the converter itself. `installer/selfcheck.py::check_terrain_import` runs inspect, convert and grid through `run_job` on an installation.

## 6. Pros and cons

The strengths of the import code, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- The converter is a separate process (`fc3d.exe --terrain-job`), so a damaged file can never crash FlightCore, and a converter that dies leaves no result file, which `run_job` reports as a failure.
- `run_job` polls `cancelled()` about ten times a second and kills the process by its own PID, so Cancel works even in the middle of a long conversion.
- `finish_import` converts into `imports/.tmp-<id>/` and renames at the end, so `imports/` never holds half an import, and the source files are only read.
- `_check_space` checks free disk before converting and the `OSError` names both numbers, so a full disk is caught early with a clear message.
- `reference_check` offers an offset only when the median differs by more than 30 m and only ever as a suggestion, so a wrong height reference is flagged without the code changing data on its own.
- `normalize_srs` accepts `43N` for UTM zones as well as EPSG codes, WKT and PROJ strings, which is friendlier than asking for an EPSG number.
- Every format has a test (`check_terrain_import.py`), and a 3601 x 3601 `.hgt` import takes 1.30 s against a 10 s target.

**Cons and limits**

- The height-reference suggestion is advisory: only a median over 30 m triggers it, and a file that sits on the ellipsoid by less than that is imported as it is.
- The converter never writes finer than 1/10800 degree, so a 1 m LiDAR grid is averaged to about 10 m posts.
- The text gridder is linear interpolation inside the convex hull; points far from any neighbour become voids rather than guesses.
- `converter_path()` needs `FC3D_EXE` or the 3D viewer's `VIEWER_EXE`; with neither, import fails with `ConverterMissing`, so the import depends on the 3D viewer being installed.
- Convert failure reasons are free text from the converter (E2 Task 5 deferred minor), so a user gets short reasons such as "not readable" with no hint which part of the file was wrong.
- For safety the converter hides overview, mask and `.aux` sidecar files from GDAL (`siblingList` in `terrain_job.cpp`), so an external `.msk` is ignored and voids masked only by it convert as data (E2 Task 5 deferred minor).
- `looks_geographic` cannot tell a sub-metre local-metre raster within +/-180 and +/-90 from latitude/longitude (E2 Task 7 deferred minor).
