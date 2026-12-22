# Code Walkthrough: the scene and state messages and edit validation (sub-project E1)

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 279 (`fgcore/view3d/scene_feed.py`), counted with `wc -l` (242 when first written; E3 added 48 and removed 11).
**Requirements traced (if any):** None currently tagged — no `BASELINE_REQUIREMENTS.md` REQ-* entries cover the 3D View. See `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

`scene_feed.py` is the one place where FlightCore's data becomes the two messages the viewer is fed, and where the one message the viewer may send back with side effects (an `edit`) is checked before anything is changed. It holds no state and imports no Qt: `MainWindow` gathers plain snapshots (`SceneInputs` every 0.5 s, `StateInputs` every 100 ms) and these functions turn them into dicts. That is why `tests/check_view3d_feed.py` can check all of it without a window or a database.

- `scene`: what exists and rarely changes: the SUT, every emitter with its model, routes, imagery folders, toolbar toggles, trail length. Moving objects carry no position here.
- `state`: what changes every tick: poses of the SUT and aircraft, the beams, the access lines.
- `validate_edit`: "Nothing the viewer sends is trusted" (the module docstring). The viewer's `edit` message is checked here, then applied by `MainWindow.view3d_edit` through the same code as the Properties window's Apply.

Field-by-field tables of both messages, with the C++ parser's matching rules, are in [view3d_overview.md](view3d_overview.md) (section 2) and [view3d_messages_link.md](view3d_messages_link.md). The callers are in [view3d_panel_controller.md](view3d_panel_controller.md).

## 2. Walkthrough

### 2.1 Module level (lines 1-37)

- `_FT_TO_M = 0.3048`.
- `KIND_NAMES` maps FlightCore's four emitter kinds to the viewer's names: static to `"facility"`, airborne to `"aircraft"`, marine to `"marine"`, ship to `"ship"`.
- `EDITABLE_KINDS = {"facility", "marine", "ship"}`: ground and sea objects can be dragged and turned in 3D; the SUT and aircraft follow FlightGear and their patterns (spec section 7).
- `DEFAULT_LAYERS`: `beams`, `access`, `trails`, `routes`, `labels` true; `rings` `"off"`; `edit` false.
- `SUT_ROUTE_ALT_STEP_FT = 500.0` (plan ruling 6).

### 2.2 `EditRejected` (line 40)

A `ValueError` subclass: an edit FlightCore will not apply. Its message says why; the controller logs it and shows "Not applied: …".

### 2.3 Dataclasses `SutState`, `SceneInputs`, `StateInputs` (lines 45, 57, 76)

Plain containers. `SutState`: lat, lon, altitude in metres above MSL, heading, pitch, roll (degrees). `SceneInputs`: the emitter markers, a marker-id to model-dict (or None) map, the SUT's name and model, the routes (`(owner id, [(lat, lon, alt_m), …])`), the basemap and labels folders, the layers dict, the trail length in seconds and the default mast height. `StateInputs`: the time `t`, the SUT state (or None), the airborne emitters' state dicts by marker id (from `MainWindow._airborne_emitter_state`: lat, lon, `altitude_ft`, `heading_deg`, optional `pitch_deg`, `bank_deg`), the beam dicts and the access dicts.

### 2.4 `route_points(latlons, alt_m)` (line 88) and `sut_route_alt_m(altitude_ft)` (line 93)

`route_points` adds one altitude to a 2D route's `(lat, lon)` points. `sut_route_alt_m` rounds the SUT's altitude to the nearest 500 ft and converts to metres. It uses Python's `round`, which rounds exact halves to the even integer, so 1250 ft gives 1000 ft, not 1500 ft (a Task 8 minor).

### 2.5 `_finite_numbers(entry, keys)` (line 98)

True when every `entry[key]` is a real finite number: `None`, a bool, a string, NaN and infinity all fail. The viewer rejects a whole `state` message over one bad value, so `build_state` uses this to drop just the bad entry. Fast path: a value whose class is exactly `float` (nearly every value) needs only `math.isfinite`. Anything else (an `int`, `None`, a `bool`, a float subclass) takes the full test: not a bool, an `int` or `float`, and finite. The fast path exists because the check runs about 450 times per tick and the 2 ms budget is tight.

### 2.6 `_valid_pose`, `_valid_beam`, `_valid_access` (lines 120, 125, 130)

With `_POSE_KEYS` (lat, lon, alt_m, heading_deg, pitch_deg, roll_deg) and `_BEAM_KEYS` (az_deg, half_az_deg, el_deg, half_el_deg, range_m):
- `_valid_pose`: the six numbers are finite, latitude is within -90..90 and longitude within -180..180 (the C++ parser rejects a moving-object position off the Earth).
- `_valid_beam`: the five numbers are finite (the colour list is not checked).
- `_valid_access`: `pd` is None or a finite number.

### 2.7 `_object(marker, model, default_mast_height_m)` (line 135)

One emitter as a scene object. An aircraft (`moving`) gets `lat`, `lon` `None` (its position comes in `state`) and mast height 0; every other kind gets the marker's position and its mast height, or the default when the marker has none. `facing_deg` is the marker's, or 0.0 when it has none. `range_m` is `range_km * 1000`, or None when the marker has no range. `model` is the resolved model dict or None. `editable` is true for `facility`, `marine`, `ship`. `alt_m` is always None in the scene.

### 2.8 `build_scene(inputs)` (line 152)

The `scene` message. The SUT comes first, as an object with id `"sut"`, kind `"sut"`, no position, `editable` false and the SUT's model. Each emitter marker that has an id and a kind in `KIND_NAMES` follows, in the order given. Each route with at least two points becomes `{"owner_id", "points": [{"lat", "lon", "alt_m"}, …]}`. The message also carries `basemap`, `labels_dir`, a copy of the layers dict and `trail_seconds` as a float. Marker positions are not checked for finite values here: a NaN position would make `send` refuse the whole scene (logged once per message type), which fails safe (nothing is drawn wrongly) but leaves the previous scene on screen.

### 2.9 `build_state(inputs)` (line 169)

The `state` message. The SUT's pose, if there is one, then each airborne emitter's: altitude `altitude_ft * 0.3048`, `pitch_deg` from the dict or 0, `roll_deg` from its `bank_deg` or 0. The three lists are then filtered through `_valid_pose`, `_valid_beam` and `_valid_access`, each entry on its own, so one bad aircraft does not stop the frame. `t` is `time.monotonic()` in seconds, as set by `MainWindow`; the viewer smooths by its own receive time (see [view3d_overview.md](view3d_overview.md), trace 1).

### 2.10 `access_entries(readouts, attachments_by_owner)` (line 189)

One access line per platform attachment (an owner that is a marker, not the SUT) that has a detection result this tick: `{"emitter_id", "attachment_id", "target_id": "sut", "detected", "pd"}`. The SUT's own attachments draw none (their targets are platforms, which the 2D map already shows). An attachment with no readout gives no line. `MainWindow.view3d_state` passes an empty list when there is no SUT telemetry, so lines stop when FlightCore disconnects.

### 2.11 `_number(message, key)` (line 208)

`message[key]` as a finite float. A bool, a string, a missing key, NaN or infinity raises `EditRejected("<key> is not a number: …")`. A very large Python integer (hundreds of digits) raises `OverflowError` from `math.isfinite` or `float()` instead, which `EditRejected` does not cover (see section 3).

### 2.12 `validate_edit(message, markers_by_id)` (line 429)

Returns `(marker id, fields)`. In order:
1. `id` must be a string of digits; else `EditRejected("bad object id …")`. A non-ASCII digit such as `"²"` passes `isdigit` and then fails `int()` with `ValueError` (see section 3).
2. The id must name a known marker (`no object N`).
3. The marker's kind must be editable (`<name> can't be moved or turned in 3D`). The SUT (not digits) and aircraft are refused here.
4. If `facing_deg` is in the message, the result is `{"facing_deg": value % 360.0}`.
5. Otherwise, if `lat` or `lon` is present, both must be finite numbers on the Earth (latitude -90..90, longitude -180..180) and the result is `{"lat", "lon"}`, each rounded to 6 decimals (about 0.1 m; line 450), the precision the Properties form's spin boxes keep. Bug-hunt fix (2026-12-22): before, the viewer's full-precision position was stored, so a later Apply of only the name wrote the form's rounded value back, moved the object a few centimetres and dropped its horizon mask; `tests/check_view3d_bugfixes.py` check 4.
6. Otherwise `EditRejected("the edit changes nothing")`.

### 2.13 `scene_text(scene)` (line 239)

(Its docstring said MainWindow decides whether to resend the scene; it is `View3DController`, and the comment now says so: final review fix M5.)

The scene as compact JSON with sorted keys. Equal scenes give equal text, which is how `View3DController` decides whether to resend (changed text, or a forced send). It uses the default `allow_nan`, so a NaN would be written as the token `NaN` here and caught later by `ViewerLink.send`.

## 3. Known limitations

- `validate_edit`: a digit-only id like `"²"` raises `ValueError` and a huge integer for `lat` or `lon` raises `OverflowError`; neither is `EditRejected`, so the controller's `except EditRejected` would not catch them. The viewer only sends ids it was given and numbers it computed, so this needs a hostile viewer (Task 8 minor, deferred).
- `facing_deg % 360.0` can return exactly `360.0` for a tiny negative value (floating-point rounding). The viewer sends 0 up to under 360 after rounding, so it does not occur in practice (Task 8 minor).
- The scene's `facing_deg` and the state's `heading_deg` are not wrapped to 0..360; the viewer accepts any finite value.
- `build_scene` does not check marker positions, facings or ranges for NaN or infinity. The whole scene is then refused by `send` (once-per-type warning) and the viewer keeps its last scene (Task 8 minor).
- `_valid_beam` does not check the `colour` list.
- `sut_route_alt_m` rounds halves to even (1250 ft gives 1000 ft).
- No test feeds real `build_scene` or `build_state` output to the C++ parser; the two sides are matched by the field tables in the overview (verified entry by entry in the Task 8 review: zero mismatches against `messages.cpp`).
- No requirement IDs trace to this file (see `INDEX.md`'s scope-gap note).

## 4. Verification

`tests/check_view3d_feed.py` (259 lines, no Qt, no database; prints `VIEW3D_FEED_OK`):
- Section 3 builds a scene from four markers (static with mast 12 m and facing 45, airborne, marine with no mast and no range, ship with no facing): the key sets of the message and of each object, the order `sut, 5, 6, 7, 8`, an aircraft with no position and not editable, the default mast height 10 m for the marine marker, `range_m` 40000.0, facing 0.0 for a marker with none, a route with one point dropped, layers equal to `DEFAULT_LAYERS`, `scene_text` equal for a round-tripped copy, `route_points` and the 500 ft rounding (5240 ft to 5000 ft, 5260 ft to 5500 ft).
- Section 4 builds a state: the SUT pose and an aircraft whose 10000 ft became 3048 m and whose bank 25 became roll 25; no SUT gives no moving entry. A mixed case with a NaN altitude, a NaN latitude, a latitude of 95, a beam with a NaN half elevation and an access entry with a NaN `pd` leaves only the good aircraft, the good beam and the access entry with `pd` None, and the result passes `json.dumps(..., allow_nan=False)`.
- Section 5: `access_entries` gives one line for owner 5 (detected, Pd 0.87) and one for owner 6 (not detected, Pd None), none for the SUT's own attachment.
- Section 6: a facility position, a ship facing of 370 wrapped to 10, and nine refused edits (unknown id, aircraft, the SUT, latitude 91, longitude 181, a bool latitude, NaN facing, no change, an integer id).
- Section 7, the 2 ms budget: 64 rotating radars' beams, a state with the SUT, 64 aircraft, 128 beams and 64 access entries, built and turned into JSON, timed as 5 batches of 200 ticks and judged on the fastest batch. Measured on this PC: minimum 1.20 ms in the final run (Task 8 report), 1.06 to 1.13 ms before the validation helpers were added, 1.45 ms once with them first added, and one 2.626 ms reading on a busy PC that made the check flaky and led to the best-of-5 rule. The overview's trace uses the 1.14 ms median from the Task 9 run of the same check.

## 5. E3 update (terrain and body masking)

- **Layers.** `DEFAULT_LAYERS` (line 37) gains `fence` (off), `viewshed` (off), `cut_beams` (on) and `access_reasons` (on).
- **Body masks in `scene`.** `SceneInputs.body_masks` (line 78) maps a marker id, or `"sut"`, to `[{"attachment_id", "bits"}]`, the base64 bit strings `MainWindow` encodes (`_body_mask_bits`). `_object(marker, model, default_mast_height_m, body_masks)` (line 144) adds `"body_masks": [...]` to each object (line 160); the SUT object gets the `"sut"` entry (line 170). Owners without a mask send an empty list.
- **Access reasons.** `_valid_access` (line 136) now also requires a `ridge` (when present) to have finite `lat`, `lon`, `alt_m`; a bad entry is dropped on its own as before. `access_entries` (line 202 on) adds `"reason": REASON_KIND.get(readout.reason, "other")` (line 218) and `"ridge": {"lat", "lon", "alt_m"}` from the readout's `blocked_at` or `null` (line 219).
- **`build_masks(entries)`** (line 227, with `_VIEWSHED_MODES` at 224): the new `masks` message `{"type": "masks", "emitters": [{"id", "file", "viewshed": {"on", "mode", "height_m", "range_m"}}]}`. An entry whose mode is not sut/msl/agl, whose `on` is not a bool, whose height or range is not finite, or whose file is not text is dropped with a logged warning, so one bad emitter never stops the message (the same policy as `build_state`).
- **Tests:** `tests/check_view3d_feed.py` (extended): the layers, body masks per object, reason and ridge on access entries (and a non-finite ridge dropped), `build_masks` including the dropped cases.

## 6. Pros and cons

The strengths of this design, and its costs and limits as the code stands at master d24a01a2.

**Pros**

- `scene_feed.py` holds no state and imports no Qt, so `build_scene`, `build_state` and `validate_edit` are checked without a window or a database.
- `build_state` filters each pose, beam and access entry on its own through `_valid_pose`, `_valid_beam` and `_valid_access`, so one bad aircraft (a NaN altitude, latitude 95) does not stop the frame; the result passes `json.dumps(..., allow_nan=False)`.
- `validate_edit` trusts nothing from the viewer: it checks the id is digits and a known marker, the kind is facility, marine or ship, and the numbers are finite and on the Earth, and it refuses an edit that changes nothing; nine refusal cases are tested.
- `validate_edit` rounds a dragged position to the Properties form's 6 decimals, so the stored position and the form agree and a later Apply of another field changes nothing else; `build_terrain_ui` keeps the message under a 50,000-point budget, so a big brush edit still reaches the viewer.
- `scene_text` is compact JSON with sorted keys, so equal scenes give equal text and the controller can skip an unchanged resend cheaply.
- The `_finite_numbers` fast path (a value whose class is exactly `float` needs only `math.isfinite`) keeps the check, which runs about 450 times per tick, inside the 2 ms budget; 64 rotating radars with 128 beams and 64 access entries took a minimum of 1.20 ms.
- The timing check uses the fastest of 5 batches of 200 ticks, which made it stable on a busy PC after one 2.626 ms outlier made it flaky.
- E3 added `build_masks` with the same drop-one-bad-entry policy, and E2 added `validate_terrain_message` with the same limits as the viewer's parser, so FlightCore drops a message the viewer would refuse.
- The E1 message field tables in the overview were matched against `messages.cpp` entry by entry in the Task 8 review with zero mismatches.

**Cons and limits**

- `validate_edit` lets a digit-only id like `"²"` or a huge integer for `lat` or `lon` raise `ValueError` or `OverflowError`, which the controller's `except EditRejected` would not catch; this needs a hostile viewer (deferred).
- The `build_terrain_ui` budget thins outlines evenly, so a big brush edit's 3D outline is coarser than its 2D one; each line keeps at least 2 points, so more than 25,000 lines can still pass the budget (then `ViewerLink.send` refuses the line, logged, rather than the viewer dropping it).
- `facing_deg % 360.0` can return exactly `360.0` for a tiny negative value; the viewer's rounding makes this not occur in practice.
- `build_scene` does not check marker positions, facings or ranges for NaN or infinity, so one bad marker makes `send` refuse the whole scene (warned once per type) and the viewer keeps its last scene.
- `_valid_beam` does not check the `colour` list, and `facing_deg` and `heading_deg` are not wrapped to 0..360.
- `sut_route_alt_m` rounds halves to even, so 1250 ft gives 1000 ft, not 1500 ft.
- No test feeds real `build_scene` or `build_state` output to the C++ parser; the two sides match by the field tables, and the 2 ms budget reading depends on the PC.
- `access_entries` draws no line for the SUT's own attachments, and `MainWindow.view3d_state` passes no access entries while there is no SUT telemetry, so lines vanish when FlightCore disconnects.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 tasks 6 and 10. New in `fgcore/view3d/scene_feed.py` (162 lines):

- `build_terrain(imports, tiles)`: the `terrain` message, imports as `{id, files}` (top first) and tiles as `{file, ti, tj}` (grid indices, which give the bounds without float drift).
- `terrain_changed_area(last, message)`: the area to redraw (`None` for everything, `False` for no change); a tile re-baked under a new file name counts as changed.
- `validate_terrain_message(message)`: the same limits as the viewer's parser (`ti` within +/-1600, `tj` within +/-3600, `changed` four finite numbers with west < east and south < north), so FlightCore drops a message the viewer would refuse.
- `build_terrain_ui(...)` (line 351), `validate_terrain_gesture`, `validate_terrain_move`: the `terrain_ui` message (open state, gesture, outlines; outlines past 500 are dropped, and a line past 2000 points is thinned). When the lines together hold more than `MAX_TOTAL_POINTS` (50,000, line 337; about 2 MiB of JSON) every line is thinned by the same factor, keeping its first and last point and at least 2 (bug-hunt fix, 2026-12-22: a brush edit draws one line per stroke, and about 62 long strokes made a line over the viewer's 4 MiB limit, which it dropped unread, freezing the 3D terrain tools; `tests/check_view3d_bugfixes.py` check 3 sends a 400,000-point brush edit in 1.65 MiB) and the checks on the viewer's replies, which raise `EditRejected` with the reason.
- **Checks.** `tests/check_view3d_feed.py` (`VIEW3D_FEED_OK`).
