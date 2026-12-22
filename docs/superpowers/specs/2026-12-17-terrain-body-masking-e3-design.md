# Terrain and Body Masking (Sub-project E3) Design

Status: approved in brainstorming on 2026-12-17. The user approved sections 1 and 2 in chat. They then asked for the rest to be written and implemented without further per-section review ("any changes needed we can get back to this, do it now").

## 1. Goal

STK masks every access by terrain and by the platform's own body, and draws the masks in 3D. FlightCore should do the same, offline, with results that agree everywhere they appear:

- the Detection table;
- the 2D map;
- the 3D viewer.

The work has four parts:

1. **Terrain masks** reach everything an emitter could ever see, sampled at DTED resolution near the emitter. They are built in the background and cached on disk.
2. **Body masks** are optional Az-El tables per attachment. A body mask comes from a preset, an STK `.bmsk` or CSV file, or one-time ray casting against the platform's 3D model.
3. **Every blocked access says why:**
   - terrain, with the real ridge point;
   - own body;
   - out of range;
   - out of sector or field of view.

   The reason appears in a new Reason column, in a results export, as ridge markers on the 2D map, and in the 3D access lines.
4. **Four 3D visuals**, each with its own toggle:
   - terrain horizon fence;
   - combined viewshed draped on the terrain;
   - access lines coloured by reason;
   - beam volumes cut where terrain or the body blocks them.

## 2. Scope

**In scope:**

- A new horizon-table engine behind the existing `AzElMask` API, plus its cache and background builder.
- Body masks: the data model, presets, STK `.bmsk` and CSV import, generation from an `.ac` model, and the Properties UI.
- Applying both masks in radar, sensor, RWR and comm-link evaluation. Coverage FoM and Chains inherit them, because they call the same functions.
- Reason and ridge data on every detection result; a Reason column, an Export Results button and 2D ridge markers.
- Viewer:
  - a new `masks` message and the `.fcmask` file reader;
  - the fence, the viewshed shader, reason-coloured access lines with ridge markers, and beam cuts;
  - four new toolbar toggles.
- A regression report, tests, code walkthrough records, HOW_TO_USE, PROGRESS_LOG and INDEX.

**Not in scope:**

- The 2D map's existing GPU viewshed (`viewshed.js`). It stays as it is.
- Terrain cuts on airborne emitters' beams. Their beams get body cuts only (section 7.4).
- Finer sampling for the airborne straight-line check (`check_access_straight_line`). It keeps 0.5 km steps.
- Terrain import and editing (E2).

## 3. Terrain mask engine: `fgcore/los/terrain_mask.py`

### 3.1 The horizon table

A `HorizonTable` holds:

- `lat`, `lon`, `height_m`: the antenna height above MSL, meaning ground plus mast;
- `ranges_m`: float64 `[n_range]`, the strictly increasing horizontal ranges of the samples;
- `angles_deg`: float32 `[720, n_range]`. Entry `[i, k]` is the highest terrain elevation angle among samples `0..k` on bearing `i × 0.5°`. It is a running maximum, so each row never decreases;
- `ridge`: uint16 `[720, n_range]`. Entry `[i, k]` is the sample index where that maximum was set.

**Elevation angles:** the existing `elevation_angle_deg` (4/3-Earth). Samples with no DTED count as sea level (0 m), as today.

### 3.2 Sample ranges

- The step at range `r` is `max(post_m, r × 0.5° in radians)`.
- `post_m` is the DTED post spacing of the finest tile covering the emitter: about 30 m on level 2, 90 m on level 1, 900 m on level 0. With no tile, it is 90 m.
- The first sample is at `post_m`.

**Mask range:** the radio-horizon limit for a target at 20,000 m MSL, which is `sqrt(2·R_eff·h_ant) + sqrt(2·R_eff·20000)`:

- `R_eff` is the 4/3 Earth radius already in `engine.py`;
- `h_ant` is the antenna's height above MSL, floored at 0.

No target at or below 20 km can be seen beyond this range, so the table holds every access the emitter can ever have. That is "full range" for every attachment kind at once. Editing a radar's range never forces a rebuild. Beyond the last sample, the existing analytic sea-level horizon still applies unchanged.

**Typical size:**
- about 580 samples per bearing for a 30 m mast with level-1 DTED;
- about 2.5 MB per table.

### 3.3 Lookups

| Function | What it returns |
|---|---|
| `required_elevation_deg(table, az_deg, range_m)` | The minimum elevation a target at this bearing and horizontal range needs. Linear blend of the two nearest bearings. Only samples strictly closer than the target count (binary search in `ranges_m`); none closer gives −90°. Past the last sample, it is also at least the analytic sea-level horizon. |
| `ridge_point(table, az_deg, range_m)` | `(lat, lon, height_m)` of the terrain sample that sets the required elevation, on the nearer of the two blended bearings. The height comes from the angle, inverted with the same 4/3-Earth formula. |
| `cut_range_m(table, az_deg, el_deg)` | The range where a ray at this elevation first meets terrain: the first sample whose running maximum is at least `el_deg` (binary search, since rows never decrease). `inf` when none. The viewer runs the same search in C++. |

`AzElMask` in `engine.py` keeps its public methods so callers don't change. It becomes a thin wrapper around a `HorizonTable`:

- `horizon_profile()` now returns 720 entries;
- `required_elevation_deg` delegates to the table;
- `check_access_from_mask` sets `blocking_point` to the real ridge point, and adds `blocking_height_m`, a new optional field of `AccessReading`.

The stale 50 km cap, `MAX_MASK_RANGE_KM`, and its "Delhi patch" comment are removed.

### 3.4 Vectorised terrain reads

`TerrainLibrary.heights_m(lats, lons) -> np.ndarray`:
- groups points by tile and reads each tile's memmap with numpy fancy indexing;
- uses the same nearest-post rule and the same "finest tile wins" rule as `height_m`;
- returns 0 where no tile covers a point.

`ElevationGrid` gets the same method. Bearing destinations are computed with a vectorised version of `destination_point_deg`.

### 3.5 Cache: `fgcore/los/mask_cache.py`

**File format: `.fcmask`.** Little-endian. Python and the viewer read the same file.

| Offset | Field |
|---|---|
| 0 | magic `b"FCMASK1\0"` (8 bytes) |
| 8 | uint32 `n_az` (720), uint32 `n_range` |
| 16 | float64 `lat`, `lon`, `height_m` |
| 40 | float64 `ranges_m[n_range]` |
| … | float32 `angles_deg[n_az × n_range]`, row-major by bearing |
| … | uint16 `ridge[n_az × n_range]` |

**Where and how:**
- **Folder:** `mask_cache/` in FlightCore's user-data folder, next to the database.
- **Key:** the SHA-1 of `(format version, lat, lon rounded to 1e-7, height_m rounded to 0.01, sorted DTED (path, size, mtime) list)`. Changed terrain therefore rebuilds automatically.
- **Cap:** at most 400 files. When it is exceeded, the oldest by mtime are deleted. A file hit has its mtime touched.
- **Writes:** to a temporary name, then an atomic rename.
- **Bad files:** a corrupt or short file is deleted and rebuilt, and this is logged.

### 3.6 Background builder: `fgcore/los/mask_builder.py`

- **Worker:** `MaskBuilder` runs two worker threads (a `concurrent.futures` executor with two workers) and is owned by MainWindow. It started as a single worker; E2 raised it to two so that rebuilding all 64 tables after a terrain edit meets the E2 spec section 10 target of 6 s (one worker measured 5.7 s, two 4.0 s; see the session 120 E2 entry in progress/PROGRESS_LOG.md). The cache's load and store share one lock because of this.
- **When a build is requested:** a ground emitter (facility, marine, ship) is placed, moved, has its mast height edited, or DTED is imported. The request is `request(marker_id, lat, lon, height_m)`.
- **What the build does:**
  - it checks the cache first;
  - otherwise it builds in chunks of 60 bearings so the GIL is released between numpy chunks;
  - then it writes the cache.
- **When the build finishes:** a Qt signal `mask_ready(marker_id, key)` carries the result back to the GUI thread. MainWindow swaps the table in and sends the viewer a new `masks` message.
- **Stale requests:** a newer request for the same marker supersedes an older one, and a result for a superseded key is dropped.
- **While a table is missing or building**, that emitter's accesses use `check_access_straight_line` (exact, a little slower per tick). Results are never wrong, only slower for a moment.
- **Status:** the Properties AzElMask page shows "Mask: building… / ready (cached) / ready (built in N s)".

## 4. Body masks: `fgcore/los/body_mask.py`

### 4.1 Frame and data

**Body frame:**
- x forward, y right, z up;
- azimuth clockwise from the nose, seen from above, 0–360;
- elevation above the body x-y plane, −90 to +90.

**`BodyMask`** fields:
- `source`: a short label, e.g. `"preset:top"`, `"file:hga.bmsk"`, `"model"`, `"custom"`;
- `mount_m`: `(x, y, z)`, the antenna's mount point in the body frame, in metres. It is used for model generation;
- `blocked`: a numpy bool array `[181, 360]`. The row is `el + 90` and the column is `az`, both 1° cells. A cell is blocked when its centre direction is.

**Lookup:** `body_blocked(mask, az_deg, el_deg) -> bool` reads the nearest cell.

### 4.2 Storage

- `Attachment` gets a new field, `body_mask: BodyMask | None = None`. Every attachment type has it.
- **In attachment dicts:** `"body_mask": {"source", "mount_m": [x, y, z], "bits": base64 of numpy.packbits(blocked)}`.
- **Validation:** `validate_attachment_dict` checks the bit count (181 × 360) and the types.
- **Old files:** they have no key, which means no mask.

### 4.3 Which mask applies

- An attachment's own mask applies to the directions it transmits or receives in.
- A radar linked to an Antenna attachment uses that Antenna's mask when it has one, otherwise its own.
- The default for every attachment is **no mask**, so existing scenarios keep their results until the user adds one.

### 4.4 Presets

Presets are listed per owner kind:

- **SUT and aircraft:**

  | Preset | Blocked directions |
  |---|---|
  | Top mount | el < −5° |
  | Belly mount | el > +5° |
  | Nose mount | \|az − 180\| < 30° |
  | Tail mount | \|az\| < 30° (wrapped) |

- **Ship:** Mast, aft superstructure: \|az − 180\| < 20° with el < 10°.
- **Every kind:** None.

### 4.5 Import

- **STK `.bmsk`:**
  - the `Begin Exclusion` / `Begin Inclusion` blocks, each with `LocalZ`, `LocalX`, `NumAzElPairs` and the `AzElPairs` polygon, in STK's body frame (x forward, y right, z down);
  - for every grid cell, the centre direction goes into each block's local frame, and a point-in-polygon test runs in local az/el, handling the 360° wrap;
  - blocks apply in file order: an Exclusion sets cells blocked, an Inclusion clears them.
  - The two STK training files in `D:\agi stk\Help\stktraining\text` are the test fixtures, copied under `tests/data/`.
- **CSV:** rows of `az_deg,el_min_deg,el_max_deg` in our body frame, each a blocked interval. `#` starts a comment.
- **Errors:** both formats report problems in plain words, such as "line 12: elevation 95 is out of −90..90", and change nothing.

### 4.6 Generate from the 3D model

- **Reading the model:**
  - `fgcore/platform_models/ac3d.py` gets `read_ac_triangles(path) -> np.ndarray [N, 3, 3]`. It applies each object's `loc`/`rot` down the hierarchy, fans polygons into triangles, and converts AC3D Y-up into FlightGear's model frame (x aft, y right, z up);
  - the wrapper offsets from `fgcore/view3d/models.py` are applied, and then the result is converted into the body frame (x forward).
- **Rasterising:**
  - each triangle seen from `mount_m` is projected into az-el;
  - only the cells inside its angular bounding box are tested, with a ray–triangle intersection from the mount point. This handles wrap and poles by splitting triangles that cross az 0/360, and taking whole rows near ±90°;
  - triangles with any vertex within `ignore_within_m` (default 0.5 m) of the mount point are skipped, so the antenna's own radome doesn't block everything.
- **Result:** a `BodyMask(source="model")` that the user can then edit.
- **Cost:** proportional to covered area, not triangles × cells. The target is under 5 s for a 50k-triangle model on a worker thread, with a progress bar.

### 4.7 Hand editing

The Properties page shows the mask as a 360 × 181 az-el image.

- **Painting:** dragging paints blocked cells (left button) or clears them (right button) with a 5° brush.
- **Effect on source:** hand edits change `source` to `"custom"`.

## 5. Applying masks in evaluation

`EndState` gets `pitch_deg: float = 0.0` and `roll_deg: float = 0.0`. MainWindow fills them for the SUT (from telemetry) and for airborne emitters (pitch and bank from their state). Ground kinds keep 0 and their facing as heading.

`body_direction(observer, target) -> (az, el)` rotates the world direction to the target into the observer's body frame (heading, then pitch, then roll).

**New gates:**
- **`radar_detects`:** after the terrain gate, the radar's body mask (section 4.3) toward the target. A blocked direction gives `AttachmentResult(False, 0.0, None, REASON_BODY)`.
- **`sensor_detects`:** after the field-of-view gate, the sensor's body mask, giving `REASON_BODY`. The pd follows the existing gate rule: 0.0 for EOIR, None for geometry-only.
- **`rwr_hears`:** the radar's mask toward the receiver. When it is blocked, the RWR does not hear. The SUT RWR's 8-octant antenna-array model is unchanged.
- **Comm links (`fgcore/comms/links.py`):** the transmitter's mask toward the receiver and the receiver's mask toward the transmitter. A blocked hop is "Down: blocked by own body".

`REASON_BODY = "blocked by own body"` is added beside the existing reasons. `REASON_TERRAIN` keeps its text.

**Ridge points:**
- `AttachmentResult` and `AttachmentReadout` get `blocked_at: tuple[float, float, float] | None = None`, the ridge `(lat, lon, height_m)` when the reason is terrain.
- For ground emitters it comes from the table. For airborne pairs it comes from `check_access_straight_line`'s `blocking_point`, which also gets `blocking_height_m`.

## 6. Reasons outside the viewer

- **Emitters table:**
  - a new **Reason** column, filled from `readout.reason`. For terrain it reads "terrain (ridge 47.2 km, 812 m)": the horizontal distance from the emitter and the ridge height;
  - the existing per-row tooltip stays.
- **Export Results…:**
  - a new button beside Export Chain Log;
  - it writes the table as it is now (every visible column, Reason included) to `.xlsx` (openpyxl, already a dependency) or `.csv`, following the chain-log export pattern.
- **2D map:**
  - a small × at each ridge blocking an emitter-to-SUT detection this tick, in the terrain-reason colour;
  - drawn by `MapView.set_ridge_markers(points)`, with a map layer toggle "Blocking ridges" (default on), saved like the other map toggles.

## 7. The viewer

### 7.1 Protocol additions

**FlightCore → viewer:**

- **`masks`**, new. Sent after `ready`, and whenever a table becomes ready, an emitter is removed, or viewshed settings change. Its field is `emitters: [{id, file, viewshed: {on, mode, height_m}}]`:
  - `file` is the absolute `.fcmask` path;
  - `mode` is `"sut"` (the SUT's live MSL altitude from `state`), `"msl"` or `"agl"`;
  - `height_m` is ignored for `"sut"`.

  The viewer reloads a file only when its path changes.
- **`scene` objects:** each object gets `body_masks: [{attachment_id, bits}]`, the same base64 as the attachment dict, for attachments that have one.
- **`state.access` entries** get:
  - `reason`: `"detected"`, `"terrain"`, `"body"`, `"range"`, `"sector"` or `"other"`. This is mapped from the reason strings; `"range"` covers max/min range and Pd, `"sector"` covers sector and field of view;
  - `ridge`: `{lat, lon, alt_m}` or null.
- **`scene.layers`** gets `fence`, `viewshed`, `cut_beams` (bools) and `access_reasons` (bool, default true).
  - **Defaults:** `fence` false, `viewshed` false, `cut_beams` true.

Unknown fields are ignored, as today. Python mirrors every field in `scene_feed.py`, and the viewer in `messages.h/.cpp`.

### 7.2 `viewer3d/src/masks.{h,cpp}` (new)

- **`HorizonTable` load:** reads `.fcmask`, checks the magic and sizes, and refuses bad files with a logged reason.
- **Lookups:** `cutRange(az, el)` and `fencePoint(i)` (the ridge on bearing *i* at the last sample), each matching section 3.3 exactly.
- **Self-test:** a Catch2 test compares them against values Python writes into `tests/data/` (a small fixture table).

### 7.3 Terrain horizon fence (`fence`)

**What it shows (STK's Az-El mask surface):**
- for each of the 720 bearings, a ray from the antenna at that bearing's final horizon angle, drawn from the ridge point out to the table's last range;
- adjacent bearings make a translucent triangle strip (orange, alpha under `stackedAlpha`, front-face culled like the domes);
- a solid outline runs along the ridge points.

**How heights are worked out:** at range `r` along angle `e`, the height is `h_ant + r·tan(e) + r²/(2·R_eff)`. This is the inverse of `elevation_angle_deg`, so the surface touches each ridge exactly.

**When it is built:** once per table load, not per frame.

### 7.4 Beam cuts (`cut_beams`)

When a beam's vertices are generated:
- **Ground emitters with a table:** each vertex's range is clamped to `cutRange(az, el)`.
- **Every owner with a body mask for that attachment:** a vertex whose direction (converted into the owner's body frame with its current pose) is blocked collapses to the apex.

Airborne owners get the body cut only (section 2). With `cut_beams` off, beams are drawn exactly as in E1.

### 7.5 Access lines (`access_reasons`)

- **Colour by reason:**

  | Reason | Colour |
  |---|---|
  | detected | green (as E1) |
  | terrain | red |
  | body | magenta |
  | range | grey |
  | sector | amber |
  | other | red-orange |

- **Terrain-blocked:** the line also gets a small ×-shaped marker at `ridge`. It is drawn as two short crossing lines in screen-independent metres, scaled by distance like the labels.
- **Label:**
  - a non-detected label reads `Pd 0.00 · terrain`, using the short reason word;
  - detected labels are unchanged.
- **With `access_reasons` off:** E1's green/red colouring.

### 7.6 Viewshed (`viewshed`)

- **Which emitters:** emitters with `viewshed.on`, at most 16. Extra ones are skipped and the panel says "Viewshed shows the first 16 chosen emitters".
- **Textures:** their tables are uploaded as an `R32F` 2D texture array (720 × max n_range × layers). The rows are padded with +90° past each table's end, so beyond range nothing is seen. The ranges are a matching 1D array texture.
- **Shader:** an osgEarth `VirtualProgram` on the terrain surface stateset. Per fragment and per chosen emitter:
  1. offset from the emitter in its local East-North-Up frame, computed from view-space positions so no large numbers lose precision. The per-emitter view-space origin and rotation are computed in double on the CPU each frame;
  2. horizontal range and bearing;
  3. the fragment's height: the antenna height + the up offset + `r²/(2R)`;
  4. the target height H: SUT MSL, fixed MSL, or the fragment's height + H for AGL;
  5. the target's elevation angle with the same 4/3-Earth formula;
  6. "seen" when that angle is at least the table value for samples strictly closer, found by binary search on the range texture.
- **Tint by count** (translucent, alpha 0.35):

  | Seen by | Colour |
  |---|---|
  | 1 | green |
  | 2 | yellow |
  | 3 or more | cyan |
  | none, inside at least one chosen emitter's range | dark red "gap" |
  | outside every chosen emitter's range | no tint |

- **Per tick:** a uniform update for SUT-altitude mode, so no re-upload.

### 7.7 Toolbar and Properties

- **3D panel toolbar:** four new toggles (Fence, Viewshed, Cut beams, Access reasons), saved with the other 3D layer settings.
- **Ground emitter Properties, AzElMask page:**
  - "Show viewshed in 3D" checkbox;
  - height mode (SUT altitude / Fixed MSL / Fixed AGL);
  - height (m);
  - the mask status line.
- **New marker fields:** `viewshed_on`, `viewshed_mode` and `viewshed_height_m`. They are stored in the database and in scenario files, through the same path `facing_deg` uses.

## 8. Performance targets

| What | Target |
|---|---|
| Build one table (600 km, level-1 DTED) on the worker thread | ≤ 1.5 s |
| GUI tick stall caused by a build in progress | ≤ 5 ms |
| Load a cached table | ≤ 50 ms |
| `required_elevation_deg` | ≤ 20 µs a call |
| Tick at 64 emitters with tables and body masks | within 10% of E1's measured tick |
| Viewer frame, viewshed with 16 emitters at 1080p | ≤ +3 ms |
| Viewer frame, fence and cut beams | ≤ +1 ms |
| Body-mask generation, 50k triangles | ≤ 5 s on a worker thread |

Each target is measured by a check script (min of N runs) and recorded in the PROGRESS_LOG entry.

## 9. Testing

**Python check scripts** (`tests/check_*.py`, plain asserts, printing `*_OK`):

- **`check_terrain_mask.py`:**
  - a flat sea-level table matches the analytic horizon;
  - a synthetic ridge grid gives the right blocked/visible results, ridge point and `cut_range_m`;
  - a near target in front of a far ridge is visible;
  - the parked mast case (100 m mast, 50 m target 600 m away, flat ground) is visible;
  - the vectorised and scalar `heights_m` agree;
  - the old and new engines agree on smooth terrain to 0.05°;
  - the timing targets are met.
- **`check_mask_cache.py`:** round-trip, key changes on DTED change, the cap, recovery from corrupt files, and atomic writes.
- **`check_mask_builder.py`:** superseded requests are dropped; the straight-line fallback is used while building; `mask_ready` is delivered (offscreen Qt).
- **`check_body_mask.py`:**
  - presets;
  - CSV import and errors;
  - the STK fixture import against known cells;
  - `.ac` generation on a synthetic box model (known blocked solid angle) and the `ignore_within_m` rule;
  - dict round-trip and validation;
  - `body_direction` with heading, pitch and roll.
- **Detection gates:** radar, sensor, RWR and comm-link body gates and reasons; `blocked_at` set for terrain.
- **UI checks:** the Reason column, Export Results (.xlsx and .csv), ridge markers, and the Properties pages. These are offscreen, and any MainWindow uses a temporary `db_path`.
- **`check_view3d_feed.py` extended:** the `masks` message, `body_masks`, access `reason`/`ridge`, and the new layers.

**Viewer:**
- Catch2: `.fcmask` reading, `cutRange`, `fencePoint`, the body-frame conversion and the access reason colours.
- `--selftest` builds the fence, cut beams and the viewshed program on a fixture.

**Regression report (`tests/e3_regression_report.py`):**
- runs the old engine (kept as `tests/legacy_azel_mask.py`, a copy of today's class) and the new one over every saved scenario in the project, at a fixed SUT track;
- writes `certification/e3_regression_report.md`, listing every access result that flipped, with bearing, range and cause: beyond the old 50 km cap, finer sampling, or a body mask.

## 10. Documents

- **Code walkthrough records** in `certification/code_walkthrough/` for every new or changed module (DO-178C format as before), plus INDEX rows. Comments throughout say what the code does and how.
- **HOW_TO_USE:** a new "Terrain and Body Masking" section.
- **PROGRESS_LOG:** a session entry.
- **INSTALL.md:** a note that `mask_cache/` lives in the user-data folder and can be deleted safely.

## 11. Risks the plan checks first

1. **osgEarth 3.8 terrain shader injection:** where a `VirtualProgram` on the terrain surface stateset can read view-space position. This is spiked in the first viewer task. Fallback: a custom `osgEarth::VisibleLayer` with its own shader.
2. **`R32F` texture arrays on the NVIDIA driver** with `OSGEARTH_REX_NO_POOL=1`.
3. **GIL stalls from the builder.** If chunking does not keep the tick stall at or under 5 ms, the builder moves to a single worker process (`ProcessPoolExecutor`) that reopens the DTED memmaps.
4. **User-data folder location for the installed build.** The plan finds where the database lives in installed mode and puts `mask_cache/` beside it.

## 12. Decisions made while writing this spec (open to change)

- **Mask range:** the radio horizon to a 20 km target, rather than "the emitter's longest attachment range". It covers every possible access, and editing a radar never forces a rebuild.
- **Body masks default to none** on every attachment, so no existing result changes until a mask is added. The presets are offered per owner kind.
- **The 2D map** shows reasons as ridge × markers plus the table's Reason column. It has no access lines to attach tooltips to.
- **"Excel export"** is a new Export Results button for the Emitters table. The flight-log export does not carry detection results.
- **No terrain cut for airborne beams**, and the 2D GPU viewshed is unchanged.

## Amendments (from the implementation plan, `docs/superpowers/plans/2026-12-17-terrain-body-masking-e3.md`)

1. **Earth model module.** `fgcore/los/earth_model.py` holds the Earth constants and `curvature_drop_m` / `elevation_angle_deg`. `engine.py` re-exports them, so old imports still work and there is no import cycle with `terrain_mask.py`.
2. **Body frame for ground platforms (section 5).** Ground platforms keep `heading_deg=None` and get a new `EndState.facing_deg`. Setting their heading would change the SUT radar's RCS aspect for them. The body frame heading is the heading for airborne ends and the facing for ground ends.
3. **Viewshed range (sections 7.1, 7.3 and 7.6).** The `masks` entry carries `viewshed.range_m`: the emitter's range ring when it has one, else the table's reach. The tint, the gap colour and the fence stop there, so a 600 km table does not tint 600 km of ground.
4. **Nearer bearing.** `ridge_point` and `cut_range_m` use the nearer of the two table bearings. Only `required_elevation_deg` blends between them. The viewer does the same.
5. **CSV body masks (section 4.5).** The format is boxes, `az_min,az_max,el_min,el_max`, with azimuth running clockwise from `az_min` to `az_max`. It replaces the per-azimuth interval rows.
6. **Old site-without-DTED shortcut removed.** Tables always sample terrain along every bearing. `has_terrain` is used for the summary text only. This is one of the regression report's causes.
7. **Cache folder (section 3.5, risk 4).** `mask_cache/` lives beside the database (`Path(db_path).parent`) and is git-ignored.
8. **STK `.bmsk` frame (section 4.5).** Local azimuth runs from LocalX toward LocalY = LocalZ × LocalX. Local elevation is positive toward LocalZ. Vertices are in STK's body frame (z down).
9. **Marker viewshed storage (section 7.7).** It is one JSON `TEXT` column `viewshed` (`{"on", "mode", "height_m"}`) on `map_markers`, carried in scenario emitter dicts, rather than three columns.
