# Code Walkthrough: model files and beam volumes for the 3D View (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 155 (`fgcore/view3d/models.py`) + 104 (`fgcore/view3d/beams.py`), counted with `wc -l`.
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

Two small modules turn FlightCore data into things the viewer can draw.

- `models.py` answers "which 3D model file does this object use?". It reads FlightGear's own files (a `.ac` model, an XML wrapper around one, an aircraft's `-set.xml`) from local disk and returns a plain dict the viewer loads: the final `.ac` path and a position and attitude offset. Nothing is downloaded or created.
- `beams.py` turns an enabled radar or sensor attachment into the `beams` entries of the `state` message: cones and sectors with an azimuth, an elevation and a range. It reuses the maths the 2D map's wedges already use (`fov_wedge`, `beam_direction`, `scan_coverage`, `sensor_boresight`, `beamwidths_deg`) and adds elevation. No new radar or sensor physics is written here.

Both are pure functions with no Qt. `MainWindow.view3d_scene` calls `resolve_model` and `sut_model`; `MainWindow.view3d_state` calls `beam_shapes` ([view3d_panel_controller.md](view3d_panel_controller.md)). `scene_feed.py` puts their results into messages ([view3d_scene_feed.md](view3d_scene_feed.md)). The viewer end of the model offsets is in [view3d_geometry_smoothing.md](view3d_geometry_smoothing.md) (`modelOffsets`) and [view3d_objects_camera.md](view3d_objects_camera.md); the end of the beam shapes is in [view3d_overlays.md](view3d_overlays.md). The whole design is in [view3d_overview.md](view3d_overview.md).

## 2. Walkthrough

### 2.1 `models.py`

**Module level (lines 1-24).** `_MAX_WRAPPER_DEPTH = 3` is how many XML wrappers may be followed, one inside another. `_OFFSET_TAGS` pairs each result key with its XML tag: `x_m`/`x-m`, `y_m`/`y-m`, `z_m`/`z-m`, `heading_deg`/`heading-deg`, `pitch_deg`/`pitch-deg`, `roll_deg`/`roll-deg`. The module's docstring lists what is ignored: animations, sub-models (`<model>` children) and their offsets; E1 draws the static model.

**`_zero_offsets()` (line 27).** A fresh dict of the six offset keys, all `0.0`; it now has a docstring saying so (final review fix M5).

**`_read_offsets(root)` (line 31).** Reads the wrapper's own top-level `<offsets>` block (`root.find("offsets")`, so a `<model><offsets>` of a sub-model is not read). Each tag found is parsed with `float`; a missing tag is 0; text that is not a number logs a warning and leaves that value 0.

**`_find(path, base_dir, fg_root)` (line 47).** Turns a path into an existing file. An absolute path is returned if it is a file, else None. A relative path is tried relative to `base_dir` (the wrapper's own folder), then relative to `fg_root`, as FlightGear resolves it; the first that is a file is returned, normalised. An empty folder string is skipped.

**`_resolve_file(path, fg_root, depth)` (line 60).** For an existing file. A path not ending in `.xml` is the model itself: backslashes become `/` and the offsets are all zero. For an XML file: at `depth >= 3` a warning is logged and the result is None; otherwise the file is parsed with `xml.etree.ElementTree` (a `ParseError` or `OSError` logs a warning and gives None). The wrapper's `<path>` text is found with `_find` (wrapper's folder first, then `fg_root`); a missing inner model logs a warning and gives None. The inner file is resolved recursively with `depth + 1`; the result is the inner path with each offset equal to the inner result's offset plus this wrapper's own. Offsets of nested wrappers are therefore added, not composed as transforms (see section 3).

**`resolve_model(path, fg_root)` (line 86, decorated `@lru_cache(maxsize=256)`).** The public entry. An empty path gives None. `_find(path, "", fg_root)` finds the file (absolute, or relative to `fg_root` only); not found logs a warning and gives None. Otherwise `_resolve_file(found, fg_root, 0)`. The result is `{"path", "x_m", "y_m", "z_m", "heading_deg", "pitch_deg", "roll_deg"}` or None. The viewer draws a coloured ball for None. The cache keeps the answer for the life of the process, including None, and hands the same dict object to every caller.

**`_set_files(aircraft_id, fg_root, extra_dir)` (line 100).** Every `<aircraft_id>-set.xml` directly inside a folder under `fg_root/Aircraft/` and under `extra_dir/` (FlightGear's own aircraft layout). Folder names are sorted, so the order is stable; a missing base folder is skipped.

**`_model_path_in(set_file, depth)` (line 114).** The `sim/model/path` text of a `-set.xml`. An unreadable file gives None. The file's own `sim/model/path` wins; otherwise, if the root has an `include=` attribute and `depth < 3`, the included file (relative to the set file) is read the same way. This is how the c172p's `c172p-main.xml` is reached.

**`sut_model(aircraft_id, fg_root, extra_dir)` (line 132, `@lru_cache(maxsize=16)`).** The model of the aircraft FlightGear is launched with. An empty id gives None. For each set file found, it takes the model path and tries it as written (relative to `fg_root`), then, when the path starts with `Aircraft/<folder>/`, the same file under the set file's own folder (so an aircraft kept outside `FG_ROOT` still resolves). The first `resolve_model` that returns a result is the answer. Nothing found logs a warning and gives None. Cached for the session, None included.

### 2.2 `beams.py`

**Module level (lines 1-32).** `RADAR_COLOUR = [0.95, 0.3, 0.25]` and `SENSOR_COLOUR = [0.3, 0.85, 0.55]` (red-orange and green, linear RGB 0 to 1). `_MAX_CONE_HALF_DEG = 89.9`: a cone wider than that is drawn at 89.9, because a "cone" of 90 or more is not a cone. `_SECTOR_EL_CENTRE_DEG = 45` and `_SECTOR_EL_HALF_DEG = 45`: a sector antenna covers the sky above its azimuth sector, horizon (0 degrees) to zenith (90).

**`_shape(owner_id, attachment_id, shape, faint, az, half_az, el, half_el, range_m, colour)` (line 35).** Builds one `state.beams` entry as a dict: the owner (`"sut"` or the marker id as text), the attachment id, `"cone"` or `"sector"`, the `faint` flag, `az_deg` (wrapped to 0..360 and rounded to 0.001 degree), `half_az_deg`, `el_deg`, `half_el_deg` (rounded to 0.001 degree), `range_m` as float, and the colour list.

**`_radar_shapes(owner_id, attachment, observer, now_s, ref_az_el, antenna, radius_m)` (line 43).** A radar's volumes. The antenna used is the resolved one passed in, or the radar's own embedded antenna when None.
- Not a pattern antenna (`is_pattern_antenna` false): the antenna is a sector or all-round. `fov_wedge` gives the azimuth centre and half width, or None for all-round (no shape). The result is one `"sector"`, not faint, with elevation centre 45 and half 45.
- A pattern antenna: `beam_direction` (where the beam points at `now_s`, from the radar's pointing mode and `ref_az_el`) and `beamwidths_deg` (its -3 dB azimuth and elevation widths at the radar's frequency) are computed. If either raises `ValueError`, `OverflowError` or `ZeroDivisionError`, the radar gives no shapes (the 2D map draws nothing for such a radar either). When the direction is known and the azimuth width is under 360 degrees, a `"cone"` is added at that azimuth and elevation, half widths each capped at 89.9. When the antenna scans (rotating or sector scan, `is_scanning`), `scan_coverage` gives the arc swept in a full scan and a `"sector"` with `faint = True` is added at the beam's own elevation (`boresight_elevation`), with half elevation of the beam's half width capped at 90.

**`_sensor_shapes(owner_id, attachment, observer, now_s, ref_az_el, radius_m)` (line 73).** `sensor_boresight` gives the direction (None when a targeted sensor has no target yet: no shape). A conic field of view with a half angle of 180 degrees or more gives no shape (it sees everywhere); otherwise one `"cone"` with that half angle (capped at 89.9) in both directions. A rectangular field of view gives one `"sector"` with its horizontal and vertical half angles.

**`beam_shapes(owner_id, attachment, observer, now_s, ref_az_el, antenna, radius_m)` (line 90).** The public entry. A disabled attachment, or one with no id, gives `[]`. A radar goes to `_radar_shapes`, a sensor to `_sensor_shapes`; every other attachment type (antenna, transmitter, receiver) gives `[]`. `now_s` is FlightCore's simulation time, so a rotating antenna's beam is where it is in the scenario, not on the wall clock. `radius_m` is how far the volume reaches (`MainWindow` passes the owner's range ring in metres, or a sensor's own maximum range).

## 3. Known limitations

- Nested XML wrappers add their offsets (`result[key] + own[key]`). A real composition would rotate the inner wrapper's translation by the outer wrapper's heading, pitch and roll. Only a wrapper with both a rotation and an inner translation shows the difference (Task 8 minor, deferred).
- `lru_cache` on `resolve_model` and `sut_model` holds each answer for the whole run of FlightCore, including a None for a missing file, and returns one shared mutable dict. A model file added or fixed while FlightCore runs is picked up only after a restart. The viewer's own model cache is also never emptied (see [view3d_overview.md](view3d_overview.md), section 5).
- Model paths are not confined to `fg_root` or the custom aircraft folder: an absolute path in a wrapper's `<path>` or in a setting is opened as written. The files are read, not run.
- Animations, sub-models and a sub-model's offsets are ignored, so a model with moving parts or with parts added by `<model>` children is drawn as its static `.ac` only.
- `sut_model` uses the first `<aircraft_id>-set.xml` (searching `fg_root/Aircraft` first, folders in sorted order, then the custom folder) whose model resolves; two aircraft folders with the same id are not told apart.
- The beam volumes draw each radar or sensor from its owner's origin; attachments have no mount offset in FlightCore's model. A beam's reach is a cone or sector to `range_m` with no terrain masking (E3).
- `_valid_beam` in `scene_feed.py` checks the numbers in a shape but not its `colour` list; a bad colour would make `send` refuse the whole state message (the colours are module constants, so it cannot happen today).
- The check for real FlightGear models in `tests/check_view3d_feed.py` runs only when a hard-coded `FG_ROOT` folder exists on the PC and is silently skipped otherwise. There are no tests for a broken XML file, a wrapper nested more than 3 deep or a wrapper that names itself.
- No requirement IDs trace to these files (see `INDEX.md`'s scope-gap note).

## 4. Verification

`tests/check_view3d_feed.py` (259 lines, no Qt, no database; prints `VIEW3D_FEED_OK`):
- Section 1 (model resolving) builds temporary `.ac` and XML files: a plain `.ac` gives six zero offsets and a forward-slash path; a wrapper path is resolved against `FG_ROOT`, its top-level offsets `x 1.5`, `z -0.5`, heading 180, pitch -3 are returned and a sub-model's `<offsets><x-m>99</x-m>` is not; a wrapper inside a wrapper adds `y 2`; an empty path, a missing wrapper and a missing file give None. When the real FlightGear data is present, `Models/Aircraft/F-15-lowpoly.xml` resolves to its `.ac`, `sut_model("c172p", …)` reaches `c172-common.ac` through `c172p-main.xml` with pitch -3, and an unknown aircraft gives None.
- Section 2 (beam volumes) checks a rotating radar (a cone of 1.5 degree half angle at the beam's azimuth plus a faint sector of 180 degree half width), a sector radar (`sector`, 30 degrees centre and half width, elevation 45/45), an all-round radar (nothing), a conic sensor on an aircraft (a fixed azimuth is nose-relative: heading 90 + 10 = 100), a rectangular sensor, a 180 degree cone (nothing), a targeted sensor with no target (nothing) and with a target (az 200, el 12).
- The 2 ms state budget (section 7 of that file) runs 64 rotating radars' `beam_shapes` inside the timed tick. Measured on this PC: minimum 1.20 ms for the 5-batch run recorded in the Task 8 report; 1.06 to 1.13 ms earlier ([view3d_scene_feed.md](view3d_scene_feed.md) has the full figure).
- `beam_shapes` is also checked against the live viewer's rendering only by the viewer's own self-test (`--selftest`, see [view3d_selftest.md](view3d_selftest.md)), which builds beams from its own test scene; no check feeds `beam_shapes` output to the C++ parser.

## 5. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- Both modules are pure functions with no Qt, so they run in the Python checks without a window and are cheap to call from the 10 Hz state tick (64 rotating radars' `beam_shapes` fit the 2 ms budget, 1.06 to 1.20 ms measured).
- `beams.py` reuses the 2D map's `fov_wedge`, `beam_direction`, `scan_coverage`, `sensor_boresight` and `beamwidths_deg`, so the 3D volume follows the same radar and sensor maths as the 2D wedge and no new physics was written.
- `resolve_model` follows XML wrappers up to `_MAX_WRAPPER_DEPTH = 3`, tries the wrapper's folder before `fg_root` as FlightGear does, and returns None with a logged warning for a missing or broken file, so the viewer draws a coloured ball instead of failing.
- `sut_model` follows a `-set.xml` `include=` chain and also resolves aircraft kept outside `FG_ROOT`, so the c172p model is found through `c172p-main.xml`.
- `beam_shapes` uses FlightCore's simulation time `now_s`, so a rotating antenna's beam is where it is in the scenario, not on the wall clock.
- A radar whose beam direction or width cannot be computed gives no shape (`ValueError`, `OverflowError`, `ZeroDivisionError` are caught), like the 2D map, and an all-round antenna or a 180-degree cone gives no shape.
- Cone half angles are capped at 89.9 degrees, so a "cone" never reaches 90 degrees and breaks the mesh.

**Cons and limits**

- Nested XML wrappers add their offsets instead of composing them as transforms, so a wrapper with both a rotation and an inner translation is placed wrongly (deferred).
- `lru_cache` on `resolve_model` and `sut_model` keeps each answer for the whole run (including None) and shares one mutable dict, so a model file fixed while FlightCore runs is picked up only after a restart.
- Model paths are not confined to `fg_root` or the custom aircraft folder; an absolute path in a wrapper is opened as written (the files are only read).
- Animations, sub-models and their offsets are ignored, so a model with moving parts is drawn as its static `.ac` only.
- `sut_model` takes the first `<aircraft_id>-set.xml` whose model resolves, so two aircraft folders with the same id are not told apart.
- Beams start at the owner's origin because attachments have no mount offset in FlightCore's model, and `beam_shapes` returns uncut cones and sectors; terrain and body cutting happens later in the viewer.
- `_valid_beam` in `scene_feed.py` does not check the `colour` list, and the real-model check in `tests/check_view3d_feed.py` runs only when a hard-coded `FG_ROOT` exists; broken XML, a wrapper nested over 3 deep and a self-naming wrapper have no tests.
