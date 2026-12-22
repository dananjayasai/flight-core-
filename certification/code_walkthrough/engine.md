# Code Walkthrough: `fgcore/los/engine.py`

**Status:** Draft — informal walkthrough, not yet conducted as a formal review session with sign-off (matches this project's existing PSAC.md's own "Draft — foundational pass" disclaimer convention).
**Lines of code (at time of writing):** 191 after E3 (230 when first written; E3 removed the old mask builder, see §5)
**Requirements traced (if any):** None currently tagged — see `INDEX.md`'s scope-gap note.

## 1. Purpose and Role

This is the foundational geometric line-of-sight engine the rest of `fgcore/los/` (detection, RWR, EOIR, antenna array) all build on. Its own header docstring describes two distinct techniques for two distinct geometries: an Az-El horizon mask (citing this as "STK's own actual technique," per the project's `architecture.md`) for a fixed ground/static/marine/ship emitter, built once per placement and looked up cheaply thereafter; and a straight-line terrain-profile check for pairs where neither side is a fixed facility a mask could be built for (airborne-to-airborne, or the SUT versus an airborne emitter). It explicitly reuses `fgcore.mapping.geo`'s existing bearing/distance/destination-point formulas rather than reimplementing them, adding only the vertical (elevation-angle/terrain) dimension — a clean layering consistent with keeping geodetic math in exactly one place.

## 2. Walkthrough

### 2.1 Module constants (`_EARTH_RADIUS_M`, `_EFFECTIVE_EARTH_RADIUS_M`, `AZIMUTH_STEP_DEG`, `RANGE_STEP_KM`, `MAX_MASK_RANGE_KM`)

- **What it does:** Declares the real Earth radius and the 4/3-effective-Earth-radius model used for standard-atmosphere radio-horizon refraction correction, plus the Az-El mask's sampling density (every 2° of azimuth, every 0.5km of range) and its maximum ray length (50km).
- **Why it's built this way:** The 4/3-Earth-radius model is correctly identified as "universally used in real-world RF/radar line-of-sight work, not a bare geometric-only (straight-ray) model" — a standard, named correction, not an invented one. `MAX_MASK_RANGE_KM`'s comment is honest that the cap is "just a sane bound, not a real limitation" given that real terrain coverage today only extends across a small Delhi validation patch (~78km across) anyway — the cap is pre-emptive, not currently load-bearing.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns; the sampling-density/cost trade-off (mask built once per placement, not per tick) is reasonable and explicitly justified in the `AzElMask` class's own docstring (§2.4).

### 2.2 `AccessReading` dataclass

- **What it does:** Mirrors STK's own Azimuth-Elevation-Range (AER) access-report shape: `visible`, `elevation_deg`, `azimuth_deg`, `slant_range_km`, an optional `blocking_point` (only set when occluded), and an optional `detection_probability` that this module itself never sets (explicitly documented as staying purely geometric — the detection-probability layer in `fgcore.los.detection` is a separate concern layered on top).
- **Why it's built this way:** Explicitly designed so `None` means "no detection configuration exists on either side" while a real `0.0` (including for an occluded reading) means "a configuration does exist and a real result was computed" — the same `None`-for-undefined-vs-real-zero convention seen consistently elsewhere in this codebase (`telemetry.py`'s `turn_radius_ft`, `emitters.py`'s `CrossReading`).
- **Requirement trace:** Not explicitly tagged.
- **Observations:** No concerns — a clean, well-documented separation of geometric visibility from the physics-layer detection probability that is deliberately layered on top elsewhere, not mixed into this dataclass's own fields.

### 2.3 `_true_slant_range_km()` / `curvature_drop_m()` / `elevation_angle_deg()`

- **What it does:** `_true_slant_range_km` computes the real 3D (Pythagorean) distance from a horizontal great-circle separation and a height difference. `curvature_drop_m` computes how far a point at a given range drops below a plane tangent to the observer, using the effective-Earth-radius model (`range_m² / (2 * R_eff)`). `elevation_angle_deg` computes the curvature/refraction-corrected elevation angle from observer to target: `atan2((target_height - curvature_drop) - observer_height, range_m)`, returning a flat `90.0` for `range_m <= 0` ("trivially visible," directly overhead).
- **Why it's built this way:** `_true_slant_range_km`'s own docstring explains precisely why the horizontal projection alone is insufficient: `AccessReading.slant_range_km` is documented to mirror STK's AER "Range" (true 3D distance), and understates reality most severely for a target nearly directly overhead/underneath (small horizontal separation, large height difference) — "exactly the geometry this project's own detection/RWR range cutoffs need to get right," a direct, named consequence rather than an abstract correctness nicety.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** The curvature-drop formula (`range² / (2R)`) is the standard small-angle approximation for Earth-curvature drop and is correctly applied with the 4/3-effective-radius substitution. `elevation_angle_deg`'s `range_m <= 0` shortcut returning a flat `90.0` is later explicitly identified and bypassed by `fgcore.los.antenna_array.antenna_coverage` (reviewed in `antenna_array.md`) for its own, different co-located-points case (directly overhead vs. directly underneath must resolve to opposite elevations, which a flat `90.0` cannot do) — this walkthrough confirms that bypass is necessary and correctly implemented on the caller's side, and that this function's own `90.0` shortcut remains correct for its own primary caller (a target genuinely at zero horizontal range is, trivially, "visible" for the purposes this function's other call sites use it for).

### 2.4 `AzElMask` class

- **What it does:** A precomputed per-emitter horizon mask: for each of `360/AZIMUTH_STEP_DEG` azimuth bins, walks outward in `RANGE_STEP_KM` steps up to `MAX_MASK_RANGE_KM`, sampling terrain height at each step (stopping early if a sample falls outside real elevation-grid coverage — "rather than extrapolate from a clamped guess") and recording the *maximum* required elevation angle encountered along that azimuth (i.e., the angle the worst-case terrain obstruction along that ray demands). If the emitter's own position has no real terrain coverage at all, `has_terrain` is `False` and every lookup falls back to a flat 0°-required ("STK's own 'simple mode'") rather than fabricating a mask from edge-clamped guesses. `required_elevation_deg()` linearly interpolates between the two nearest sampled azimuths.
- **Why it's built this way:** Building the mask once per placement/move (not per tick) is explicitly justified as affordable specifically because it happens rarely, in contrast to the cheap per-tick lookup (`required_elevation_deg`) that every subsequent access check actually uses. Stopping a ray's walk the moment it leaves real terrain coverage, rather than using whatever the elevation grid's own edge-clamp would return, is the correct choice to avoid treating a clamped guess as if it were real local terrain.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** `max_required = 0.0` as the loop's running maximum ("never less permissive than 'must clear the local horizontal'") correctly means a mask with real terrain never resolves to *less* restrictive than flat ground even in a direction with no obstruction at all along the sampled rays — this is correct given `required_elevation_deg`'s meaning ("minimum elevation angle to be visible"). No defect found in the sampling or interpolation logic.

### 2.5 `check_access_from_mask()`

- **What it does:** Looks up access from a fixed-mask emitter to a moving target: computes range/azimuth/actual elevation fresh, compares actual elevation against the mask's `required_elevation_deg` at that azimuth, and returns an `AccessReading` with `blocking_point` set to the *target's own position* (not a precise blocking coordinate) whenever occluded.
- **Why it's built this way:** The docstring is explicit and honest about a real limitation: the mask only tells you *that* terrain blocks somewhere along this azimuth, not exactly where — re-walking the ray to find the precise blocking point would defeat the entire point of precomputing the mask for cheap per-tick lookups, so the target's own position is used as "a reasonable, cheap stand-in... not a precise blocking coordinate."
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This disclosed imprecision (approximate `blocking_point` for a masked check) is a reasonable, explicitly-acknowledged trade-off given the mask's whole purpose is avoiding per-tick terrain walks — not a hidden defect. No concerns beyond what is already disclosed.

### 2.6 `check_access_straight_line()`

- **What it does:** The direct terrain-profile check for pairs where neither side is a fixed facility: samples terrain along the straight path between the two points at `RANGE_STEP_KM`-ish resolution (at least 2 steps), flattens both the terrain profile and the straight line connecting the two endpoints by subtracting `curvature_drop_m` (evaluated at each point's own along-path distance) from every real height — "the standard 'flattened profile' technique," turning the 3D great-circle problem into a plain 2D straight-line-vs-profile comparison — and returns occluded at the first sample where flattened terrain exceeds the flattened line. Any sample with no real elevation-grid coverage (true almost everywhere outside the Delhi validation patch) is treated as **sea level (0m)**, not skipped.
- **Why it's built this way:** The docstring is unusually explicit about this being a **fix for a real, previously-shipped gap**: treating out-of-coverage samples as sea level rather than skipping them means the curvature-corrected comparison "naturally produces a real radio horizon everywhere, not just inside real terrain coverage" — before this fix, a target outside the Delhi patch had *no distance limit enforced at all* (an unbounded, unphysical line-of-sight range). It also explicitly distinguishes itself from `AzElMask`'s own, different no-terrain fallback (flat 0°-required, which effectively requires the target to be at or above the *observer's own height*, not just above ground level — a different and in some cases incorrect criterion), stating plainly that this is "a genuine pre-existing limitation of `AzElMask`, out of scope for this fix" and confirming the new RWR feature never calls `check_access_from_mask` at all, so it isn't affected by that separate, un-fixed limitation.
- **Requirement trace:** Not explicitly tagged.
- **Observations:** This is an example of excellent practice: the comment names a real, previously-shipped defect, explains exactly what was wrong (unbounded LOS range outside the terrain patch), explains the fix (sea-level fallback restoring a real, physically-correct radio horizon), and explicitly scopes what the fix does *not* touch (the separate, still-present `AzElMask` no-terrain limitation), rather than either silently fixing it with no record or overclaiming the fix also resolves the mask-side issue. The flattened-profile math was independently re-derived and checked: subtracting `curvature_drop_m(d)` from a height at distance `d` from point 1, for both the terrain sample and the straight-line interpolation at that same `d`, correctly reduces a 3D great-circle LOS problem to a 2D comparison, and the two curvature corrections (at the sample's own distance, and implicitly built into `flattened_height2` for the far endpoint) are applied consistently. `range_m <= 0` (co-located points) is correctly short-circuited to `visible=True` before the loop runs, avoiding a `steps = max(2, int(0/RANGE_STEP_KM))` degenerate case silently (which would otherwise be a division-free `max(2, 0) = 2`, so not itself a crash risk, but the explicit early return is clearer and avoids any sampling at a zero-length segment).

## 3. Standards Conformance

As with `detection.py`, `CODING_STANDARD.md`'s stated scope is the three originally-named files, and this module (part of `fgcore/los/`) is not currently listed in `PSAC.md` §1.1 (see `INDEX.md`'s scope-gap note). Assessed against the standard's substantive rules:

- **§1 (Traceability tag):** Not followed — no requirement exists to tag.
- **§2 (Type hints mandatory):** Fully followed.
- **§3 (No dynamic dispatch/eval/exec):** Followed.
- **§4 (No global mutable state):** Followed for the free functions; `AzElMask` is a stateful class by necessity (it caches a precomputed array), consistent with the standard's own carve-out for `AutopilotController` being allowed genuine instance state while keeping its *decision* logic parameter-driven — `required_elevation_deg`'s lookup logic depends only on its own parameter and the instance's already-built array, not on any other mutable context.
- **§5 (No non-deterministic ordering / no clock reads):** Followed.
- **§6 (Exceptions for I/O failure only):** Followed — no exception is used for an in-band computational result anywhere in this file.
- **§7 (Bounded complexity):** Followed — `AzElMask.__init__`'s constructor loop and `check_access_straight_line` are both longer than many functions in this codebase but stay within a reasonable, single-purpose scope (building one mask; walking one ray), not obviously doing more than one requirement's worth of work.
- **§8 (Named constants, cited source):** Followed — every constant (`_EARTH_RADIUS_M`, `AZIMUTH_STEP_DEG`, `RANGE_STEP_KM`, `MAX_MASK_RANGE_KM`) is named and its rationale is given in a comment.
- **§9 (External property paths):** Not applicable.

## 4. Pros and cons

The strengths of this design, and its costs and limits, as the code stands at master d24a01a2 (section 6 below describes the E3 and E2 changes to this file).

**Pros**

- Geometry is built on the project's single geodetic helpers in `fgcore.mapping.geo`, and the Earth model (4/3 effective radius, `curvature_drop_m`, `elevation_angle_deg`) is a standard, named radio-horizon correction in one place (`earth_model.py`), so no formula is repeated.
- `AccessReading` keeps pure geometry apart from detection probability, and uses `None` for "no detection configuration" against a real `0.0` for "computed and zero", so the two meanings are not confused.
- `AzElMask` now wraps a precomputed horizon table (720 bearings), so a per-tick check is a cheap lookup and the cost is paid once per placement. Its public methods did not change, so no caller changed.
- Since E3 a blocked reading carries the real ridge (`blocking_point` and `blocking_height_m`), which the 3D view can show. This fixed the old "approximate blocking point" and the 50 km sea-level shortcut. The regression report shows all 410 changed points over 8 sites went from visible to blocked and none the other way.
- `check_access_straight_line` treats an out-of-coverage sample as sea level, so a real radio horizon applies everywhere, and the docstring records the earlier gap that had no distance limit outside the Delhi patch.
- The E2 fast path reads the base samples in one `heights_m` call and re-checks only samples within 1 micrometre of the line with the old scalar formula, so a numpy rounding difference cannot change which sample blocks first. A layered tick fell from about 11.1x to 1.10x-1.11x a plain tick, and `tests/check_terrain_edit_los.py` compares 600 random paths with the old per-point code.
- A thin terrain edit between the 0.5 km base samples still blocks, because `first_edit_block` samples edited ground every 7 m (`EDIT_STEP_M`).

**Cons and limits**

- `check_access_straight_line` samples terrain about every 0.5 km (`RANGE_STEP_KM`), so a ridge narrower than that between two samples can be missed on a base-terrain path.
- Without DTED coverage the mask is a smooth-earth table, so a site with no terrain data sees no terrain blocking at all.
- A horizon table runs out to the radio horizon of a 20 km target. Beyond its end the smooth-earth horizon decides and the row's last ridge is reported as the blocker, which is a stand-in, not a measured ridge.
- Elevation angles use a standard 4/3 Earth refraction, with no weather or ducting.
- The older sections 2.1 and 2.4 above describe the pre-E3 design (50 km range cap, 2-degree azimuth step) and are kept as a record only, so a reader must read section 6 to see what the file does now.
- The file has no `PSAC.md` entry or requirement IDs, although every detection, RWR, EOIR and antenna module depends on it.

## 5. Summary Findings

- **Scope-table gap (see `INDEX.md`):** This module has no `PSAC.md` §1.1 entry and no `BASELINE_REQUIREMENTS.md` requirement IDs, despite being the geometric foundation for the entire detection/RWR/EOIR/antenna-array stack.
- **Disclosed, not hidden, residual limitation:** `AzElMask`'s own no-terrain fallback (flat 0°) is acknowledged in `check_access_straight_line`'s own comment as a "genuine pre-existing limitation... out of scope for this fix," with the fix's own scope explicitly limited to the straight-line path. This is correctly disclosed rather than silently left unaddressed, but it remains a real, live inconsistency between the two check functions' no-terrain behavior that a future reviewer should be aware could eventually need its own fix.
- **Approximate blocking-point location** for mask-based checks (`check_access_from_mask`) is a disclosed, reasonable trade-off, not a defect.
- **Positive finding:** `check_access_straight_line`'s sea-level fallback is a well-documented example of a real, previously-shipped defect (unbounded LOS range outside the terrain patch) being named, explained, and fixed in a way that is fully auditable from the comment alone.
- No arithmetic or geometric defects were found in the curvature/refraction correction or the flattened-profile technique; both were independently re-derived during this walkthrough.

## 6. E3 update (terrain and body masking): what changed in `engine.py`

Sections 2.1 and 2.4 above describe the file as it was before E3 and are kept as the record of that design; this section is what the file is now (`wc -l` 190).

- **Earth model moved out.** `_EARTH_RADIUS_M`, `_EFFECTIVE_EARTH_RADIUS_M`, `curvature_drop_m` and `elevation_angle_deg` now live in `fgcore/los/earth_model.py` (see `los_earth_model.md`) and are imported back (lines 15-25), so old callers and the private names still work. `AZIMUTH_STEP_DEG` and `MAX_MASK_RANGE_KM` are **gone**; only `RANGE_STEP_KM = 0.5` (line 27, the straight-line check's step) remains.
- **`AccessReading`** (line 31) gains `blocking_height_m` (height above MSL of the blocking terrain, `None` when unknown), next to `blocking_point`.
- **`AzElMask`** (line 67) is now a thin wrapper over a `terrain_mask.HorizonTable` (720 bearings at 0.5 degrees, out to the radio horizon of a 20 km target; `los_terrain_mask.md`). `__init__(lat, lon, height_m, elevation_grid=None, table=None)` builds a table when none is given; `from_table(table, has_terrain)` (line 81) wraps one built elsewhere (the background builder or the cache); `has_terrain` is whether elevation data covers the antenna's own site. `horizon_profile()` (line 89) is the last entry of each of the 720 rows; `required_elevation_deg(az, range_km)` (line 96) calls `terrain_mask.required_elevation_deg`. The public methods are unchanged, so no caller changed.
- **The disclosed no-terrain limitation (old section 4, now section 5) is resolved.** The sea-level-beyond-50-km shortcut is gone: a table is built from the DTED posts to the radio horizon, so ridges farther than 50 km now block, and a site with no DTED builds a smooth-earth table (the pre-E3 engine gave every bearing the same sea-level profile). The regression report shows the consequence: of 410 changed points over 8 sites, every one went visible to blocked, none the other way.
- **`check_access_from_mask`** (line 102): a blocked reading now carries the real ridge. `terrain_mask.ridge_point(table, az, range)` gives `(lat, lon, height_m)` of the sample that set the required elevation, copied into `blocking_point` and `blocking_height_m`; past the table's end, where the smooth-earth horizon can be what blocks, it is the row's last ridge. The old "approximate blocking point" finding no longer applies to ridge-blocked readings. (`ridge_point` returns nothing only when no sample is closer than the target; the required elevation is then -90, so the target is visible and the stand-in branch is not reached. Its comment now says so: final review fix M6.)
- **`check_access_straight_line`** (line 131) also fills `blocking_height_m` with the terrain height at the blocking sample.

## E2 changes (sub-project E2: terrain import and elevation editing)

**Status:** Draft, written with the rest of E2's records; same informal-walkthrough convention.

E2 spec 4.4 (tasks 3 and 11). Two additions to the straight-line check, which the RWR path always uses.

- `first_edit_block(lat1, lon1, height1_m, lat2, lon2, height2_m, terrain, range_m)` samples edited ground every `EDIT_STEP_M` = 7 m along the path and returns the first sample above the curvature-corrected line, so a thin edit between the base's 0.5 km samples still blocks. A path that misses every written box (`terrain.crosses_written`) returns `None` at once; otherwise every span from `edit_spans` is joined into one `edit_heights_m` read.
- `check_access_straight_line` calls it first; when it finds an edited sample nearer than any base sample, the access is blocked with that point and height. Over a `LayeredTerrain` the base's samples are read in one `heights_m` call (`_layered_candidates`), and only samples within 1 micrometre of the line are re-checked with the unchanged scalar formula, so a numpy rounding difference can never change which sample blocks first. With no layers the old scalar path runs unchanged.
- **Why.** A layered tick read about 200 samples one at a time (30 microseconds each): 11.1x the no-layer tick and a 276 to 308 ms stall. After the change the tick is 1.10x to 1.11x (target 1.25x).
- **Checks.** `tests/check_terrain_edit_los.py::check_fast_equals_reference` compares 600 random paths with a per-point copy of the old code (`visible`, `blocking_point` and `blocking_height_m` all equal); changing the written box or the candidate margin makes it fail. `tests/check_e2_timing.py regress` shows 20 emitter readings identical to the tree before E2.
