# Terrain Import and Elevation Editing (Sub-project E2) Design

Status: the design summary was approved in chat on 2026-12-21. This written spec awaits the user's review. Section 14 lists the decisions that were made while writing it and were not in the summary.

## 1. Goal

The user can load their own terrain data and change ground heights, offline. The changed ground is used everywhere FlightCore uses terrain:

- line of sight, detection, RWR, coverage and comm links;
- horizon masks, fences and viewsheds;
- emitter ground heights;
- the 3D View.

It must be easy to use, uncluttered and fast.

## 2. Scope

**In scope**

- **Import:** GeoTIFF, SRTM `.hgt`, ASCII grid `.asc`, Erdas `.img`, other raster formats the bundled GDAL reads, and text files of latitude, longitude and height (CSV/XYZ). DTED keeps its present route.
- **Editing:** shapes, areas, a brush and single points, all with undo and redo.
- **Where:** the same tools and the same list of edits in the 3D View and on the 2D map.
- **Saving:** each edit belongs to "Everywhere" or "This scenario".
- One Terrain Editor panel, the menu changes, tests, code walkthrough records, HOW_TO_USE and PROGRESS_LOG.

**Not in scope**

- Changing FlightGear's scenery. The aircraft can fly through a hill added here.
- Buildings, trees, water or land cover.
- Exporting edited terrain to a file.
- Finer straight-line sampling away from edits. It keeps its 0.5 km steps.

## 3. Approach

FlightCore keeps the list of edits as the truth. It **bakes** them into small height tiles covering only the edited ground. Python and the 3D viewer read the same tile files, so there is only one version of the surface.

Two other approaches were rejected:

- **Evaluating the edit formulas in both Python and C++.** The two could disagree.
- **Writing edited copies of the DTED tiles.** Their 30 m posts would lose a 20 m berm.

### 3.1 Layers

Bottom to top:

1. Base: the DTED tiles, then the bundled Delhi grid, exactly as today.
2. Imports that are switched on, in list order. The top of the list wins.
3. Baked edits: "Everywhere" edits in list order, then "This scenario" edits in list order.

At any point, the highest layer with a real height there wins. A void in a layer (no data) falls through to the layer below it.

### 3.2 Files

Everything sits in `terrain_user/` beside the database, as `mask_cache/` does. Git ignores the folder. A test that uses a temporary database therefore never touches the user's terrain.

| Path | Holds |
|---|---|
| `terrain_user/terrain.json` | The imports list and the "Everywhere" edits |
| `terrain_user/imports/<id>/` | Converted height files of one import |
| `terrain_user/baked/` | Baked edit tiles; safe to delete, rebuilt when needed |

- `terrain.json` is written to a temporary file and renamed into place.
- If it can't be read, it is renamed to `terrain.json.bad`, the user is told, and FlightCore starts with no imports or edits.
- "This scenario" edits are stored in the scenario file (section 7.3).

### 3.3 Height file format

Imports and baked tiles use one format: raw little-endian float32 rows, north to south (`.flt`), with a text `.hdr` (GDAL's EHdr format) and a WGS84 `.prj`.

- `-32768` marks a void.
- Heights are metres above mean sea level.
- GDAL reads the format directly. Python opens it with `numpy.memmap`, so a large import costs memory only for the pages it reads.

## 4. Terrain engine: `fgcore/los/`

### 4.1 `height_raster.py` (new)

`HeightRaster(path)` opens one `.flt`/`.hdr` pair. It answers `heights_m(lats, lons)` by nearest post, as DTED does, and returns NaN for voids and for points outside the file. `write_height_raster(path, heights, west, north, step)` writes one through a temporary file.

### 4.2 `layered_terrain.py` (new)

`LayeredTerrain(base, imports, edit_tiles)` has the same methods as `TerrainLibrary`: `has_coverage`, `height_m`, `heights_m`, `post_spacing_m`, `fingerprint_items`, `tiles`, `skipped` and `close`. Nothing that uses terrain needs to know which one it has.

- It fills heights from the top layer down, asking each lower layer only for points still without a height.
- Edit tiles are found by grid index, not by searching a list.
- `post_spacing_m` answers for the layer that supplies the height at that point.
- `edit_posts_near(...)` and `path_crosses_edits(...)` serve section 4.4.

`MainWindow._get_elevation_grid` returns the plain `TerrainLibrary` when no import and no edit is on. That is today's code path unchanged, so results are identical by construction.

### 4.3 `terrain_edits.py` (new): the edit model and the bake

No Qt. It holds the edit types, their validation, dict conversion and the bake.

**Post grid.** Baked posts lie on one fixed worldwide grid of 1/3 arc-second (about 10 m). A tile is 540 × 540 posts, 0.05° on a side, about 1.2 MB.

**Every edit has** `id`, `name`, `enabled`, `kind` and its own fields. An edit can change ground up to 50 km across; a larger one is refused with that reason.

**Shapes**

| Kind | Placed by | Exact numbers | Result |
|---|---|---|---|
| Hill | a point | height, top width, side slope | added to the ground under it |
| Pit | a point | depth, bottom width, side slope | taken from the ground under it |
| Ridge, Berm | a line of 2 or more points | height, top width, side slope | added to the ground under it |
| Flat pad | a point | length, width, heading, level above sea level, side slope | level inside; sides cut or fill to meet the ground, for up to 1 km |

- For hills, pits, ridges and berms, with `d` the distance outside the top: `change = height × clamp(1 − d × tan(slope) / height, 0, 1)`.
- The panel shows the resulting base width.
- Top width is at least 15 m, slightly more than the diagonal of a 10 m post square. This guarantees that a berm in any direction has posts at its full height.
- Ridge and berm share one formula. They differ only in name and starting values (ridge 100 m high at 30°, berm 5 m high at 35°).

**Areas.** A polygon with `operation` (`set` to a level, `raise` or `lower` by an amount) and `blend_m`. The change is full inside the outline and falls evenly to zero over `blend_m` outside it. **Flatten** in the panel is `set`, with the level first filled in as the average height inside.

**Brush.** A list of strokes. Each stroke has its path, radius, operation (`raise`, `lower`, `smooth`, `flatten`) and strength. The effect is full on the path and fades to nothing at the radius.

- A stroke has the same effect however fast or slowly the mouse moved.
- `flatten` pulls towards the height where the stroke began, stored with the stroke.
- `smooth` pulls towards the average of the surrounding posts.
- Strokes in a row join one "Brush" entry in the list, and undo removes them one at a time.

**Points.** A position and a new height. The change is full at the point and fades to nothing over a radius the user can set (default 30 m).

**Baking**

1. Start from the layers below, interpolated between their posts, so 30 m DTED doesn't leave stair steps in a 10 m tile.
2. Apply the edits in order, each on the result of the ones before it.
3. Write only the posts an edit covers. All other posts are voids, so ground outside an edit keeps its exact present height.

Edits that share a tile are baked together as one group. Changing an edit rebakes only its own group. A tile's file name is a hash of the group's edits and the terrain under them, which has three benefits:

- files are never overwritten, so Windows file locks cannot get in the way;
- an undo finds its old tiles already on disk;
- a horizon mask's cache key changes exactly when the ground does.

Tiles no longer in use are deleted at start-up, and during a session once the folder passes 1 GB.

### 4.4 Narrow shapes far away

Today's sampling could step over a thin berm. Both checks change for edited ground only:

- **Straight-line check:** where the path crosses edited tiles, the crossing part is also sampled every 7 m, in one vectorised read. The line is blocked if any sample blocks it.
- **Horizon table:** far from the antenna, one table cell covers many posts. Each edited tile is reduced to blocks no larger than half a cell, keeping each block's highest post. Those heights then raise the matching cells, with the ridge index set as usual.

## 5. Import

### 5.1 Converter: `fc3d.exe --terrain-job JOB.json`

FlightCore's Python has no GDAL, but the 3D viewer already ships it. This new command-line mode opens no window. It reads a job file, writes a result file and prints progress. Running it as a separate process means a bad file cannot crash FlightCore.

- **`inspect`** reports, for each file: format, area, size, spacing, coordinate system, height unit, height reference (where the file states them), lowest and highest height, and up to 2,000 sample heights.
- **`convert`** writes one height file per source file, in WGS84 latitude/longitude:
  - at the source's own spacing, but no finer than 10 m, averaging finer data;
  - with the chosen unit and offset applied;
  - with the source's no-data posts kept as voids.
- **`grid`** turns scattered text points into a grid by triangulation. It leaves voids where no points are nearby.

The code is in `viewer3d/src/terrain_job.{h,cpp}`, in the window-free library, so Catch2 can test it.

### 5.2 Text files

`fgcore/los/terrain_text.py` reads CSV, TSV and space-separated files. It finds the columns from a header when there is one. Otherwise the dialog asks which column is which and shows the first rows. A regular grid is written directly; scattered points go to `grid`. The limit is 5 million points.

### 5.3 Import dialog

`Import Terrain...` opens a file picker, then one dialog showing, per file, its area, spacing and height range. The choices are:

- **Name**, filled in from the file name;
- **Height unit**, metres or feet, taken from the file when it says;
- **Height offset** in metres;
- **Coordinate system**, shown only when a file has none. Latitude/longitude is assumed when the numbers fit; otherwise the user enters a UTM zone or EPSG code.

**Height reference check.** FlightCore compares the sample heights with the terrain it already has.

- If the typical difference is more than 30 m, the dialog says so and offers the offset that removes it. This catches GPS (ellipsoid) heights, which are roughly 85–90 m off in Karnataka.
- It also warns when the file itself says its heights are ellipsoidal.
- It never applies an offset on its own.

Files picked together become one entry in the list. DTED files picked in the same dialog go into the DTED folder as they do today.

### 5.4 Safety

- Conversion writes to a temporary folder that is renamed into place once every file has succeeded. Cancelling or failing leaves nothing behind.
- A refused file is named with its reason: not readable, no heights, no coordinate system, more than one band without a clear height band, or heights outside −12,000 to 9,000 m.
- Before converting, the needed disk space is checked against what is free.
- Source files are only read, never changed.
- Removing an import asks first. If the viewer still holds a file open, the folder is deleted at the next start.

## 6. Applying a change

`TerrainEditController` (`fgcore/gui/terrain_edit_controller.py`) owns the imports, both edit lists, undo and redo, and the bake worker. Both views and the panel only ask it for changes.

1. A change makes a new edit list. The panel and both maps' outlines update at once.
2. The bake runs on one worker thread. If a newer change arrives meanwhile, the older result is dropped.
3. When the tiles are ready, the GUI thread swaps in a new `LayeredTerrain`. The old one closes when its last user lets go of it, so nothing waits.
4. Every horizon mask is dropped. Until new ones arrive, the exact straight-line check is used, as in E3, so detection is right immediately.
5. Mask rebuilding starts 1 second after the last change, so a run of brush strokes doesn't rebuild 64 masks for each stroke.
6. The viewer gets the new tile list and the changed area.

Ground emitters follow the new ground automatically, because their height is always read as terrain plus mast. An emitter's Properties page shows the new ground height.

**Undo and redo** cover edits in both lists, 100 steps deep. Loading a scenario clears them. Imports are switched on, off or removed directly, not through undo.

## 7. Screens and files

### 7.1 Terrain Editor panel

A dock opened from `Tools > Terrain > Terrain Editor`, closed by default. From top to bottom:

1. **Tools:** Select, Shape (a menu of hill, ridge, berm, pit and flat pad), Area, Brush, Point, Undo, Redo.
2. **List** in three groups, *Imports*, *Everywhere* and *This scenario*. Each row has an on/off box and a name. Right-click gives Rename, Move up, Move down, Zoom to, Delete and, for an edit, "Move to Everywhere" or "Move to This scenario". One grey line gives the number of DTED tiles in use.
3. **Settings** of the selected row only: its exact numbers, or an import's details. With a drawing tool active, it shows that tool's starting values instead.
4. **Save new edits to:** Everywhere or This scenario (the default).

Numbers apply when Enter is pressed or the field is left. One status line shows "Updating terrain...", "Masks rebuilding (12 of 64)" or an error.

**Menu.** `Tools > Terrain` becomes: Terrain Editor, Import Terrain... (replacing Import DTED...), Download Region Scenery..., Terrain Status.... Terrain Status also lists the imports and edits in use.

### 7.2 Tools in the two views

The gestures are the same in both:

| Tool | Gesture |
|---|---|
| Hill, pit, flat pad | click the place |
| Ridge, berm, area | click each point; double-click or Enter finishes; Backspace removes the last point |
| Brush | press and drag; a circle shows the radius |
| Point | click; the settings show the height there, ready to change |
| Select | click an edit's outline to select it; drag its handle to move it; Delete removes it |

Esc cancels the current gesture first, then returns to Select. While a tool is active, a drag that is not part of it still moves the map or camera.

- **2D map** (`map_view.py`): the tools follow the existing `set_armed_*` pattern. Drawing code goes in a new `terrain_overlay.py`, since `map_view.py` is already 2,465 lines. Edits show as thin outlines with names, only while the panel is open.
- **3D View** (`viewer3d/src/terrain_edit.{h,cpp}`, new): the same outlines are draped on the ground, also only while the panel is open. While dragging, the outline moves and the ground updates on release.
- Clicking emitters works as before unless a terrain tool is active.

### 7.3 Scenario files

- `SCHEMA_VERSION` becomes 5. A new top-level `terrain_edits` list holds "This scenario" edits. Versions 1 to 4 still load, with no edits.
- The version must rise: an older FlightCore ignoring the edits would silently give different detection results.
- Every edit is checked on load, with errors in the usual form (`terrain_edits[2]: 'slope_deg' must be > 0 and <= 89`). As now, a bad file changes nothing.
- Imports are not part of a scenario. "Everywhere" edits and imports stay on this PC.

## 8. The 3D viewer

### 8.1 Messages

**FlightCore to viewer**

- **`terrain`**: sent after `ready` and after each change.
  - `imports`: `[{id, files}]`, top first;
  - `tiles`: the baked files with their bounds;
  - `changed`: the area to redraw, or null for everything.
- **`terrain_ui`**: sent while the panel is open.
  - the outlines, the selected edit and the active tool with its radius.

**Viewer to FlightCore**

- **`terrain_gesture`**: `{tool, points}` for a finished gesture;
- **`terrain_select`**: `{id}`;
- **`terrain_move`**: `{id, from, to}`;
- **`terrain_key`**: Delete, Undo or Redo.

Both sides check every field, as they do for the existing messages.

### 8.2 Elevation layers

- **Imports:** each is one GDAL elevation layer over a VRT of its files.
- **Edits:** one custom osgEarth elevation layer reads the current baked tiles. When they change it takes the new list, and only the changed area is redrawn through osgEarth's `invalidateRegion`. The camera, imagery and other ground stay as they are, without a flash.
- **Cached heights:** those used for placing objects and picking are cleared with the same change, so emitters, rings and labels stay on the new ground.

## 9. Errors

| Problem | What happens |
|---|---|
| Viewer program missing | Import says it needs `fc3d.exe`; editing on the 2D map still works |
| Bake fails (disk full, for example) | The previous terrain stays in use; the panel shows the reason and a Retry button |
| An import's files are missing | That import is marked "files missing" and skipped; everything else works |
| A baked tile is missing or damaged | It is baked again |
| The 3D View closes during a gesture | The gesture is dropped; finished edits are safe |

Edits are saved to `terrain.json` as soon as they are made. Scenario edits mark the scenario as modified and are saved with it.

## 10. Performance targets

| What | Target |
|---|---|
| Edit up to 5 km across: mouse release to new ground in 3D | 0.5 s or less |
| The same edit: bake | 150 ms or less |
| Longest GUI stall caused by a change | 50 ms or less |
| Rebuild 64 masks in the background | 6 s or less |
| Detection tick, 64 emitters, 50 edits and 2 imports | within 25% of today's |
| Detection tick with no imports or edits | no measurable change |
| Viewer frame with 2 imports and 50 edits | +1 ms or less |
| Import one 3601 × 3601 file | 10 s or less |

Each target is measured by a check script and recorded in PROGRESS_LOG. A target that is missed is reported with its number, not rounded away.

## 11. Testing

**Python checks** (`tests/check_*.py`)

- **`check_layered_terrain.py`:** layer order; voids falling through; scalar and vectorised reads agreeing; with no layers, `_get_elevation_grid` returning a plain `TerrainLibrary`.
- **`check_terrain_edits.py`:**
  - every shape, area, brush and point edit against hand-worked heights;
  - ground outside an edit unchanged to the last bit;
  - no seam across a tile edge;
  - a 15 m berm at full height in every direction;
  - order, on/off, dict round trip and each validation error.
- **`check_terrain_edit_los.py`:** a berm 5, 50 and 150 km away blocks what it should, in both the mask and the straight-line check, and the two agree. A pit through a ridge opens the view.
- **`check_terrain_import.py`:** a small generated file of every listed format; feet; offsets; voids; missing coordinate system; ellipsoid warning; each refusal; cancelling; nothing left behind.
- **`check_terrain_editor_ui.py`:** the panel, undo and redo, both save places, the scenario round trip and old scenario versions. Offscreen, with a temporary database.
- **`check_e2_timing.py`:** the targets in section 10, alongside the E1 and E3 timing.
- The existing view3d checks, extended for the new messages.

**Regression.** With no imports or edits, every saved scenario must give exactly the same results as before E2.

**Viewer.** Catch2 tests cover the converter and the new messages. The self-test adds an import and edits, then compares the viewer's height with Python's at 200 posts across them, within 0.1 m. It also saves pictures of a hill, a berm, a pit and a pad, which are looked at for glitches.

**Installer.** The check that runs an installed copy also runs one import there, because the converter depends on bundled files.

## 12. Documents

- Code walkthrough records and INDEX rows for every new or changed module.
- HOW_TO_USE: a "Terrain Import and Editing" section with a short example for each tool, and the FlightGear limit.
- INSTALL.md: what `terrain_user/` holds, and to copy it when moving to another PC.
- A PROGRESS_LOG entry.

## 13. Risks the plan checks first

1. **Partial redraw.** Whether osgEarth 3.8's `invalidateRegion` redraws a custom elevation layer quickly and without a flash. Fallback: remove and re-add the layer, and measure that.
2. **Void edges in the viewer.** Whether osgEarth blends cleanly where a baked tile's voids meet its heights. Fallback: include a border of unchanged posts around each edit in the viewer's tiles.
3. **Detail.** How close the camera must be before the viewer draws 10 m posts, and what that costs per frame.
4. **Triangulation.** Whether the bundled GDAL's linear gridding works in the installed copy (`libqhull` must be in the bundle).

## 14. Decisions made while writing this spec (open to change)

- **DTED files have no on/off box.** They stay the base layer, as today. A DTED file for a cell that was imported before replaces the earlier import, also as today.
- **Smallest top width is 15 m**, so that every berm keeps its full height on 10 m posts.
- **Largest edit is 50 km across.** Larger areas should be imported.
- **New edits go to "This scenario" by default**, so an experiment never changes other scenarios.
- **An edit adds to the ground beneath it**, so hills and berms follow slopes. Only flat pads and `set` areas use a level above sea level.
- **Editing outlines are hidden while the panel is closed**, to keep both views clean.
